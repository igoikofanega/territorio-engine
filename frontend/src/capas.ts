/**
 * Carga de las capas del mapa desde ficheros estáticos. ADR 0007.
 *
 * Hasta el ADR 0007 cada capa venía de su endpoint, y con ella la geometría de la
 * provincia entera: el 93 % del peso, reenviado en las 22 capas y en cada año. Ahora la
 * geometría se descarga una vez por provincia y se cachea, y cambiar de capa trae unos
 * pocos KB de valores. Cambiar de año no trae nada: los años vienen en el mismo fichero.
 *
 * `reconstruir` es el espejo de la función homónima en `territorio_pipelines/capas.py`.
 * **Si las dos versiones divergen, el mapa enseñará algo que ningún test vio**, así que
 * `capas.test.ts` repite deliberadamente los casos de `tests/test_capas.py`.
 */
import type { FeatureCollection, Geometry } from "geojson";

export type Municipio = { cod: string; nombre: string; geometry: Geometry };
export type Geometria = { prov: string; municipios: Municipio[] };

/** Con año: `valores[anio][cod]`. Sin año (`anios: null`): `valores[cod]`. */
export type Valores = {
  capa: string;
  prov: string;
  props: string[];
  anios: number[] | null;
  valores: Record<string, unknown>;
};

// Se cachea la PROMESA y no el resultado: dos renders simultáneos con la misma provincia
// lanzarían dos peticiones si se guardase el valor ya resuelto.
const geoCache = new Map<string, Promise<Geometria>>();
const valCache = new Map<string, Promise<Valores>>();

/** Solo para los tests: vacía las dos cachés. */
export function limpiarCache(): void {
  geoCache.clear();
  valCache.clear();
}

async function traer<T>(url: string, queEs: string): Promise<T> {
  const r = await fetch(url);
  if (!r.ok) throw new Error(`No se pudo cargar ${queEs} (HTTP ${r.status})`);
  // Comprobar `r.ok` no basta: el servidor de desarrollo de Vite tiene fallback de SPA y
  // devuelve index.html con HTTP 200 para una ruta que no existe. Sin esto, `r.json()`
  // reventaría con "Unexpected token '<'", que no dice qué fichero falta.
  const tipo = r.headers?.get?.("content-type") ?? "";
  if (!tipo.includes("json")) {
    throw new Error(`No se pudo cargar ${queEs}: el servidor devolvió ${tipo || "algo que no es JSON"}`);
  }
  return (await r.json()) as T;
}

export function cargarGeometria(prov: string): Promise<Geometria> {
  let p = geoCache.get(prov);
  if (!p) {
    p = traer<Geometria>(`/capas/geometria/${prov}.json`, `la geometría de ${prov}`);
    geoCache.set(prov, p);
  }
  return p;
}

export function cargarValores(prov: string, capa: string): Promise<Valores> {
  const clave = `${prov}/${capa}`;
  let p = valCache.get(clave);
  if (!p) {
    p = traer<Valores>(`/capas/valores/${prov}/${capa}.json`, `la capa ${capa} de ${prov}`);
    valCache.set(clave, p);
  }
  return p;
}

/** El `FeatureCollection` que el endpoint devolvía. Espejo de `reconstruir` en Python. */
export function reconstruir(
  geom: Geometria,
  v: Valores,
  anio: number | null,
): FeatureCollection & { properties?: Record<string, unknown> } {
  const tabla = (
    v.anios !== null
      ? ((v.valores as Record<string, Record<string, unknown[]>>)[String(anio)] ?? {})
      : (v.valores as Record<string, unknown[]>)
  ) as Record<string, unknown[]>;

  const fc: FeatureCollection & { properties?: Record<string, unknown> } = {
    type: "FeatureCollection",
    features: geom.municipios.map((m) => {
      const fila = tabla[m.cod];
      const properties: Record<string, unknown> = { cod_municipio: m.cod, nombre: m.nombre };
      // `?? null` y no `fila[i]` a secas: `undefined` haría que JSON.stringify OMITIESE la
      // clave al exportar, y el endpoint la emitía como null.
      v.props.forEach((k, i) => {
        properties[k] = fila?.[i] ?? null;
      });
      return { type: "Feature" as const, properties, geometry: m.geometry };
    }),
  };
  if (v.anios !== null) fc.properties = { anio };
  else if (v.capa.startsWith("lisa-")) fc.properties = { variable: v.capa.slice("lisa-".length) };
  return fc;
}

/** La capa base: solo geometría y nombre, sin fichero de valores. */
export function reconstruirMunicipios(geom: Geometria): FeatureCollection {
  return {
    type: "FeatureCollection",
    features: geom.municipios.map((m) => ({
      type: "Feature" as const,
      properties: { cod_municipio: m.cod, nombre: m.nombre },
      geometry: m.geometry,
    })),
  };
}
