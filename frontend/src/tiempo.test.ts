import type { FeatureCollection } from "geojson";
import { describe, expect, it } from "vitest";

import {
  anioAnterior,
  aniosAscendentes,
  claveCobertura,
  coberturaDe,
  COBERTURA_VACIA,
  municipiosConDato,
  notaTiempo,
  pasosTiempo,
  progresoTiempo,
  registraCobertura,
  siguienteAnio,
} from "./tiempo";

// Los años tal y como los devuelve la API: DESC. Que la línea los pinte al revés es
// justo lo que hay que probar, porque el <select> al que sustituye sí los quería así.
const ANIOS = [2026, 2025, 2024, 2023];
const CLAVE = claveCobertura("poblacion", "31");

/** Cobertura de Navarra tal y como sale de la carga real: padrón hasta 2025, y 2026
 *  presente en la lista de años pero sin una sola fila de padrón. */
const NAVARRA = [
  [2023, 272],
  [2024, 272],
  [2025, 272],
  [2026, 0],
].reduce((c, [anio, n]) => registraCobertura(c, CLAVE, anio, n), COBERTURA_VACIA);

function coleccion(valores: (number | null)[]): FeatureCollection {
  return {
    type: "FeatureCollection",
    features: valores.map((v) => ({
      type: "Feature" as const,
      properties: { poblacion_total: v },
      geometry: { type: "Point" as const, coordinates: [0, 0] },
    })),
  };
}

describe("aniosAscendentes", () => {
  it("da la vuelta a lo que devuelve la API, que viene de más nuevo a más viejo", () => {
    expect(aniosAscendentes(ANIOS)).toEqual([2023, 2024, 2025, 2026]);
  });

  it("no muta la lista de origen", () => {
    const copia = [...ANIOS];
    aniosAscendentes(ANIOS);
    expect(ANIOS).toEqual(copia);
  });
});

describe("cobertura", () => {
  it("acumula años dentro del mismo ámbito", () => {
    expect(coberturaDe(NAVARRA, CLAVE, 2025)).toBe(272);
    expect(coberturaDe(NAVARRA, CLAVE, 2026)).toBe(0);
  });

  // Cambiar de capa o de provincia no invalida el diccionario con un efecto aparte:
  // la clave viaja con los datos, así que lo aprendido en otro ámbito no se lee.
  it("lo aprendido en otro ámbito no se lee como propio", () => {
    expect(coberturaDe(NAVARRA, claveCobertura("alquiler", "31"), 2025)).toBeNull();
    expect(coberturaDe(NAVARRA, claveCobertura("poblacion", "42"), 2025)).toBeNull();
  });

  it("al cambiar de ámbito empieza de cero en vez de mezclar cuentas", () => {
    const otra = claveCobertura("alquiler", "31");
    const c = registraCobertura(NAVARRA, otra, 2025, 81);
    expect(coberturaDe(c, otra, 2025)).toBe(81);
    expect(coberturaDe(c, otra, 2024)).toBeNull();
    expect(coberturaDe(c, CLAVE, 2024)).toBeNull();
  });

  // El año que no se ha visitado y el año sin datos NO son lo mismo, y el tipo lo
  // separa: 0 municipios es un hecho medido, `null` es no saberlo todavía.
  it("un año no visitado es null, no cero", () => {
    expect(coberturaDe(COBERTURA_VACIA, CLAVE, 2024)).toBeNull();
    expect(coberturaDe(registraCobertura(COBERTURA_VACIA, CLAVE, 2024, 0), CLAVE, 2024)).toBe(0);
  });
});

describe("municipiosConDato", () => {
  // El coropleta llega por LEFT JOIN: un año sin publicar no trae cero features, trae
  // los 272 municipios con el campo a null. Contar features sería contar siempre 272.
  it("cuenta los que traen valor, no las features", () => {
    expect(municipiosConDato(coleccion([100, null, 300, null]), "poblacion_total")).toBe(2);
    expect(municipiosConDato(coleccion([null, null]), "poblacion_total")).toBe(0);
  });

  it("cero es un dato: cuenta", () => {
    expect(municipiosConDato(coleccion([0, null]), "poblacion_total")).toBe(1);
  });

  it("sin mapa cargado, cero", () => {
    expect(municipiosConDato(null, "poblacion_total")).toBe(0);
  });
});

describe("pasosTiempo", () => {
  it("marca el año activo y ordena de izquierda a derecha", () => {
    const pasos = pasosTiempo(ANIOS, 2024, NAVARRA, CLAVE, "Población");
    expect(pasos.map((p) => p.anio)).toEqual([2023, 2024, 2025, 2026]);
    expect(pasos.filter((p) => p.activo).map((p) => p.anio)).toEqual([2024]);
  });

  it("2026 sale como año sin datos y lo dice con palabras", () => {
    const p2026 = pasosTiempo(ANIOS, 2025, NAVARRA, CLAVE, "Población").at(-1)!;
    expect(p2026.estado).toBe("sin-datos");
    expect(p2026.titulo).toBe("Población de 2026: sin publicar todavía");
  });

  it("el año visitado dice cuántos municipios tiene", () => {
    const p = pasosTiempo(ANIOS, 2025, NAVARRA, CLAVE, "Población")[0];
    expect(p.estado).toBe("con-datos");
    expect(p.titulo).toBe("272 municipios con dato en 2023");
  });

  it("lo no visitado no se pinta como vacío", () => {
    const pasos = pasosTiempo(ANIOS, 2025, COBERTURA_VACIA, CLAVE, "Población");
    expect(pasos.map((p) => p.estado)).toEqual(Array(4).fill("sin-visitar"));
  });
});

describe("progresoTiempo", () => {
  it("centra la barra bajo el punto del año activo", () => {
    expect(progresoTiempo(ANIOS, 2023)).toBeCloseTo(12.5);
    expect(progresoTiempo(ANIOS, 2026)).toBeCloseTo(87.5);
  });

  it("sin año activo no dibuja progreso", () => {
    expect(progresoTiempo(ANIOS, null)).toBe(0);
    expect(progresoTiempo(ANIOS, 1999)).toBe(0);
  });
});

describe("notaTiempo", () => {
  it("dice la cobertura del año que se está viendo", () => {
    expect(notaTiempo(2025, NAVARRA, CLAVE, 272)).toBe("272 de 272 municipios");
  });

  it("el año sin publicar no se cuenta como '0 de 272'", () => {
    expect(notaTiempo(2026, NAVARRA, CLAVE, 272)).toBe("sin publicar todavía");
  });

  it("mientras no se sabe, no se escribe nada", () => {
    expect(notaTiempo(2024, COBERTURA_VACIA, CLAVE, 272)).toBeNull();
    expect(notaTiempo(2024, NAVARRA, CLAVE, null)).toBeNull();
  });
});

describe("anioAnterior", () => {
  it("retrocede hacia el pasado", () => {
    expect(anioAnterior(ANIOS, 2026)).toBe(2025);
  });

  it("en el año más antiguo no hay nada detrás", () => {
    expect(anioAnterior(ANIOS, 2023)).toBeNull();
    expect(anioAnterior([], 2023)).toBeNull();
  });

  // El retroceso de apertura se apoya en esto para no quedarse en bucle cuando la
  // serie entera está vacía: al llegar al primer año devuelve null y ahí para.
  it("sin año activo no retrocede", () => {
    expect(anioAnterior(ANIOS, null)).toBeNull();
  });
});

describe("siguienteAnio", () => {
  it("avanza hacia el presente", () => {
    expect(siguienteAnio(ANIOS, 2023)).toBe(2024);
  });

  it("en el último año devuelve null, que es lo que para la reproducción", () => {
    expect(siguienteAnio(ANIOS, 2026)).toBeNull();
  });

  it("sin año activo arranca por el más antiguo", () => {
    expect(siguienteAnio(ANIOS, null)).toBe(2023);
  });

  it("sin serie no hay siguiente", () => {
    expect(siguienteAnio([], 2024)).toBeNull();
  });
});
