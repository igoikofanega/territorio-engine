/**
 * Tests de la carga y unión de capas.
 *
 * `reconstruir` es el espejo TypeScript de la función homónima en
 * `territorio_pipelines/capas.py`. Los casos de aquí son deliberadamente los mismos que
 * los de `tests/test_capas.py`: si las dos versiones divergen, el mapa enseñará algo que
 * ningún test vio.
 */
import { beforeEach, describe, expect, it, vi } from "vitest";

import {
  aniosParaSelector,
  cargarGeometria,
  cargarValores,
  limpiarCache,
  reconstruir,
  type Geometria,
} from "./capas";

const GEOM: Geometria = {
  prov: "31",
  municipios: [
    { cod: "31001", nombre: "Abáigar", geometry: { type: "MultiPolygon", coordinates: [] } },
    { cod: "31002", nombre: "Abárzuza", geometry: { type: "MultiPolygon", coordinates: [] } },
  ],
};

describe("reconstruir", () => {
  it("conserva el orden del fichero de geometría", () => {
    // Los valores llegan al revés a propósito: manda la geometría, no el orden del mapa
    // de valores. Es el orden que Leaflet usa para apilar los polígonos.
    const v = {
      capa: "riesgo", prov: "31", props: ["prob", "nivel"], elige_anio: false, anios: null,
      valores: { "31002": [1, "rojo"], "31001": [0, "verde"] },
    };
    const fc = reconstruir(GEOM, v, null);
    expect(fc.features.map((f) => f.properties!.cod_municipio)).toEqual(["31001", "31002"]);
  });

  it("un municipio sin fila sale con las props a null", () => {
    // El endpoint hacía LEFT JOIN desde dim_municipio: si el municipio existe, el feature
    // existe. Y `null`, no `undefined`: JSON.stringify omitiría la clave al exportar.
    const v = {
      capa: "riesgo", prov: "31", props: ["prob", "nivel"], elige_anio: false, anios: null,
      valores: { "31001": [0, "verde"] },
    };
    const fc = reconstruir(GEOM, v, null);
    expect(fc.features[1].properties).toEqual({
      cod_municipio: "31002", nombre: "Abárzuza", prob: null, nivel: null,
    });
  });

  it("no añade properties de primer nivel si la capa no tiene año", () => {
    const v = { capa: "riesgo", prov: "31", props: ["prob"], elige_anio: false, anios: null, valores: {} };
    expect(reconstruir(GEOM, v, null).properties).toBeUndefined();
  });

  it("pone el año en properties cuando la capa lo tiene", () => {
    const v = {
      capa: "renta", prov: "31", props: ["renta"], elige_anio: true, anios: [2023],
      valores: { "2023": { "31001": [9284] } },
    };
    const fc = reconstruir(GEOM, v, 2023);
    expect(fc.properties).toEqual({ anio: 2023 });
    expect(fc.features[0].properties!.renta).toBe(9284);
  });

  it("pone la variable en properties cuando es lisa", () => {
    const v = {
      capa: "lisa-renta", prov: "31", props: ["valor", "categoria", "p"], elige_anio: false, anios: null,
      valores: { "31001": [1.2, "HH", 0.01] },
    };
    expect(reconstruir(GEOM, v, null).properties).toEqual({ variable: "renta" });
  });

  it("conserva los siete campos de una capa multicampo", () => {
    const props = ["temp", "precip", "temp_max_media", "temp_min_media", "temp_min_abs",
                   "dias_despejados", "humedad_media"];
    const v = {
      capa: "clima", prov: "31", props, elige_anio: true, anios: [2022],
      valores: { "2022": { "31001": [12.1, 800, 18, 6, -5, 60, 70] } },
    };
    const fc = reconstruir(GEOM, v, 2022);
    expect(fc.features[0].properties!.humedad_media).toBe(70);
    expect(Object.keys(fc.features[0].properties!)).toHaveLength(props.length + 2);
  });
});

describe("caché", () => {
  beforeEach(() => limpiarCache());

  it("pide la geometría una sola vez por provincia", async () => {
    // Se cachea la PROMESA, no el resultado: dos renders simultáneos con la misma
    // provincia lanzarían dos peticiones si se cachease el valor.
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      headers: { get: () => "application/json" },
      json: async () => ({ prov: "31", municipios: [] }),
    });
    vi.stubGlobal("fetch", fetchMock);
    await Promise.all([cargarGeometria("31"), cargarGeometria("31")]);
    await cargarGeometria("31");
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("un fichero que no existe da un error legible aunque el servidor conteste 200", async () => {
    // El servidor de desarrollo de Vite tiene fallback de SPA: una ruta desconocida
    // devuelve index.html con HTTP 200, no un 404. Comprobar `r.ok` no basta — `r.json()`
    // reventaría con un error de sintaxis que no dice qué fichero falta.
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: true,
        status: 200,
        headers: { get: () => "text/html" },
        json: async () => {
          throw new SyntaxError("Unexpected token '<'");
        },
      }),
    );
    await expect(cargarValores("31", "renta")).rejects.toThrow(/renta.*31/);
  });

  it("una capa sin fichero para esa provincia da un error legible", async () => {
    // Antes el endpoint siempre respondía. Ahora un fichero que falta tiene que
    // distinguirse de "no hay datos", y decir cuál falta.
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({ ok: false, status: 404, headers: { get: () => null } }),
    );
    await expect(cargarValores("54", "fibra")).rejects.toThrow(/fibra.*54/);
  });
});

describe("aniosParaSelector", () => {
  it("no ofrece selector cuando el año lo elegía el servidor", () => {
    // clima/indice/servicios tienen UN año, pero nunca tuvieron desplegable. Decidirlo
    // por `anios.length > 0` pondría cinco controles muertos en la interfaz.
    const clima = {
      capa: "clima", prov: "31", props: ["temp"], elige_anio: false, anios: [2022],
      valores: { "2022": { "31001": [12] } },
    };
    expect(aniosParaSelector(clima)).toEqual([]);
  });

  it("ofrece los años cuando los elige el cliente", () => {
    const renta = {
      capa: "renta", prov: "31", props: ["renta"], elige_anio: true, anios: [2023, 2022],
      valores: { "2023": {}, "2022": {} },
    };
    expect(aniosParaSelector(renta)).toEqual([2023, 2022]);
  });

  it("no ofrece selector en una capa sin año", () => {
    const riesgo = {
      capa: "riesgo", prov: "31", props: ["prob"], elige_anio: false, anios: null,
      valores: {},
    };
    expect(aniosParaSelector(riesgo)).toEqual([]);
  });
});

describe("los dos reconstruir fallan igual", () => {
  // Divergían: Python lanzaba KeyError y este caía a `?? {}`, devolviendo un mapa entero
  // con todo a null y etiquetado con un año que no existe. Un mapa en blanco que parece
  // un dato es peor que un error. Los casos son los mismos que en test_capas.py.
  it("un año que no está en el fichero es un error, no un mapa vacío", () => {
    const v = {
      capa: "renta", prov: "31", props: ["renta"], elige_anio: true, anios: [2023],
      valores: { "2023": { "31001": [9284] } },
    };
    expect(() => reconstruir(GEOM, v, 2019)).toThrow(/2019/);
  });

  it("una fila más corta que props es un error", () => {
    const v = {
      capa: "riesgo", prov: "31", props: ["prob", "nivel"], elige_anio: false, anios: null,
      valores: { "31001": [0] },
    };
    expect(() => reconstruir(GEOM, v, null)).toThrow(/prob|nivel|riesgo/);
  });
});

describe("la caché no guarda fallos", () => {
  beforeEach(() => limpiarCache());

  it("un fallo de red se puede reintentar", () => {
    // Guardar la promesa rechazada envenenaba la clave: volver a esa capa re-lanzaba el
    // mismo error sin reintentar nunca, y la única salida era recargar la página.
    const fetchMock = vi
      .fn()
      .mockRejectedValueOnce(new Error("red caída"))
      .mockResolvedValue({
        ok: true,
        headers: { get: () => "application/json" },
        json: async () => ({ prov: "31", municipios: [] }),
      });
    vi.stubGlobal("fetch", fetchMock);
    return cargarGeometria("31")
      .then(() => expect.fail("el primer intento debía fallar"))
      .catch(() => cargarGeometria("31"))
      .then((g) => {
        expect(g.prov).toBe("31");
        expect(fetchMock).toHaveBeenCalledTimes(2);
      });
  });
});
