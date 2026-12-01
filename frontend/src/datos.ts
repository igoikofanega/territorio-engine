/**
 * Lo que antes servía la API, leído de ficheros estáticos. ADR 0008.
 *
 * Siete de los nueve endpoints eran volcados y aquí son una descarga. Los otros dos
 * —`/buscar` y `/recomendar`— movían lógica, y esa lógica vive ahora en este fichero:
 * `buscar` y `recomendar` son traducciones del SQL y del Python que había en la API.
 * **Si alguien cambia una, el resultado deja de ser el que se comparó**: la equivalencia
 * con los endpoints se midió exhaustivamente antes del corte (docs/evaluacion/).
 */
import { cacheado, traer } from "./capas";
import type { FichaData, NarrativaData, NoticiasData, Prov, Sugerencia } from "./types";

const BASE = "/datos";

export type ProvinciasDatos = { provincias: Prov[]; total: number; noticias: string[] };

/** `municipios[i] = [cod, nombre, cod_provincia, nombre_normalizado]`, ya en el orden de
 *  la colación de la base: la posición es el tercer criterio de orden de `buscar`. */
export type BuscarDatos = { provincias: Record<string, string>; municipios: [string, string, string, string][] };

export type IndiceDatos = { provincias: Record<string, string>; columnas: string[]; filas: unknown[][] };

const caches = new Map<string, Promise<unknown>>();

function cargar<T>(ruta: string, queEs: string): Promise<T> {
  return cacheado(caches as Map<string, Promise<T>>, ruta, () => traer<T>(`${BASE}/${ruta}`, queEs));
}

export const cargarProvincias = () => cargar<ProvinciasDatos>("provincias.json", "la lista de provincias");
export const cargarBuscar = () => cargar<BuscarDatos>("buscar.json", "el índice de búsqueda");
export const cargarIndice = () => cargar<IndiceDatos>("indice.json", "el índice de recomendación");
export const cargarResumen = <T>(prov: string) => cargar<T>(`resumen/${prov}.json`, `el resumen de ${prov}`);
// La ficha no se cachea: 8.217 posibles y cada una se mira una vez.
export const cargarFicha = (cod: string) => traer<FichaData>(`${BASE}/ficha/${cod}.json`, `la ficha de ${cod}`);

/** Fuera de las provincias con capa de noticias no hay fichero: no hay «cero noticias»,
 *  hay «no consultado» (ADR 0005), y esa respuesta se compone aquí sin pedir nada. */
export function cargarNoticias(cod: string, conNoticias: string[]): Promise<NoticiasData> {
  if (!conNoticias.includes(cod.slice(0, 2))) {
    return Promise.resolve({ consultado: false, ambito: "Navarra", noticias: [] });
  }
  return traer<NoticiasData>(`${BASE}/noticias/${cod}.json`, `las noticias de ${cod}`);
}

export function cargarNarrativa(cod: string, conNoticias: string[]): Promise<NarrativaData> {
  if (!conNoticias.includes(cod.slice(0, 2))) return Promise.resolve({ disponible: false });
  return traer<NarrativaData>(`${BASE}/narrativa/${cod}.json`, `la narrativa de ${cod}`);
}

// ── /buscar ──────────────────────────────────────────────────────────────────────────

/** Lo que `unaccent` translitera y NFD no descompone. Sacado preguntando a la base
 *  (`SELECT f_unaccent(lower(c))`), no de memoria; ver docs/evaluacion/equivalencia-datos.md.
 *  Las comillas tipográficas importan: el teclado del móvil escribe «L’Hospitalet». */
const TRANSLITERA: Record<string, string> = {
  æ: "ae", œ: "oe", ø: "o", ß: "ss", ł: "l", đ: "d", ð: "d", þ: "th", ħ: "h", ı: "i",
  ŀ: "l", ŧ: "t", "’": "'", "‘": "'", "‚": ",", "“": '"', "”": '"', "„": ",,", "–": "-",
  "—": "-", "…": "...", "ﬁ": "fi", "½": "1/2",
};
const RE_TRANSLITERA = new RegExp(`[${Object.keys(TRANSLITERA).join("")}]`, "gu");

/** `f_unaccent(lower(q))` de la base. Solo se aplica a lo que teclea el usuario: los
 *  nombres llegan ya normalizados por la base, que es la referencia.
 *
 *  Se quitan las marcas combinantes (`\p{Mn}`) y no `\p{Diacritic}`: esa propiedad
 *  incluye el punto volado del catalán (`l·l`), que `unaccent` conserva. */
export function normaliza(s: string): string {
  return s
    .toLowerCase()
    .replace(RE_TRANSLITERA, (c) => TRANSLITERA[c])
    .normalize("NFD")
    .replace(/\p{Mn}/gu, "");
}

/** El patrón `LIKE` de Postgres como expresión regular: `%` y `_` son comodines también
 *  cuando los teclea el usuario. Es una rareza del endpoint y se reproduce (ADR 0008,
 *  decisión 6). La barra invertida es el carácter de escape por defecto de `LIKE`. */
function patronLike(q: string): string {
  let out = "";
  for (let i = 0; i < q.length; i++) {
    const c = q[i];
    if (c === "\\" && i + 1 < q.length) out += q[++i].replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    else if (c === "%") out += "[\\s\\S]*";
    else if (c === "_") out += "[\\s\\S]";
    else out += c.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  }
  return out;
}

const largo = (s: string) => [...s].length; // `length()` de Postgres cuenta caracteres

/** `/buscar?q=&limit=`: contiene, primero los que empiezan por el término, luego por
 *  longitud del nombre, luego por el orden de la colación de la base. */
export function buscar(d: BuscarDatos, q: string, limit = 12): Sugerencia[] {
  q = q.trim();
  if (largo(q) < 2) return [];
  limit = Math.max(1, Math.min(limit, 50));
  const pat = patronLike(normaliza(q));
  const contiene = new RegExp(pat, "u");
  const empieza = new RegExp(`^${pat}`, "u");

  const hits: { i: number; prefijo: boolean; n: number }[] = [];
  d.municipios.forEach(([, nombre, , norm], i) => {
    if (contiene.test(norm)) hits.push({ i, prefijo: empieza.test(norm), n: largo(nombre) });
  });
  hits.sort((a, b) => Number(b.prefijo) - Number(a.prefijo) || a.n - b.n || a.i - b.i);
  return hits.slice(0, limit).map(({ i }) => {
    const [cod, nombre, cp] = d.municipios[i];
    return { cod, nombre, provincia: d.provincias[cp] ?? cp, cod_provincia: cp };
  });
}

// ── /recomendar ──────────────────────────────────────────────────────────────────────

/** `round(x, d)` de Python: redondeo correcto sobre el valor binario exacto y, en el
 *  empate exacto, al par. `toFixed` resuelve los empates hacia arriba, y `Math.round`
 *  ni siquiera redondea sobre el valor exacto. A un decimal, el único empate exacto
 *  posible es un múltiplo impar de 0,05 representable: x,25 y x,75. */
export function redondeaPy(x: number, d = 1): number {
  const f = 10 ** d;
  if (d === 1 && Number.isInteger(x * 4) && !Number.isInteger(x * 2)) {
    const n = Math.floor(x * f);
    return (n % 2 === 0 ? n : n + 1) / f;
  }
  return Number(x.toFixed(d));
}

const ETIQUETA_COMP: Record<string, string> = {
  renta: "renta alta",
  paro: "empleo sano",
  alquiler: "alquiler asequible",
  envejecimiento: "población joven",
  servicios: "buenos servicios",
};
const COMPONENTES = ["renta", "paro", "alquiler", "envejecimiento", "servicios"] as const;

export type ParamsRecomendar = {
  pob_min?: number;
  pob_max?: number;
  alquiler_max?: number;
  temp_min?: number;
  temp_max?: number;
  km_salud_max?: number;
  w_renta?: number;
  w_paro?: number;
  w_alquiler?: number;
  w_envejecimiento?: number;
  w_servicios?: number;
  limit?: number;
};

export type Recomendacion = {
  cod: string;
  nombre: string;
  provincia: string;
  score: number;
  razones: string[];
  pob: number | null;
  alquiler: number | null;
  temp: number | null;
  riesgo_pct: number | null;
  cambio_pct: number | null;
};

type Fila = Record<string, number | string | null>;

/** `/recomendar`: filtros duros, media ponderada de los componentes no nulos, top-N.
 *  El desempate por código es nuevo (ADR 0008, decisión 4): la consulta no tenía
 *  `ORDER BY` y el orden de los empates lo decidía el plan de Postgres. */
export function recomendar(d: IndiceDatos, p: ParamsRecomendar = {}): Recomendacion[] {
  const limit = Math.max(1, Math.min(p.limit ?? 20, 100));
  const pesos: Record<string, number> = {
    renta: p.w_renta ?? 0.25,
    paro: p.w_paro ?? 0.2,
    alquiler: p.w_alquiler ?? 0.2,
    envejecimiento: p.w_envejecimiento ?? 0.15,
    servicios: p.w_servicios ?? 0.2,
  };
  const fuera = (v: number | null, min?: number, max?: number) =>
    (min != null && (v == null || v < min)) || (max != null && (v == null || v > max));

  const out: Recomendacion[] = [];
  for (const valores of d.filas) {
    const r: Fila = {};
    d.columnas.forEach((c, i) => (r[c] = valores[i] as Fila[string]));
    const pob = r.pob as number | null;
    const alquiler = r.alquiler as number | null;
    const temp = r.temp as number | null;
    if (fuera(pob, p.pob_min, p.pob_max)) continue;
    // El alquiler es la excepción: un municipio sin dato de alquiler NO se descarta.
    if (p.alquiler_max != null && alquiler != null && alquiler > p.alquiler_max) continue;
    if (fuera(temp, p.temp_min, p.temp_max)) continue;
    if (fuera(r.km_salud as number | null, undefined, p.km_salud_max)) continue;

    let num = 0;
    let den = 0;
    for (const k of COMPONENTES) {
      const v = r[`c_${k}`] as number | null;
      if (v == null) continue;
      num += pesos[k] * v;
      den += pesos[k];
    }
    if (den === 0) continue;
    const razones = COMPONENTES.filter((k) => r[`c_${k}`] != null && pesos[k] > 0)
      .map((k) => ({ k, v: (r[`c_${k}`] as number) * pesos[k] }))
      // `sorted(..., reverse=True)` de Python es estable también al invertir: los empates
      // conservan el orden de los componentes.
      .sort((a, b) => b.v - a.v)
      .slice(0, 2)
      .map(({ k }) => ETIQUETA_COMP[k]);
    const riesgo = r.riesgo_prob as number | null;
    const cp = r.cod_provincia as string;
    out.push({
      cod: r.cod as string,
      nombre: r.nombre as string,
      provincia: d.provincias[cp] ?? cp,
      score: redondeaPy(num / den, 1),
      razones,
      pob,
      alquiler,
      temp,
      riesgo_pct: riesgo != null ? redondeaPy(riesgo * 100, 1) : null,
      cambio_pct: r.cambio_pct as number | null,
    });
  }
  out.sort((a, b) => b.score - a.score || (a.cod < b.cod ? -1 : a.cod > b.cod ? 1 : 0));
  return out.slice(0, limit);
}
