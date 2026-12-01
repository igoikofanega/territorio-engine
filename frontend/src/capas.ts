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
  /** Si el año lo elige el usuario. Tres capas (clima, indice, servicios) tienen UN año
   *  que elegía el servidor: su lista no está vacía, pero nunca hubo desplegable. */
  elige_anio: boolean;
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

export async function traer<T>(url: string, queEs: string): Promise<T> {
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

/** Cachea la promesa, pero la desaloja si acaba rechazada.
 *
 *  Sin el desalojo, un fallo de red transitorio envenena la clave para siempre: volver a
 *  esa capa re-lanza el mismo rechazo sin reintentar, y la única salida es recargar.
 */
export function cacheado<T>(cache: Map<string, Promise<T>>, clave: string, crear: () => Promise<T>) {
  let p = cache.get(clave);
  if (!p) {
    p = crear().catch((e: unknown) => {
      cache.delete(clave);
      throw e;
    });
    cache.set(clave, p);
  }
  return p;
}

export function cargarGeometria(prov: string): Promise<Geometria> {
  return cacheado(geoCache, prov, () =>
    traer<Geometria>(`/capas/geometria/${prov}.json`, `la geometría de ${prov}`),
  );
}

export function cargarValores(prov: string, capa: string): Promise<Valores> {
  return cacheado(valCache, `${prov}/${capa}`, () =>
    traer<Valores>(`/capas/valores/${prov}/${capa}.json`, `la capa ${capa} de ${prov}`),
  );
}

/** Los años que el selector debe ofrecer: ninguno si no los elige el usuario. */
export function aniosParaSelector(v: Valores): number[] {
  return v.elige_anio ? (v.anios ?? []) : [];
}

/** El `FeatureCollection` que el endpoint devolvía. Espejo de `reconstruir` en Python. */
export function reconstruir(
  geom: Geometria,
  v: Valores,
  anio: number | null,
): FeatureCollection & { properties?: Record<string, unknown> } {
  let tabla: Record<string, unknown[]>;
  if (v.anios !== null) {
    const porAnio = v.valores as Record<string, Record<string, unknown[]>>;
    // Sin esto caeríamos a `?? {}` y pintaríamos el mapa entero a null, etiquetado con un
    // año que no existe. Espejo del KeyError de la versión Python.
    if (!(String(anio) in porAnio)) {
      throw new Error(`${v.capa}/${v.prov}: no hay datos del año ${anio}`);
    }
    tabla = porAnio[String(anio)];
  } else {
    tabla = v.valores as Record<string, unknown[]>;
  }

  const fc: FeatureCollection & { properties?: Record<string, unknown> } = {
    type: "FeatureCollection",
    features: geom.municipios.map((m) => {
      const fila = tabla[m.cod];
      // Una fila más corta que `props` es un fichero a medio escribir, no un hueco
      // legítimo. Espejo del ValueError de `zip(..., strict=True)` en Python.
      if (fila !== undefined && fila.length !== v.props.length) {
        throw new Error(
          `${v.capa}/${v.prov}: ${m.cod} tiene ${fila.length} valores y ${v.props.length} props`,
        );
      }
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
