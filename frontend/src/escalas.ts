import type { GeoJsonProperties } from "geojson";
import {
  Baby,
  Briefcase,
  CloudSun,
  CircleHelp,
  Compass,
  Flame,
  Home,
  Hourglass,
  type LucideIcon,
  MapPinOff,
  Milestone,
  Shapes,
  Siren,
  Snowflake,
  Sparkles,
  Store,
  Sun,
  Target,
  Wifi,
  Wind,
  TrendingUp,
  UsersRound,
  Users,
  Wallet,
} from "lucide-react";

import { ANCHO_CONFIANZA, anchuraBanda, sinSigno } from "./incertidumbre";
import { CLAVES_INDICE, type ClaveIndice, type Modo, type Pesos } from "./types";

/* ══════════════════════════════════════════════════════════════════════════
   RAMPAS · de veinte sueltas a cinco sistémicas

   Antes esto mezclaba Blues, Purples, RdBu, Spectral, YlOrRd y PuRd sin nada en
   común: veinte rampas de ColorBrewer elegidas capa a capa. El coste no era
   estético — era que el lector no podía transferir nada de una capa a la
   siguiente, porque "oscuro" no significaba lo mismo dos veces.

   Ahora son cinco, y cada una tiene un trabajo:
     TIERRA      magnitud, oscuro = más
     ESMERALDA   magnitud donde "más es mejor"
     DIVERGENTE  cambio con signo, centro neutro
     SEMAFORO    estado (riesgo), la bandera literalmente
     CATEGORICA  identidad sin orden implícito

   Los umbrales de cada capa NO cambian: son los mismos números que ya usaba el
   código, sólo repintados. Lo que cambia es que ahora hay un sistema.

   Todas están validadas con el validador de la skill `dataviz` contra el papel
   del mapa (--papel #F5F1EA, ver index.css), no contra blanco: sobre papel el
   extremo claro de una rampa tiene que despegarse del fondo o la clase más baja
   del coropleta desaparece. Las paletas del mockup fallaban justo ahí (1,05:1).
   ══════════════════════════════════════════════════════════════════════════ */

/** Secuencial cálida. Un solo hue (45°), L monótona con saltos ≥0.06, extremo
 *  claro a 2,33:1 sobre el papel. Oscuro = más. */
const TIERRA = ["#4F1B00", "#6A2801", "#863605", "#9F481A", "#B65D31", "#CA744B", "#DC8C68"];

/** Secuencial fría, para las capas donde más es mejor. Un solo hue (158°),
 *  extremo claro a 2,15:1 sobre el papel. */
const ESMERALDA = ["#013820", "#044C2E", "#00633B", "#19784D", "#348D60", "#51A176", "#6FB58D"];

/* Divergente: azul foral ↔ carmín, gris cálido al centro.
   El rediseño la proponía esmeralda ↔ carmín, por la bandera. No se puede: los
   dos polos oscuros quedan a ΔE 4,7 en deuteranopia, o sea que "crece mucho" y
   "cae mucho" son el MISMO color para quien tiene esa condición. Es exactamente
   el fallo que ya se corrigió una vez cambiando RdYlGn por RdBu, y la identidad
   no es razón para reintroducirlo: el polo positivo se queda en azul.
   Así medida: polos ΔE 20,0 (protanopia) / 24,8 (visión normal); peor par
   adyacente ΔE 13,0 (deuteranopia) / 17,9 (normal).
   Cinco clases y no siete: con siete, el paso neutro y su vecino caían a ΔE 9,5
   en visión normal, justo donde el signo cambia — que es lo único que esta rampa
   tiene que comunicar. */
export const COLOR_CRECE = "#004D8F";
export const COLOR_DECAE = "#831B16";
const NEUTRO = "#AFAAA3";
const DIVERGENTE = [COLOR_CRECE, "#448BCB", NEUTRO, "#CD6151", COLOR_DECAE];

/* La misma pareja de hues (azul 250°, carmín 29°) escalonada para seis clases sin
   neutro. Hace falta porque hay capas —el punto de inflexión— donde no existe una
   categoría neutra: son tres formas de mejorar y tres de empeorar, y el "sin
   cambio" no es una sexta parte sino la ausencia de dato.
   No se puede sacar rebanando la de cinco: tres pasos del mismo hue entre L 0,42 y
   0,62 caen a ΔE 9,3 en visión normal. Necesita el rango entero (L 0,34-0,72), y
   entonces sus polos ya no son los de la de cinco. Dos escalonados de la misma
   pareja, cada uno medido para su número de clases.
   Así medida: peor par adyacente ΔE 18,8 (CVD) / 19,0 (visión normal). */
const DIVERGENTE_6 = ["#003968", "#226FB3", "#60AAF3", "#EF8070", "#AE4539", "#6F0000"];

/* Semáforo de riesgo (ver ml/riesgo.py CORTES): la bandera, literalmente —
   esmeralda, oro, carmín. Los nombres son los que devuelve `ficha.riesgo.nivel`.
   Verde/rojo es el par intrínsecamente más difícil para daltonismo y aquí queda
   en ΔE 6,3 (deuteranopia): dentro de la banda 6-8, que es legal SÓLO con
   codificación secundaria. Es decir: en riesgo, el color NUNCA va solo — icono y
   etiqueta son obligatorios (ver Leyenda.tsx y Escenarios.tsx). */
export const RIESGO_COLORES: Record<"rojo" | "ambar" | "verde", string> = {
  rojo: "#A6132B",
  ambar: "#C8952A",
  verde: "#1E7A55",
};

/* Categórica. El mockup igualaba croma y luminosidad "para que ninguna categoría
   pesara más que otra"; el efecto real era el contrario: con la L igualada, dos
   de las ocho quedaban a ΔE 2,9 en VISIÓN NORMAL — el mismo color. Aquí la L
   alterna a propósito, que es lo que da la separación.
   Medida: peor par adyacente ΔE 14,2 (CVD) / 19,6 (normal).

   TOPE DE SERIES — importante. En un coropleta cualquier municipio puede ser
   vecino de cualquier otro, así que el par que importa no es el adyacente en la
   leyenda sino TODOS los pares. Y con ocho colores eso no lo pasa ninguna
   ordenación: aquí el peor par (#006338 vs #804E03) cae a ΔE 4,6 en protanopia.
   No es un defecto de esta paleta concreta, es el techo de ocho categorías en un
   mapa. Sólo las TRES primeras aguantan todos los pares (ΔE 8,9 CVD / 20,4
   normal). Consecuencia práctica: toda capa categórica tiene que nombrar la
   categoría —leyenda y tooltip, nunca sólo el color—, y las categorías más
   frecuentes van en las primeras ranuras. */
export const PALETA_CAT = [
  "#FC8680", "#804E03", "#979C35", "#006338",
  "#2AC1C8", "#0271B1", "#9B92E5", "#88427F",
];

/** Municipio sin dato en la capa activa. Beige apagado: ni blanco (se
 *  confundiría con el papel) ni gris frío (rompería la gama). */
export const SIN_DATO = "#DCD5C8";

/** Toma `n` pasos repartidos por toda la rampa, extremos incluidos.
 *  Coger los `n` primeros dejaría fuera el extremo claro y cada capa usaría un
 *  trozo distinto del rango; así todas recorren la rampa entera. */
function pasos(rampa: string[], n: number): string[] {
  if (n >= rampa.length) return rampa.slice(0, n);
  return Array.from({ length: n }, (_, i) => rampa[Math.round((i * (rampa.length - 1)) / (n - 1))]);
}

/** Reparte una rampa en buckets a partir de los umbrales ya existentes.
 *  Los umbrales van de mayor a menor, igual que la rampa de oscuro a claro. */
function buckets(umbrales: number[], rampa: string[]): [number, string][] {
  const tonos = pasos(rampa, umbrales.length);
  return umbrales.map((u, i) => [u, tonos[i]] as [number, string]);
}

const FUT_BUCKETS: [number, string][] = buckets([20, 5, -5, -15, -1000], DIVERGENTE);

/* Cuánta duda tiene el modelo, en puntos de anchura de la banda. Tierra porque es
   una magnitud y oscuro = más, como el resto de las secuenciales; y los cortes NO
   son redondos por gusto: son los de `ANCHO_CONFIANZA`, los mismos con los que la
   ficha dice "confianza alta/media/baja". Un mapa que cortara por otros números
   contradiría a la ficha del municipio que acabas de pulsar. */
const ANCHURA_BUCKETS: [number, string][] = buckets(
  [ANCHO_CONFIANZA.media, ANCHO_CONFIANZA.alta, 0],
  TIERRA,
);

export const ESCALAS: Record<
  Modo,
  {
    endpoint: string; etiqueta: string; icono: LucideIcon; titulo: string; campo: string; sufijo: string;
    anios?: string; categorico?: boolean; buckets: [number, string][];
    /** Línea corta bajo la leyenda, solo donde el color no se explica solo (divergentes,
     * o hue que no sigue la convención "oscuro = más"). El resto no la necesita: el
     * rango con su unidad ya dice lo que hace falta. */
    lectura?: string;
  }
> = {
  arquetipos: {
    endpoint: "arquetipos.geojson", etiqueta: "Arquetipos", icono: Shapes, titulo: "Arquetipos", campo: "cluster", sufijo: "", categorico: true, buckets: [],
  },
  indice: {
    endpoint: "indice.geojson", etiqueta: "¿Dónde vivir?", icono: Compass, titulo: "Índice 0-100", campo: "score", sufijo: "/100",
    buckets: buckets([70, 55, 45, 30, 0], ESMERALDA),
  },
  poblacion: {
    endpoint: "coropleta.geojson", etiqueta: "Población", icono: Users, titulo: "Habitantes", campo: "poblacion_total", sufijo: " hab", anios: "poblacion/anios",
    buckets: buckets([100000, 20000, 5000, 1000, 500, 100, 0], TIERRA),
  },
  renta: {
    endpoint: "renta.geojson", etiqueta: "Renta", icono: Wallet, titulo: "Renta €/persona", campo: "renta", sufijo: " €", anios: "renta/anios",
    buckets: buckets([20000, 15000, 12000, 9000, 0], ESMERALDA),
  },
  alquiler: {
    endpoint: "alquiler.geojson", etiqueta: "Alquiler", icono: Home, titulo: "Alquiler €/m²", campo: "alquiler", sufijo: " €/m²", anios: "alquiler/anios",
    buckets: buckets([12, 9, 7, 5, 0], TIERRA),
  },
  paro: {
    endpoint: "paro.geojson", etiqueta: "Paro", icono: Briefcase, titulo: "Paro ‰ hab", campo: "paro_1000", sufijo: "‰", anios: "paro/anios",
    buckets: buckets([150, 100, 60, 30, 0], TIERRA),
  },
  extranjeros: {
    endpoint: "extranjeros.geojson", etiqueta: "Extranjeros", icono: UsersRound, titulo: "% población extranjera", campo: "pct_extranjeros", sufijo: "%", anios: "extranjeros/anios",
    buckets: buckets([25, 15, 10, 5, 0], ESMERALDA),
  },
  fibra: {
    endpoint: "fibra.geojson", etiqueta: "Fibra / banda ancha", icono: Wifi, titulo: "% hogares con fibra (FTTH)", campo: "pct_fibra", sufijo: "%",
    buckets: buckets([95, 80, 50, 20, 0], ESMERALDA),
  },
  aire: {
    endpoint: "aire.geojson", etiqueta: "Calidad del aire", icono: Wind, titulo: "PM2.5 media anual (µg/m³)", campo: "pm25", sufijo: " µg/m³",
    // más oscuro = más contaminación (referencia OMS: 5 µg/m³ anual)
    buckets: buckets([15, 12, 10, 7, 0], TIERRA),
  },
  servicios: {
    endpoint: "servicios.geojson", etiqueta: "Servicios", icono: Store, titulo: "Servicios ‰ hab (OSM)", campo: "serv_1000", sufijo: "‰",
    buckets: buckets([8, 4, 2, 1, 0], ESMERALDA),
  },
  clima: {
    endpoint: "clima.geojson", etiqueta: "Clima", icono: CloudSun, titulo: "Temp. media °C", campo: "temp", sufijo: " °C",
    // La temperatura es divergente de nacimiento: la rampa va del azul al carmín
    // con el neutro en medio, en vez de inventarse una escala propia.
    buckets: [[18, COLOR_DECAE], [15, "#CD6151"], [12, NEUTRO], [9, "#448BCB"], [0, COLOR_CRECE]],
    lectura: "Rojo = más cálido · Azul = más frío",
  },
  aislamiento: {
    endpoint: "aislamiento.geojson", etiqueta: "Aislamiento", icono: MapPinOff, titulo: "Km a sanidad", campo: "km_salud", sufijo: " km",
    buckets: buckets([20, 10, 5, 2, 0], TIERRA),
  },
  sol: {
    endpoint: "clima.geojson", etiqueta: "Días de sol", icono: Sun, titulo: "Días despejados/año", campo: "dias_despejados", sufijo: " días",
    buckets: buckets([120, 90, 60, 40, 0], TIERRA),
  },
  frio: {
    endpoint: "clima.geojson", etiqueta: "Frío invernal", icono: Snowflake, titulo: "Media de mínimas (°C)", campo: "temp_min_media", sufijo: " °C",
    buckets: [[12, "#CD6151"], [8, NEUTRO], [5, "#448BCB"], [2, "#2E6FA8"], [-100, COLOR_CRECE]],
    lectura: "Azul = inviernos más duros",
  },
  envejecimiento: {
    endpoint: "envejecimiento.geojson", etiqueta: "Envejecimiento", icono: Hourglass, titulo: "Índice envejec.", campo: "indice", sufijo: "", anios: "envejecimiento/anios",
    buckets: buckets([400, 200, 120, 80, 40, 0], TIERRA),
  },
  lisa_crecimiento: {
    endpoint: "lisa.geojson?var=crecimiento", etiqueta: "Hot spots crecimiento", icono: Flame, titulo: "Clusters de crecimiento (LISA)", campo: "categoria", sufijo: "", categorico: true, buckets: [],
  },
  lisa_renta: {
    endpoint: "lisa.geojson?var=renta", etiqueta: "Hot spots renta", icono: Flame, titulo: "Clusters de renta (LISA)", campo: "categoria", sufijo: "", categorico: true, buckets: [],
  },
  rendimiento: {
    endpoint: "rendimiento.geojson", etiqueta: "Contra pronóstico", icono: Target, titulo: "Residuo vs predicho (pp)", campo: "residuo", sufijo: " pp",
    // divergente RdBu: azul = sobre-rinde, rojo = bajo-rinde
    buckets: buckets([15, 5, -5, -15, -1000], DIVERGENTE),
    lectura: "Azul = crece más de lo esperado · Rojo = crece menos",
  },
  inflexion: {
    endpoint: "inflexion.geojson", etiqueta: "Punto de inflexión", icono: Milestone, titulo: "¿Cómo cambió la tendencia?", campo: "tipo", sufijo: "", categorico: true, buckets: [],
  },
  demografia: {
    endpoint: "demografia.geojson", etiqueta: "Motor demográfico", icono: Baby, titulo: "¿Qué mueve la población?", campo: "tipo", sufijo: "", categorico: true, buckets: [],
  },
  prediccion: {
    endpoint: "prediccion.geojson", etiqueta: "Predicción ML", icono: Sparkles, titulo: "Cambio a 2028", campo: "cambio_pct", sufijo: "%",
    buckets: FUT_BUCKETS,
    lectura: "Azul = gana población · Rojo = pierde · Rayado = el modelo no distingue el signo",
  },
  incertidumbre: {
    endpoint: "prediccion.geojson", etiqueta: "Cuánta duda", icono: CircleHelp, titulo: "Anchura de la banda", campo: "anchura", sufijo: " pp",
    buckets: ANCHURA_BUCKETS,
    lectura: "Oscuro = el modelo duda más. Los cortes son los de la confianza de la ficha.",
  },
  futuro: {
    endpoint: "futuro.geojson", etiqueta: "Futuro (tendencia)", icono: TrendingUp, titulo: "Cambio a 2035", campo: "cambio_pct", sufijo: "%",
    buckets: FUT_BUCKETS,
    lectura: "Azul = gana población · Rojo = pierde población",
  },
  futuro_cohorte: {
    endpoint: "futuro-cohorte.geojson", etiqueta: "Futuro (cohorte)", icono: Baby, titulo: "Cambio a 2037", campo: "cambio_pct", sufijo: "%",
    buckets: FUT_BUCKETS,
    lectura: "Azul = gana población · Rojo = pierde población",
  },
  riesgo: {
    endpoint: "riesgo.geojson", etiqueta: "Riesgo despoblación", icono: Siren, titulo: "P(pérdida fuerte) %", campo: "prob", sufijo: "%",
    // semáforo: verde <30, ámbar 30-60, rojo >=60. Verde/rojo es intrínsecamente el par
    // más difícil para daltonismo (son los dos extremos del eje de confusión), pero pasa
    // el chequeo (ΔE 11,0 deuteranopia, por encima del suelo de 8): se mantiene por su
    // valor cultural de semáforo. Verde/ámbar queda en la banda de aviso (ΔE 6-8), así
    // que aquí SÍ es obligatorio el icono + etiqueta (nunca solo el color): ver Leyenda
    // y Escenarios.tsx.
    buckets: [[60, RIESGO_COLORES.rojo], [30, RIESGO_COLORES.ambar], [0, RIESGO_COLORES.verde]],
    lectura: "Probabilidad de perder más del 10% de población en 5 años",
  },
};

/* LISA no es una capa categórica: es un eje con signo (alto ↔ bajo) con el "no
   significativo" en medio. Estaba pintada con cinco colores sueltos de ColorBrewer;
   ahora es la divergente, que es lo que siempre fue. Se conserva la convención
   cartográfica —HH cálido, LL frío— porque es la que espera quien lee un LISA. */
export const LISA_COLORES: Record<string, string> = {
  "alto-alto": COLOR_DECAE,
  "alto-bajo": "#CD6151",
  ns: NEUTRO,
  "bajo-alto": "#448BCB",
  "bajo-bajo": COLOR_CRECE,
};
export const LISA_LEYENDA = [
  { color: COLOR_DECAE, label: "Hot spot (alto entre altos)" },
  { color: "#CD6151", label: "Outlier alto entre bajos" },
  { color: NEUTRO, label: "No significativo" },
  { color: "#448BCB", label: "Outlier bajo entre altos" },
  { color: COLOR_CRECE, label: "Cold spot (bajo entre bajos)" },
];

/* El tipo de giro: tres formas de mejorar y tres de empeorar, ordenadas. No hay
   categoría neutra entre ellas —el "sin cambio" es la ausencia de dato— así que
   usa la divergente de seis, sin paso neutro. Antes iba en verde↔rojo, que es el
   par que peor se comporta en daltonismo. */
export const INFLEXION_COLORES: Record<string, string> = {
  remonta: DIVERGENTE_6[0],
  acelera: DIVERGENTE_6[1],
  "frena caída": DIVERGENTE_6[2],
  frena: DIVERGENTE_6[3],
  "se hunde": DIVERGENTE_6[4],
  "acelera caída": DIVERGENTE_6[5],
};
export const INFLEXION_LEYENDA = [
  { color: DIVERGENTE_6[0], label: "Remonta (caía y sube)" },
  { color: DIVERGENTE_6[1], label: "Acelera crecimiento" },
  { color: DIVERGENTE_6[2], label: "Frena la caída" },
  { color: DIVERGENTE_6[3], label: "Frena crecimiento" },
  { color: DIVERGENTE_6[4], label: "Se hunde (subía y cae)" },
  { color: DIVERGENTE_6[5], label: "Acelera la caída" },
  { color: SIN_DATO, label: "Sin inflexión clara" },
];

/* Los cinco motores están ordenados de más a menos salud demográfica, así que van
   sobre la divergente de cinco. "Sostenido por migración" iba en morado por ser
   cualitativamente distinto —crece, pero por una sola vía—; ese matiz lo cuenta la
   etiqueta, y el color se reserva para el eje, que es lo que el mapa compara. */
export const DEMOGRAFIA_COLORES: Record<string, string> = {
  "doble motor": DIVERGENTE[0],
  "sostenido por migración": DIVERGENTE[1],
  "migración frena la caída": DIVERGENTE[2],
  "pierde por éxodo": DIVERGENTE[3],
  "doble declive": DIVERGENTE[4],
};
export const DEMOGRAFIA_LEYENDA = [
  { color: DIVERGENTE[0], label: "Doble motor (nace y llega gente)" },
  { color: DIVERGENTE[1], label: "Sostenido por migración" },
  { color: DIVERGENTE[2], label: "Migración frena la caída" },
  { color: DIVERGENTE[3], label: "Pierde por éxodo" },
  { color: DIVERGENTE[4], label: "Doble declive" },
  { color: SIN_DATO, label: "Sin datos" },
];

// Agrupación de modos para la sidebar, por PREGUNTA en vez de por procedencia del dato.
// Antes era "Hoy" (13 capas en una lista plana, con scroll) · "Síntesis" (7) · "Futuro"
// (4): un laberinto de 24 opciones que obligaba a leer la lista entera para encontrar
// una capa. Cada grupo separa lo que se consulta a menudo (`modos`, siempre visible) de
// lo que es más de analista (`secundarios`, plegado por defecto vía `Seccion`): pasa de
// 24 ítems siempre a la vista a 11, con dos desplegables de 5 y 8.
export const GRUPOS_MODOS: { titulo: string; modos: Modo[]; secundarios?: Modo[] }[] = [
  { titulo: "Quién vive", modos: ["poblacion", "extranjeros", "envejecimiento"] },
  {
    titulo: "Cómo se vive",
    modos: ["renta", "paro", "alquiler", "servicios", "fibra"],
    secundarios: ["aire", "aislamiento", "clima", "sol", "frio"],
  },
  {
    titulo: "Qué se espera",
    modos: ["indice", "prediccion", "incertidumbre", "riesgo"],
    secundarios: [
      "futuro", "futuro_cohorte", "rendimiento", "inflexion", "demografia", "arquetipos",
      "lisa_crecimiento", "lisa_renta",
    ],
  },
];

export const PESOS_DEFECTO: Pesos = { renta: 0.25, paro: 0.20, alquiler: 0.20, envejecimiento: 0.15, servicios: 0.20 };
const CAMPO_COMP: Record<ClaveIndice, string> = {
  renta: "c_renta", paro: "c_paro", alquiler: "c_alquiler", envejecimiento: "c_envejecimiento", servicios: "c_servicios",
};

export function combinaCustom(p: GeoJsonProperties, w: Pesos): number | null {
  const props = p ?? {};
  let num = 0, den = 0;
  for (const k of CLAVES_INDICE) {
    const v = props[CAMPO_COMP[k]] as number | null | undefined;
    if (v == null) continue;
    num += w[k] * v;
    den += w[k];
  }
  return den > 0 ? Math.round((num / den) * 10) / 10 : null;
}

/** En qué clase de la rampa cae un valor, o `null` si no hay dato. Existe aparte de
 *  `color()` porque el rayado de la predicción necesita el ÍNDICE: hay un patrón SVG
 *  por clase, y el patrón tiene que llevar el color de su clase debajo de las rayas. */
export function indiceDeBucket(buckets: [number, string][], v: number | null): number | null {
  if (v == null) return null;
  for (let i = 0; i < buckets.length; i++) if (v >= buckets[i][0]) return i;
  return buckets.length - 1;
}

export function color(buckets: [number, string][], v: number | null): string {
  const i = indiceDeBucket(buckets, v);
  return i == null ? SIN_DATO : buckets[i][1];
}

export function tooltip(modo: Modo, p: GeoJsonProperties, pesos?: Pesos): string {
  const props = p ?? {};
  if (modo === "indice") {
    const f = (v: unknown) => (v == null ? "—" : Math.round(v as number));
    const score = pesos ? combinaCustom(p, pesos) : (props.score as number | null);
    return `${props.nombre}: ${score ?? "—"}/100 · renta ${f(props.c_renta)} · empleo ${f(props.c_paro)} · asequibilidad ${f(props.c_alquiler)} · vitalidad ${f(props.c_envejecimiento)} · servicios ${f(props.c_servicios)}`;
  }
  if (modo === "servicios") {
    return `${props.nombre}: ${props.serv_1000 ?? "—"}‰ hab · salud ${props.n_salud ?? 0} · educación ${props.n_educacion ?? 0} · comercio ${props.n_comercio ?? 0}`;
  }
  if (modo === "clima") {
    return `${props.nombre}: ${props.temp ?? "—"} °C · ${props.precip ?? "—"} mm/año`;
  }
  if (modo === "arquetipos") {
    return `${props.nombre}: arquetipo ${props.cluster ?? "—"} · ${props.etiqueta ?? ""}`;
  }
  if (modo === "aislamiento") {
    return `${props.nombre}: sanidad a ${props.km_salud ?? "—"} km · educación a ${props.km_educacion ?? "—"} km · capital a ${props.km_capital ?? "—"} km`;
  }
  if (modo === "aire") {
    return `${props.nombre}: PM2.5 ${props.pm25 ?? "—"} · NO₂ ${props.no2 ?? "—"} · PM10 ${props.pm10 ?? "—"} µg/m³`;
  }
  if (modo === "rendimiento") {
    const r = props.residuo as number | null;
    const texto = r == null ? "sin datos" : r >= 0 ? `crece ${r} pp MÁS de lo predicho` : `crece ${Math.abs(r)} pp MENOS de lo predicho`;
    return `${props.nombre}: ${texto}`;
  }
  if (modo === "riesgo") {
    const niveles: Record<string, string> = { verde: "riesgo bajo", ambar: "riesgo medio", rojo: "riesgo ALTO" };
    return `${props.nombre}: ${niveles[(props.nivel as string) ?? ""] ?? "sin datos"} · P(pérdida fuerte a 5 años) = ${props.prob ?? "—"}%`;
  }
  if (modo.startsWith("lisa_")) {
    const cat = (props.categoria as string) ?? "—";
    const etiqueta = cat === "ns" ? "no significativo" : cat;
    const unidad = modo === "lisa_renta" ? " €" : "%";
    return `${props.nombre}: ${etiqueta} · valor ${props.valor ?? "—"}${unidad} (p=${props.p ?? "—"})`;
  }
  if (modo === "inflexion") {
    const tipo = props.tipo as string | null;
    if (!tipo) return `${props.nombre}: sin inflexión clara`;
    return `${props.nombre}: ${tipo} en ${props.anio_inflexion} (${props.pend_antes}→${props.pend_despues} hab/año)`;
  }
  if (modo === "demografia") {
    const tipo = props.tipo as string | null;
    if (!tipo) return `${props.nombre}: sin datos`;
    const veg = props.saldo_vegetativo as number, mig = props.saldo_migratorio as number;
    return `${props.nombre}: ${tipo} · vegetativo ${veg >= 0 ? "+" : ""}${veg}, migratorio ${mig >= 0 ? "+" : ""}${mig}`;
  }
  if (modo === "prediccion") {
    const c = props.cambio_pct as number | null;
    const signo = c != null && c > 0 ? "+" : "";
    const banda = props.cambio_inf != null ? ` (entre ${props.cambio_inf}% y ${props.cambio_sup}%)` : "";
    // Cuando la banda cruza el cero, el titular NO puede ser el número central: leer
    // "+2,2%" sobre un municipio del que el modelo no sabe ni el signo es exactamente
    // lo que este trabajo viene a quitar del mapa.
    if (sinSigno(props)) {
      return `${props.nombre}: el modelo no distingue si crece o se vacía${banda} · ${props.drivers ?? ""}`;
    }
    return `${props.nombre}: ${c != null ? signo + c + "%" : "—"}${banda} → ${props.pob_proyectada ?? "—"} hab (${props.anio_horizonte ?? ""}) · ${props.drivers ?? ""}`;
  }
  if (modo === "incertidumbre") {
    const a = anchuraBanda(props);
    if (a == null) return `${props.nombre}: sin predicción`;
    const lectura = sinSigno(props) ? "sin signo determinado" : "el signo sí está claro";
    return `${props.nombre}: banda de ${a} pp (de ${props.cambio_inf}% a ${props.cambio_sup}%) · ${lectura}`;
  }
  if (modo.startsWith("futuro")) {
    const c = props.cambio_pct;
    const signo = c != null && c > 0 ? "+" : "";
    return `${props.nombre}: ${props.trayectoria ?? "—"} (${c != null ? signo + c + "%" : "—"} → ${props.pob_proyectada ?? "—"} hab en ${props.anio_horizonte ?? ""})`;
  }
  const esc = ESCALAS[modo];
  return `${props.nombre}: ${props[esc.campo] ?? "—"}${esc.sufijo}`;
}
