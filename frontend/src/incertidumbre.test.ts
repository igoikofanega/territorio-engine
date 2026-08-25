import { describe, expect, it } from "vitest";

import { color, ESCALAS, indiceDeBucket } from "./escalas";
import { ANCHO_CONFIANZA, anchuraBanda, cuentaSinSigno, sinSigno } from "./incertidumbre";

const props = (inf: number | null, sup: number | null, cambio = 0) => ({
  nombre: "X", cambio_pct: cambio, cambio_inf: inf, cambio_sup: sup,
});

describe("sinSigno", () => {
  // Los 207 de 272 de Navarra: el modelo da un número central pero su banda va de
  // negativo a positivo, así que no sabe ni la dirección.
  it("la banda que cruza el cero no tiene signo", () => {
    expect(sinSigno(props(-3.4, 7.4, 2.2))).toBe(true);
  });

  it("una banda entera a un lado sí tiene signo", () => {
    expect(sinSigno(props(1.2, 9.8, 5))).toBe(false);
    expect(sinSigno(props(-9.8, -1.2, -5))).toBe(false);
  });

  // Tocar el cero por un extremo no es cruzarlo: dentro de esa banda no cabe el caso
  // contrario. Misma condición estricta que `cruzaCero` en veredicto.ts.
  it("tocar el cero por un extremo no cuenta como cruzarlo", () => {
    expect(sinSigno(props(0, 7.4))).toBe(false);
    expect(sinSigno(props(-7.4, 0))).toBe(false);
  });

  it("sin banda no se afirma nada", () => {
    expect(sinSigno(props(null, 7.4))).toBe(false);
    expect(sinSigno(props(-3.4, null))).toBe(false);
    expect(sinSigno(null)).toBe(false);
  });
});

describe("anchuraBanda", () => {
  it("es la distancia entre los dos extremos", () => {
    expect(anchuraBanda(props(-3.4, 7.4))).toBe(10.8);
    expect(anchuraBanda(props(1, 3))).toBe(2);
  });

  it("sin predicción, null — que no es lo mismo que una banda de cero", () => {
    expect(anchuraBanda(props(null, null))).toBeNull();
    expect(anchuraBanda(props(4, 4))).toBe(0);
  });
});

describe("cuentaSinSigno", () => {
  it("cuenta los municipios sin dirección determinada", () => {
    const features = [
      { properties: props(-3, 7) },
      { properties: props(1, 5) },
      { properties: props(-8, 2) },
      { properties: props(null, null) },
    ];
    expect(cuentaSinSigno(features)).toBe(2);
  });
});

describe("la capa «Cuánta duda» corta por donde la ficha", () => {
  // Si el mapa dijera "mucha duda" donde la ficha dice "confianza alta", una de las
  // dos estaría mintiendo. Este test es el que impide que se separen.
  it("los umbrales de la rampa son los de ANCHO_CONFIANZA", () => {
    const umbrales = ESCALAS.incertidumbre.buckets.map(([u]) => u);
    expect(umbrales).toEqual([ANCHO_CONFIANZA.media, ANCHO_CONFIANZA.alta, 0]);
  });

  it("una banda de confianza alta cae en la clase más clara", () => {
    const b = ESCALAS.incertidumbre.buckets;
    expect(indiceDeBucket(b, ANCHO_CONFIANZA.alta - 0.1)).toBe(b.length - 1);
    expect(indiceDeBucket(b, ANCHO_CONFIANZA.media + 0.1)).toBe(0);
  });
});

describe("indiceDeBucket", () => {
  const b: [number, string][] = [[20, "#a"], [5, "#b"], [0, "#c"]];

  it("devuelve la clase que `color` pinta", () => {
    for (const v of [40, 20, 19.9, 5, 0, -3]) {
      expect(b[indiceDeBucket(b, v)!][1]).toBe(color(b, v));
    }
  });

  it("sin dato no hay clase, y por eso no hay rayado que pintar", () => {
    expect(indiceDeBucket(b, null)).toBeNull();
  });
});
