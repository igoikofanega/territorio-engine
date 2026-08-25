import type { Feature, FeatureCollection, GeoJsonProperties } from "geojson";
import L, { type Layer, type PathOptions } from "leaflet";
import { AnimatePresence, m } from "motion/react";
import { useEffect, useRef, useState } from "react";
import { GeoJSON, MapContainer, ScaleControl, TileLayer, useMap, ZoomControl } from "react-leaflet";

import Ficha from "./components/Ficha";
import LimiteError from "./components/LimiteError";
import Leyenda from "./components/Leyenda";
import LineaTiempo from "./components/LineaTiempo";
import Comparar from "./components/Comparar";
import Dashboard from "./components/Dashboard";
import Recomendador from "./components/Recomendador";
import Sidebar from "./components/Sidebar";
import TopBar from "./components/TopBar";
import { color, combinaCustom, DEMOGRAFIA_COLORES, DEMOGRAFIA_LEYENDA, ESCALAS, INFLEXION_COLORES, INFLEXION_LEYENDA, LISA_COLORES, LISA_LEYENDA, PALETA_CAT, PESOS_DEFECTO, SIN_DATO, tooltip } from "./escalas";
import { anioAnterior, claveCobertura, COBERTURA_VACIA, coberturaDe, municipiosConDato, registraCobertura, siguienteAnio } from "./tiempo";
import { CLAVES_INDICE, type FichaData, type Modo, type NoticiasData, type Pesos, type Prov } from "./types";

const API = "/api"; // proxy de Vite → contenedor api (ver vite.config.ts)

// Transición Mapa↔Resumen: un cross-fade corto, no un espectáculo. `mode="wait"` en el
// <AnimatePresence> evita que Leaflet (MapContainer) y Dashboard coincidan visibles a la
// vez ni un instante, aunque ambos ya se montaban/desmontaban del todo antes de esto —
// solo se le pone una transición a lo que ya pasaba.
const CROSSFADE = {
  initial: { opacity: 0 },
  animate: { opacity: 1 },
  exit: { opacity: 0 },
  transition: { duration: 0.15 },
} as const;

/** Leaflet solo recalcula su tamaño cuando cambia el de la VENTANA, y desde que la
 *  ficha es una columna el mapa encoge sin que la ventana se mueva: al abrirla, al
 *  cerrarla y al plegar la sidebar. Sin esto el lienzo se queda con el ancho viejo
 *  —mitad del mapa en gris y los clics desplazados respecto a lo que se ve—, así que
 *  el contenedor se observa y se le avisa. */
function AjustaAlContenedor() {
  const map = useMap();
  useEffect(() => {
    const ro = new ResizeObserver(() => map.invalidateSize({ animate: false }));
    ro.observe(map.getContainer());
    return () => ro.disconnect();
  }, [map]);
  return null;
}

function FitBounds({ geo }: { geo: FeatureCollection | null }) {
  const map = useMap();
  useEffect(() => {
    if (geo && geo.features.length) {
      const b = L.geoJSON(geo).getBounds();
      if (b.isValid()) map.fitBounds(b, { padding: [20, 20] });
    }
  }, [geo, map]);
  return null;
}

export default function App() {
  const [provincias, setProvincias] = useState<Prov[]>([]);
  const [prov, setProv] = useState("31"); // Navarra por defecto
  const [modo, setModo] = useState<Modo>("poblacion");
  const [anios, setAnios] = useState<number[]>([]);
  const [anioSel, setAnioSel] = useState<number | null>(null);
  const [geo, setGeo] = useState<FeatureCollection | null>(null);
  // Identidad del coropleta CARGADO, no del que se ha pedido. Ver el <GeoJSON>.
  const [geoId, setGeoId] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [cargando, setCargando] = useState(false);
  const [codSel, setCodSel] = useState<string | null>(null);
  const [ficha, setFicha] = useState<FichaData | null>(null);
  const [noticias, setNoticias] = useState<NoticiasData | null>(null);
  const [pesos, setPesos] = useState<Pesos>(PESOS_DEFECTO);
  const [sidebarAbierta, setSidebarAbierta] = useState(true);
  const [recomendadorAbierto, setRecomendadorAbierto] = useState(false);
  const [compararAbierto, setCompararAbierto] = useState(false);
  const [vista, setVista] = useState<"mapa" | "resumen">("mapa");
  const [reproduciendo, setReproduciendo] = useState(false);
  const [cobertura, setCobertura] = useState(COBERTURA_VACIA);
  // El año lo puso la aplicación (el más reciente de la lista) y no el usuario: solo
  // mientras eso sea cierto puede la aplicación cambiarlo por su cuenta.
  const [anioAuto, setAnioAuto] = useState(true);
  const esc = ESCALAS[modo];
  const claveTiempo = claveCobertura(modo, prov);

  useEffect(() => {
    if (!codSel) { setFicha(null); return; }
    fetch(`${API}/municipio/${codSel}`).then((r) => r.json()).then((d: FichaData) => {
      setFicha(d);
      // Si el municipio está en otra provincia, cambiamos el mapa para que se vea.
      // Forma funcional a propósito: así el efecto no depende de `prov` (solo debe
      // dispararse al cambiar de municipio) y siempre compara contra el valor actual,
      // no contra el que capturó el closure.
      setProv((actual) => {
        const destino = d?.provincia?.cod;
        return destino && destino !== actual ? destino : actual;
      });
    }).catch(() => setFicha(null));
  }, [codSel]);

  // Las noticias van en su propia petición: es una capa regional y puede no existir,
  // así que un fallo suyo no debe dejar la ficha entera sin datos.
  useEffect(() => {
    if (!codSel) { setNoticias(null); return; }
    setNoticias(null);
    fetch(`${API}/municipio/${codSel}/noticias`)
      .then((r) => r.json())
      .then(setNoticias)
      .catch(() => setNoticias(null));
  }, [codSel]);

  useEffect(() => {
    fetch(`${API}/provincias`).then((r) => r.json()).then(setProvincias).catch(() => {});
  }, []);

  // Años disponibles según el modo
  useEffect(() => {
    if (!esc.anios) {
      setAnios([]);
      setAnioSel(null);
      return;
    }
    fetch(`${API}/${esc.anios}`).then((r) => r.json()).then((ys: number[]) => {
      setAnios(ys);
      setAnioSel(ys[0] ?? null);
      setAnioAuto(true);
    }).catch(() => {});
  }, [modo, esc.anios]);

  // Datos del mapa
  useEffect(() => {
    if (esc.anios && anioSel == null) return; // esperando a tener año
    setError(null);
    setCargando(true);
    const sep = esc.endpoint.includes("?") ? "&" : "?";
    const q = esc.anios ? `${sep}prov=${prov}&anio=${anioSel}` : `${sep}prov=${prov}`;
    fetch(`${API}/${esc.endpoint}${q}`)
      .then((r) => r.json())
      .then((g: FeatureCollection) => {
        setGeo(g);
        setGeoId((n) => n + 1);
        // La cobertura por año no la sirve nadie: se aprende de lo que acaba de
        // llegar. La clave viaja con ella, así que una respuesta que llega tarde
        // —cuando ya se cambió de capa o de provincia— no contamina a la nueva.
        if (esc.anios && anioSel != null) {
          setCobertura((c) => registraCobertura(c, claveTiempo, anioSel, municipiosConDato(g, esc.campo)));
        }
      })
      .catch(() => setError(`No se pudo cargar /${esc.endpoint}`))
      .finally(() => setCargando(false));
  }, [prov, modo, anioSel, claveTiempo, esc.endpoint, esc.anios, esc.campo]);

  // Retroceso de apertura. `/poblacion/anios` devuelve 2026 porque
  // `fact_municipio_anual` ya tiene sus 7.030 filas de paro de este año, pero cero
  // de padrón: el panel abría en un mapa entero en beige. La línea de tiempo lo dice
  // con palabras, y esto además retrocede al último año que sí tiene qué enseñar.
  // Solo mientras el año sea el automático: si lo eligió el usuario, se respeta
  // aunque esté vacío — el mapa es la única forma de comprobarlo.
  useEffect(() => {
    if (!anioAuto || cargando) return;
    if (coberturaDe(cobertura, claveTiempo, anioSel) !== 0) return;
    const previo = anioAnterior(anios, anioSel);
    if (previo != null) setAnioSel(previo);
  }, [anioAuto, cargando, cobertura, claveTiempo, anioSel, anios]);

  // Recorrido de la serie. El avance espera a que el año anterior esté pintado
  // (`cargando` está en las dependencias) en vez de disparar a intervalo fijo: si
  // la provincia es grande, un `setInterval` de 600 ms encadena peticiones que
  // llegan desordenadas y el mapa parpadea entre años.
  useEffect(() => {
    if (!reproduciendo || cargando) return;
    const t = setTimeout(() => {
      const sig = siguienteAnio(anios, anioSel);
      if (sig == null) setReproduciendo(false);
      else setAnioSel(sig);
    }, 620);
    return () => clearTimeout(t);
  }, [reproduciendo, cargando, anios, anioSel]);

  // Cambiar de capa, de provincia o irse al resumen para la reproducción: seguir
  // corriendo en una serie que ya no se está mirando es la clase de animación que
  // gasta batería sin contar nada.
  useEffect(() => setReproduciendo(false), [modo, prov, vista]);

  const alternarReproduccion = () => {
    setAnioAuto(false);
    if (reproduciendo) { setReproduciendo(false); return; }
    // Desde el último año no queda nada que recorrer: se vuelve al principio.
    if (siguienteAnio(anios, anioSel) == null) setAnioSel(siguienteAnio(anios, null));
    setReproduciendo(true);
  };

  const categorias = modo.startsWith("lisa_")
    ? LISA_LEYENDA
    : modo === "inflexion"
    ? INFLEXION_LEYENDA
    : modo === "demografia"
    ? DEMOGRAFIA_LEYENDA
    : esc.categorico && geo
      ? [...new Map(
          geo.features
            .filter((f) => f.properties?.cluster != null)
            .map((f) => [f.properties!.cluster as number, String(f.properties!.etiqueta)]),
        ).entries()]
          .sort((a, b) => a[0] - b[0])
          .map(([c, label]) => ({ color: PALETA_CAT[c % PALETA_CAT.length], label }))
      : null;

  const pesosDirty = CLAVES_INDICE.some((k) => Math.abs(pesos[k] - PESOS_DEFECTO[k]) > 0.001);

  // `mouseout` se registra UNA vez, al crear la capa, y restaura el estilo con la
  // `estiloBase` que capturó entonces. Sin esta ref, pasar el ratón por encima del
  // municipio seleccionado y salir le borraba el anillo de oro: se repintaba con la
  // función de cuando no había selección.
  const estiloRef = useRef<(f?: Feature) => PathOptions>(() => ({}));

  const estiloBase = (f?: Feature): PathOptions => {
    let fillColor = SIN_DATO;
    if (modo.startsWith("lisa_")) {
      fillColor = LISA_COLORES[(f?.properties?.categoria as string) ?? ""] ?? SIN_DATO;
    } else if (modo === "inflexion") {
      fillColor = INFLEXION_COLORES[(f?.properties?.tipo as string) ?? ""] ?? SIN_DATO;
    } else if (modo === "demografia") {
      fillColor = DEMOGRAFIA_COLORES[(f?.properties?.tipo as string) ?? ""] ?? SIN_DATO;
    } else if (esc.categorico) {
      const c = f?.properties?.cluster as number | null;
      fillColor = c != null ? PALETA_CAT[c % PALETA_CAT.length] : SIN_DATO;
    } else if (modo === "indice") {
      fillColor = color(esc.buckets, combinaCustom(f?.properties ?? null, pesos));
    } else {
      fillColor = color(esc.buckets, (f?.properties?.[esc.campo] as number | null) ?? null);
    }
    const seleccionado = codSel != null && f?.properties?.cod_municipio === codSel;
    // El filete entre municipios es el papel, no blanco: sobre #F5F1EA un trazo
    // #ffffff se lee como un dato más (una clase clarísima) en vez de como el hueco
    // entre polígonos. El seleccionado lo marca el oro, que es el color de estado.
    return seleccionado
      ? { fillColor, weight: 2.6, color: "#c8952a", fillOpacity: 0.95 }
      : { fillColor, weight: 0.6, color: "#f5f1ea", fillOpacity: 0.9 };
  };
  estiloRef.current = estiloBase;

  const ambito = provincias.find((p) => p.cod === prov)?.nombre ?? "España";

  const exportar = () => {
    if (!geo) return;
    const blob = new Blob([JSON.stringify(geo)], { type: "application/geo+json" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `${modo}-${prov}.geojson`;
    a.click();
    URL.revokeObjectURL(a.href);
  };

  return (
    <div style={{ height: "100vh", display: "flex" }}>
      {sidebarAbierta && (
        <Sidebar
          provincias={provincias}
          prov={prov}
          onProv={setProv}
          modo={modo}
          onModo={setModo}
          pesos={pesos}
          onPesos={setPesos}
          onSelectMunicipio={setCodSel}
          onColapsar={() => setSidebarAbierta(false)}
          onRecomendador={() => setRecomendadorAbierto((v) => !v)}
          onComparar={() => setCompararAbierto(true)}
          nMunicipios={geo?.features.length ?? null}
          error={error}
        />
      )}
      <div style={{ flex: 1, display: "flex", flexDirection: "column", minWidth: 0 }}>
        <TopBar
          vista={vista}
          onVista={setVista}
          ambito={ambito}
          sidebarAbierta={sidebarAbierta}
          onAbrirSidebar={() => setSidebarAbierta(true)}
          onExport={exportar}
        />
        {/* Fila de contenido: el mapa y, AL LADO, la ficha. Que la ficha sea una
            columna y no un panel encima es lo que impide que tape el municipio que
            se acaba de pulsar — que estaba, siempre, justo debajo de ella. El mapa
            es fluido entre la sidebar y la ficha (docs/design-system.md). */}
        <div style={{ flex: 1, display: "flex", minHeight: 0, position: "relative" }}>
        {/* Columna del mapa: el lienzo y, pegada a su borde inferior, la línea de
            tiempo. El año gobierna el mapa, así que vive con él y no en la sidebar. */}
        <div style={{ flex: 1, display: "flex", flexDirection: "column", minWidth: 0, minHeight: 0 }}>
        <div style={{ flex: 1, position: "relative", minHeight: 0 }}>
        <AnimatePresence mode="wait" initial={false}>
        {vista === "resumen" ? (
          <m.div key="resumen" style={{ position: "absolute", inset: 0 }} {...CROSSFADE}>
          <LimiteError que="el resumen">
            <Dashboard
              prov={prov}
              ambitoNombre={provincias.find((p) => p.cod === prov)?.nombre ?? "España"}
              onSelect={(c) => { setVista("mapa"); setCodSel(c); }}
            />
          </LimiteError>
          </m.div>
        ) : (
        <m.div key="mapa" style={{ position: "absolute", inset: 0 }} {...CROSSFADE}>
        <LimiteError que="el mapa">
        <MapContainer center={[42.0, -4.5]} zoom={9} style={{ height: "100%" }} zoomControl={false}>
          <TileLayer
            url="https://{s}.basemaps.cartocdn.com/light_all/{z}/{x}/{y}{r}.png"
            attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors &copy; <a href="https://carto.com/attributions">CARTO</a>'
          />
          {geo && (
            <GeoJSON
              /* La clave es el coropleta que YA ha llegado (`geoId`), no la
                 combinación de filtros que se ha pedido. El <GeoJSON> de
                 react-leaflet crea la capa de Leaflet una sola vez y no vuelve a
                 mirar `data`: solo propaga `style`. Con la clave anterior —que
                 llevaba el año— cambiar de año remontaba la capa en el acto, con
                 los datos del año ANTERIOR todavía en el estado, y la respuesta
                 buena llegaba después a una capa que ya no la miraba: el mapa se
                 quedaba pintando el año que no era. Se veía como un coropleta
                 entero en beige al abrir, porque el primer año, 2026, no tiene
                 padrón. `codSel` sale de la clave (es estilo, y el estilo sí se
                 propaga); los pesos se quedan, porque cambian los tooltips, que se
                 enlazan al crear la capa. */
              key={`${geoId}-${modo === "indice" ? CLAVES_INDICE.map((k) => pesos[k].toFixed(2)).join(",") : ""}`}
              data={geo}
              style={estiloBase}
              onEachFeature={(f: Feature, layer: Layer) => {
                layer.bindTooltip(tooltip(modo, f.properties, modo === "indice" ? pesos : undefined), { sticky: true });
                layer.on("click", () => {
                  const cod = (f.properties as GeoJsonProperties)?.cod_municipio as string | undefined;
                  if (cod) setCodSel(cod);
                });
                layer.on("mouseover", () => {
                  // El trazo de hover era #334155, un azul pizarra del panel
                  // anterior: sobre papel es el único frío que quedaba en el mapa.
                  (layer as L.Path).setStyle({ weight: 2, color: "#221b18" });
                  (layer as L.Path).bringToFront();
                });
                layer.on("mouseout", () => {
                  (layer as L.Path).setStyle(estiloRef.current(f));
                });
              }}
            />
          )}
          <ZoomControl position="bottomleft" />
          <ScaleControl position="bottomleft" imperial={false} />
          <FitBounds geo={geo} />
          <AjustaAlContenedor />
          <Leyenda
            titulo={esc.titulo}
            buckets={esc.buckets}
            sufijo={esc.sufijo}
            categorias={categorias}
            lectura={esc.lectura}
            nota={modo === "indice" && pesosDirty ? "pesos ajustados" : null}
          />
        </MapContainer>
        </LimiteError>
        </m.div>
        )}
        </AnimatePresence>
        {vista === "mapa" && cargando && (
          <div className="panel" style={{ position: "absolute", top: 14, left: 14, zIndex: 1000, padding: "6px 12px", fontSize: 12, color: "var(--text-2)", display: "flex", alignItems: "center", gap: 8 }}>
            <span className="spinner" aria-hidden="true" />
            Cargando {esc.etiqueta.toLowerCase()}…
          </div>
        )}
        {vista === "mapa" && !cargando && !error && geo && geo.features.length === 0 && (
          <div className="panel" style={{ position: "absolute", top: "50%", left: "50%", transform: "translate(-50%, -50%)", zIndex: 1000, padding: "14px 18px", fontSize: 13, color: "var(--text-2)", textAlign: "center", maxWidth: 260 }}>
            Sin datos de «{esc.etiqueta}» para esta provincia{esc.anios && anioSel ? ` en ${anioSel}` : ""}.
          </div>
        )}
        </div>
        {vista === "mapa" && esc.anios && anios.length > 0 && (
          <LineaTiempo
            anios={anios}
            anioSel={anioSel}
            onAnio={(a) => { setReproduciendo(false); setAnioAuto(false); setAnioSel(a); }}
            cobertura={cobertura}
            clave={claveTiempo}
            etiqueta={esc.etiqueta}
            total={geo?.features.length ?? null}
            reproduciendo={reproduciendo}
            onReproducir={alternarReproduccion}
          />
        )}
        </div>

        <AnimatePresence>
        {codSel && (
          <LimiteError key="ficha" que="la ficha">
            <Ficha
              ficha={ficha}
              noticias={noticias}
              onClose={() => setCodSel(null)}
              onSelect={(c) => setCodSel(c)}
            />
          </LimiteError>
        )}
        </AnimatePresence>

        {/* El recomendador y el comparador siguen siendo capas encima, y cuelgan de
            la fila entera: el fondo del comparador tiene que cubrir también la ficha. */}
        <AnimatePresence>
        {recomendadorAbierto && (
          <Recomendador
            key="recomendador"
            pesos={pesos}
            onSelect={(c) => setCodSel(c)}
            onClose={() => setRecomendadorAbierto(false)}
          />
        )}
        {compararAbierto && (
          <Comparar key="comparar" codA={codSel} codB={null} onClose={() => setCompararAbierto(false)} />
        )}
        </AnimatePresence>
        </div>
      </div>
    </div>
  );
}
