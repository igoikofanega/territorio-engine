import "leaflet/dist/leaflet.css";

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
import { useEffect, useState } from "react";
import { GeoJSON, MapContainer, ScaleControl, TileLayer, useMap, ZoomControl } from "react-leaflet";

import Ficha from "./components/Ficha";
import Leyenda from "./components/Leyenda";
import Comparar from "./components/Comparar";
import Dashboard from "./components/Dashboard";
import Metodologia from "./components/Metodologia";
import Recomendador from "./components/Recomendador";
import Sidebar from "./components/Sidebar";
import TopBar from "./components/TopBar";
import { color, combinaCustom, DEMOGRAFIA_COLORES, DEMOGRAFIA_LEYENDA, ESCALAS, INFLEXION_COLORES, INFLEXION_LEYENDA, LISA_COLORES, LISA_LEYENDA, PALETA_CAT, PESOS_DEFECTO, tooltip } from "./escalas";
import { CLAVES_INDICE, type FichaData, type Modo, type NoticiasData, type NarrativaData, type Pesos, type Prov, type Vista } from "./types";

const API = "/api"; // proxy de Vite → contenedor api (ver vite.config.ts)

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
  const [geometria, setGeometria] = useState<Geometria | null>(null);
  const [valores, setValores] = useState<Valores | null>(null);
  const [prov, setProv] = useState("31"); // Navarra por defecto
  const [modo, setModo] = useState<Modo>("poblacion");
  const [anios, setAnios] = useState<number[]>([]);
  const [anioSel, setAnioSel] = useState<number | null>(null);
  const [geo, setGeo] = useState<FeatureCollection | null>(null);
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
  const esc = ESCALAS[modo];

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

  // La narrativa va en su propia petición por lo mismo que las noticias: es opcional y
  // puede no existir para un municipio, así que su fallo no debe dejar la ficha sin datos.
  useEffect(() => {
    if (!codSel) { setNarrativa(null); return; }
    setNarrativa(null);
    fetch(`${API}/municipio/${codSel}/narrativa`)
      .then((r) => r.json())
      .then(setNarrativa)
      .catch(() => setNarrativa(null));
  }, [codSel]);

  useEffect(() => {
    fetch(`${API}/provincias`).then((r) => r.json()).then(setProvincias).catch(() => {});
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
  }, [geometria, valores, anioSel]);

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

  const estiloBase = (f?: Feature): PathOptions => {
    let fillColor = "#e2e8f0";
    if (modo.startsWith("lisa_")) {
      fillColor = LISA_COLORES[(f?.properties?.categoria as string) ?? ""] ?? "#e2e8f0";
    } else if (modo === "inflexion") {
      fillColor = INFLEXION_COLORES[(f?.properties?.tipo as string) ?? ""] ?? "#e8e8e8";
    } else if (modo === "demografia") {
      fillColor = DEMOGRAFIA_COLORES[(f?.properties?.tipo as string) ?? ""] ?? "#e8e8e8";
    } else if (esc.categorico) {
      const c = f?.properties?.cluster as number | null;
      fillColor = c != null ? PALETA_CAT[c % PALETA_CAT.length] : "#e2e8f0";
    } else if (modo === "indice") {
      fillColor = color(esc.buckets, combinaCustom(f?.properties ?? null, pesos));
    } else {
      fillColor = color(esc.buckets, (f?.properties?.[esc.campo] as number | null) ?? null);
    }
    const seleccionado = codSel != null && f?.properties?.cod_municipio === codSel;
    return seleccionado
      ? { fillColor, weight: 2.5, color: "#0050cb", fillOpacity: 0.9 }
      : { fillColor, weight: 0.6, color: "#ffffff", fillOpacity: 0.85 };
  };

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
          anios={anios}
          anioSel={anioSel}
          onAnio={setAnioSel}
          pesos={pesos}
          onPesos={setPesos}
          onSelectMunicipio={setCodSel}
          onColapsar={() => setSidebarAbierta(false)}
          onRecomendador={() => setRecomendadorAbierto((v) => !v)}
          onComparar={() => setCompararAbierto(true)}
          vista={vista}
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
        <div style={{ flex: 1, position: "relative", minHeight: 0 }}>
        <AnimatePresence mode="wait" initial={false}>
        {vista === "metodologia" ? (
          <m.div key="metodologia" style={{ position: "absolute", inset: 0 }} {...CROSSFADE}>
          <Metodologia />
          </m.div>
        ) : vista === "resumen" ? (
          <m.div key="resumen" style={{ position: "absolute", inset: 0 }} {...CROSSFADE}>
          <Dashboard
            prov={prov}
            ambitoNombre={provincias.find((p) => p.cod === prov)?.nombre ?? "España"}
            onSelect={(c) => { setVista("mapa"); setCodSel(c); }}
          />
          </m.div>
        ) : (
        <m.div key="mapa" style={{ position: "absolute", inset: 0 }} {...CROSSFADE}>
        <MapContainer center={[42.0, -4.5]} zoom={9} style={{ height: "100%" }} zoomControl={false}>
          {/* El fondo va atenuado a propósito: el mapa base es contexto, y el estilo
              estándar de OSM (verdes, carreteras rojas) compite con los azules del
              coroplético, que es el dato. */}
          <TileLayer url={TILES_URL} attribution={TILES_ATTR} opacity={TILES_OPACIDAD} />
          {geo && (
            <GeoJSON
              key={`${prov}-${modo}-${anioSel}-${codSel ?? ""}-${modo === "indice" ? CLAVES_INDICE.map((k) => pesos[k].toFixed(2)).join(",") : ""}`}
              data={geo}
              style={estiloBase}
              onEachFeature={(f: Feature, layer: Layer) => {
                layer.bindTooltip(tooltip(modo, f.properties, modo === "indice" ? pesos : undefined), { sticky: true });
                layer.on("click", () => {
                  const cod = (f.properties as GeoJsonProperties)?.cod_municipio as string | undefined;
                  if (cod) setCodSel(cod);
                });
                layer.on("mouseover", () => {
                  (layer as L.Path).setStyle({ weight: 2, color: "#334155" });
                  (layer as L.Path).bringToFront();
                });
                layer.on("mouseout", () => {
                  (layer as L.Path).setStyle(estiloBase(f));
                });
              }}
            />
          )}
          <ZoomControl position="bottomleft" />
          <ScaleControl position="bottomleft" imperial={false} />
          <FitBounds geo={geo} />
          <Leyenda
            titulo={esc.titulo}
            buckets={esc.buckets}
            sufijo={esc.sufijo}
            categorias={categorias}
            lectura={esc.lectura}
            nota={modo === "indice" && pesosDirty ? "pesos ajustados" : null}
          />
        </MapContainer>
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
        {codSel && (
          <Ficha
            key="ficha"
            ficha={ficha}
            noticias={noticias}
            narrativa={narrativa}
            onClose={() => setCodSel(null)}
            onSelect={(c) => setCodSel(c)}
          />
        )}
        </AnimatePresence>
        </div>
      </div>
    </div>
  );
}
