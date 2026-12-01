import type { Feature, FeatureCollection, GeoJsonProperties } from "geojson";

import {
  aniosParaSelector,
  cargarGeometria,
  cargarValores,
  type Geometria,
  reconstruir,
  type Valores,
} from "./capas";
import L, { type Layer, type PathOptions } from "leaflet";
import { AnimatePresence, m } from "motion/react";
import { useEffect, useRef, useState } from "react";
import { GeoJSON, MapContainer, ScaleControl, TileLayer, useMap, ZoomControl } from "react-leaflet";

import Ficha from "./components/Ficha";
import LimiteError from "./components/LimiteError";
import PatronesDuda from "./components/PatronesDuda";
import Leyenda from "./components/Leyenda";
import LineaTiempo from "./components/LineaTiempo";
import Comparar from "./components/Comparar";
import Dashboard from "./components/Dashboard";
import Metodologia from "./components/Metodologia";
import Recomendador from "./components/Recomendador";
import Sidebar from "./components/Sidebar";
import TopBar from "./components/TopBar";
import { color, combinaCustom, DEMOGRAFIA_COLORES, DEMOGRAFIA_LEYENDA, ESCALAS, indiceDeBucket, INFLEXION_COLORES, INFLEXION_LEYENDA, LISA_COLORES, LISA_LEYENDA, PALETA_CAT, PESOS_DEFECTO, SIN_DATO, tooltip } from "./escalas";
import { cargarFicha, cargarNarrativa, cargarNoticias, cargarProvincias } from "./datos";
import { anchuraBanda, cuentaSinSigno, sinSigno } from "./incertidumbre";
import { anioAnterior, claveCobertura, COBERTURA_VACIA, coberturaDe, municipiosConDato, registraCobertura, siguienteAnio } from "./tiempo";
import { CLAVES_INDICE, type FichaData, type Modo, type NoticiasData, type NarrativaData, type Pesos, type Prov, type Vista } from "./types";

// Mapa base. CARTO dejó de servir `basemaps.cartocdn.com` sin clave: quien clonaba el
// repositorio veía el mapa entero cubierto de marcas "API KEY REQUIRED". El defecto es
// ahora OpenStreetMap, que no pide clave, y quien tenga una de CARTO (mejor fondo para un
// coroplético, porque es más apagado) la pone en VITE_TILES_URL sin tocar código.
const TILES_URL =
  import.meta.env.VITE_TILES_URL || "https://tile.openstreetmap.org/{z}/{x}/{y}.png";
const TILES_ATTR =
  import.meta.env.VITE_TILES_ATTR ||
  '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors';
const TILES_OPACIDAD = Number(import.meta.env.VITE_TILES_OPACIDAD ?? 0.45);

// Transición entre vistas (mapa, resumen, metodología): un cross-fade corto, no un espectáculo. `mode="wait"` en el
// <AnimatePresence> evita que Leaflet (MapContainer) y Dashboard coincidan visibles a la
// vez ni un instante, aunque ambos ya se montaban/desmontaban del todo antes de esto —
// solo se le pone una transición a lo que ya pasaba.
const CROSSFADE = {
  initial: { opacity: 0 },
  animate: { opacity: 1 },
  exit: { opacity: 0 },
  transition: { duration: 0.15 },
} as const;

/** Sin animación a propósito. Encuadrar no es un gesto del usuario: es la respuesta a
 *  «han llegado datos nuevos», y con `animate: true` (el defecto de Leaflet) el
 *  encuadre depende de que termine una animación de zoom. Cuando no termina —pasa en
 *  navegadores sin compositor, y se vio en las capturas de este panel: el mapa se
 *  quedaba en su centro por defecto, con Navarra fuera de plano y cortada— no hay
 *  segunda oportunidad. Un salto instantáneo siempre acaba donde debe. */
const ENCUADRE: L.FitBoundsOptions = { padding: [20, 20], animate: false };

/** Encuadre y tamaño del mapa. Van juntos porque son el mismo problema: Leaflet solo
 *  se entera de que su caja ha cambiado cuando cambia la de la VENTANA.
 *
 *  Dos cosas que hacía mal el `FitBounds` anterior, y ninguna es teórica — las dos se
 *  vieron en capturas del panel en marcha:
 *
 *  · **Encuadraba contra una caja de 0 px.** React monta el mapa y dispara el efecto
 *    antes de que el navegador haya repartido el espacio; si los datos llegan en ese
 *    hueco, `fitBounds` calcula el zoom contra nada y la provincia acaba fuera de la
 *    pantalla, con el mapa en su centro por defecto. Como sólo se encuadraba al
 *    cambiar los datos, no había segunda oportunidad: la capa de predicción —que
 *    carga de una sola vez— se quedaba así. Ahora el encuadre queda PENDIENTE y se
 *    hace en cuanto hay tamaño.
 *
 *  · **No se enteraba de que el mapa encoge sin que la ventana se mueva**, que es lo
 *    que pasa desde que la ficha es una columna: al abrirla, al cerrarla y al plegar
 *    la sidebar. Sin `invalidateSize` el lienzo se queda con el ancho viejo y los
 *    clics dejan de caer donde se ve.
 *
 *  Lo que NO hace: reencuadrar en cada cambio de tamaño. Si has hecho zoom en un
 *  valle y abres la ficha, volver a la provincia entera te quitaría lo que estabas
 *  mirando. */
function Encuadre({ geo }: { geo: FeatureCollection | null }) {
  const map = useMap();
  const pendiente = useRef<L.LatLngBounds | null>(null);

  useEffect(() => {
    if (!geo?.features.length) return;
    const b = L.geoJSON(geo).getBounds();
    if (!b.isValid()) return;
    if (map.getSize().x > 0) map.fitBounds(b, ENCUADRE);
    else pendiente.current = b;
  }, [geo, map]);

  useEffect(() => {
    const ro = new ResizeObserver(() => {
      map.invalidateSize({ animate: false });
      const b = pendiente.current;
      if (b && map.getSize().x > 0) {
        pendiente.current = null;
        map.fitBounds(b, ENCUADRE);
      }
    });
    ro.observe(map.getContainer());
    return () => ro.disconnect();
  }, [map]);

  return null;
}

export default function App() {
  const [provincias, setProvincias] = useState<Prov[]>([]);
  const [geometria, setGeometria] = useState<Geometria | null>(null);
  const [valores, setValores] = useState<Valores | null>(null);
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
  const [narrativa, setNarrativa] = useState<NarrativaData | null>(null);
  const [pesos, setPesos] = useState<Pesos>(PESOS_DEFECTO);
  const [sidebarAbierta, setSidebarAbierta] = useState(true);
  const [recomendadorAbierto, setRecomendadorAbierto] = useState(false);
  const [compararAbierto, setCompararAbierto] = useState(false);
  const [vista, setVista] = useState<Vista>("mapa");
  const [reproduciendo, setReproduciendo] = useState(false);
  const [cobertura, setCobertura] = useState(COBERTURA_VACIA);
  // El año lo puso la aplicación (el más reciente de la lista) y no el usuario: solo
  // mientras eso sea cierto puede la aplicación cambiarlo por su cuenta.
  const [anioAuto, setAnioAuto] = useState(true);
  const esc = ESCALAS[modo];
  const claveTiempo = claveCobertura(modo, prov);

  useEffect(() => {
    if (!codSel) { setFicha(null); return; }
    cargarFicha(codSel).then((d: FichaData) => {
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
  // así que un fallo suyo no debe dejar la ficha entera sin datos. Fuera de las
  // provincias con noticias no se pide nada: `provincias.json` dice cuáles son.
  useEffect(() => {
    if (!codSel) { setNoticias(null); return; }
    setNoticias(null);
    cargarProvincias()
      .then((p) => cargarNoticias(codSel, p.noticias))
      .then(setNoticias)
      .catch(() => setNoticias(null));
  }, [codSel]);

  // La narrativa va en su propia petición por lo mismo que las noticias: es opcional y
  // puede no existir para un municipio, así que su fallo no debe dejar la ficha sin datos.
  useEffect(() => {
    if (!codSel) { setNarrativa(null); return; }
    setNarrativa(null);
    cargarProvincias()
      .then((p) => cargarNarrativa(codSel, p.noticias))
      .then(setNarrativa)
      .catch(() => setNarrativa(null));
  }, [codSel]);

  useEffect(() => {
    cargarProvincias().then((p) => setProvincias(p.provincias)).catch(() => {});
  }, []);

  // Geometría de la provincia + valores de la capa (ADR 0007). La geometría se cachea:
  // cambiar de capa ya no la vuelve a traer, y cambiar de año no trae nada.
  useEffect(() => {
    let vigente = true;
    setError(null);
    setCargando(true);
    Promise.all([cargarGeometria(prov), cargarValores(prov, esc.capa)])
      .then(([g, v]) => {
        if (!vigente) return;
        setGeometria(g);
        setValores(v);
        setAnios(aniosParaSelector(v));
        setAnioSel(v.anios?.[0] ?? null);
        setAnioAuto(true);
      })
      .catch((e: Error) => vigente && setError(e.message))
      .finally(() => vigente && setCargando(false));
    return () => {
      vigente = false;
    };
  }, [prov, esc.capa]);

  // Repintar es unir lo que ya está en memoria: sin petición.
  useEffect(() => {
    if (!geometria || !valores) return;
    if (valores.anios !== null && anioSel == null) return; // esperando a tener año
    setGeo(reconstruir(geometria, valores, anioSel));
    setGeoId((n) => n + 1);
  }, [geometria, valores, anioSel]);

  // Cobertura de cada año: cuántos municipios traen dato. Todos los años vienen en el
  // mismo fichero, así que se cuenta entera al llegar, sin esperar a que el usuario
  // visite cada año. La guarda evita contar con los valores de la capa ANTERIOR
  // mientras llega la nueva (varias escalas comparten fichero y solo cambian de campo).
  useEffect(() => {
    if (!geometria || !valores || valores.capa !== esc.capa || valores.prov !== prov) return;
    let c = COBERTURA_VACIA;
    for (const y of aniosParaSelector(valores)) {
      c = registraCobertura(c, claveTiempo, y, municipiosConDato(reconstruir(geometria, valores, y), esc.campo));
    }
    setCobertura(c);
  }, [geometria, valores, esc.capa, esc.campo, prov, claveTiempo]);

  // Retroceso de apertura. la serie de población incluye 2026 porque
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
  // (`cargando` está en las dependencias) en vez de disparar a intervalo fijo. Desde
  // el ADR 0007 cambiar de año ya no pide nada a la red, pero repintar una provincia
  // grande sigue costando y un intervalo fijo encadenaría repintados.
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

  // Municipios cuya banda cruza el cero, para que la leyenda del rayado lleve su
  // número. En Navarra son 207 de 272: el rayado no es un caso raro, es la mayoría.
  const sinSignoN = modo === "prediccion" && geo ? cuentaSinSigno(geo.features) : 0;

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
    } else if (modo === "incertidumbre") {
      // La anchura de la banda no viene como campo: se calcula de los dos extremos
      // que /prediccion.geojson ya trae. Mismo patrón que `indice` con sus pesos.
      fillColor = color(esc.buckets, anchuraBanda(f?.properties ?? null));
    } else if (modo === "prediccion") {
      const props = f?.properties ?? null;
      const cambio = (props?.cambio_pct as number | null) ?? null;
      const clase = indiceDeBucket(esc.buckets, cambio);
      // El municipio conserva el color de lo que predice el modelo y encima lleva el
      // rayado si el modelo no distingue el signo: las dos cosas son ciertas a la vez.
      fillColor = clase != null && sinSigno(props) ? `url(#duda-${clase})` : color(esc.buckets, cambio);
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
      <PatronesDuda />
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
        {vista === "metodologia" ? (
          <m.div key="metodologia" style={{ position: "absolute", inset: 0 }} {...CROSSFADE}>
          <Metodologia />
          </m.div>
        ) : vista === "resumen" ? (
          <m.div key="resumen" style={{ position: "absolute", inset: 0 }} {...CROSSFADE}>
          <LimiteError que="el resumen">
            <Dashboard
              prov={prov}
              ambitoNombre={provincias.find((p) => p.cod === prov)?.nombre ?? "España"}
              onSelect={(c) => { setVista("mapa"); setCodSel(c); }}
              onCapa={(m) => { setVista("mapa"); setModo(m); }}
            />
          </LimiteError>
          </m.div>
        ) : (
        <m.div key="mapa" style={{ position: "absolute", inset: 0 }} {...CROSSFADE}>
        <LimiteError que="el mapa">
        <MapContainer center={[42.0, -4.5]} zoom={9} style={{ height: "100%" }} zoomControl={false}>
          {/* El fondo va atenuado a propósito: el mapa base es contexto, y el estilo
              estándar de OSM (verdes, carreteras rojas) compite con los azules del
              coroplético, que es el dato. */}
          <TileLayer url={TILES_URL} attribution={TILES_ATTR} opacity={TILES_OPACIDAD} />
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
          <Encuadre geo={geo} />
          <Leyenda
            titulo={esc.titulo}
            buckets={esc.buckets}
            sufijo={esc.sufijo}
            categorias={categorias}
            lectura={esc.lectura}
            patron={
              sinSignoN > 0
                ? `rayado: sin signo (${sinSignoN} de ${geo?.features.length ?? 0})`
                : null
            }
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
            Sin datos de «{esc.etiqueta}» para esta provincia{anioSel ? ` en ${anioSel}` : ""}.
          </div>
        )}
        </div>
        {vista === "mapa" && anios.length > 0 && (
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
              narrativa={narrativa}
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
