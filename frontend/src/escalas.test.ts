import { describe, expect, it } from "vitest";

import { COLOR_CRECE, COLOR_DECAE, ESCALAS, GRUPOS_MODOS, PESOS_DEFECTO, SIN_DATO, color, combinaCustom } from "./escalas";
import { CLAVES_INDICE, type Modo } from "./types";

// `modos` (siempre visibles) + `secundarios` (plegados, ver Sidebar.tsx): las dos
// cuentan como "alcanzable desde el menú", solo que una está a un clic más.
const modosDeGrupo = (g: (typeof GRUPOS_MODOS)[number]) => [...g.modos, ...(g.secundarios ?? [])];

describe("catálogo de modos", () => {
  // ESCALAS y GRUPOS_MODOS se editan por separado: es fácil añadir un modo a uno
  // y olvidarlo en el otro. El síntoma sería una entrada de menú que no pinta nada,
  // o una capa inalcanzable desde la interfaz.
  it("todo modo del menú (visible o plegado) existe en ESCALAS", () => {
    for (const grupo of GRUPOS_MODOS) {
      for (const modo of modosDeGrupo(grupo)) {
        expect(ESCALAS[modo], `modo "${modo}" del grupo "${grupo.titulo}"`).toBeDefined();
      }
    }
  });

  it("no hay modos duplicados entre grupos", () => {
    const todos = GRUPOS_MODOS.flatMap(modosDeGrupo);
    expect(todos).toHaveLength(new Set(todos).size);
  });

  it("un modo no está a la vez visible y plegado dentro del mismo grupo", () => {
    for (const grupo of GRUPOS_MODOS) {
      const solapan = grupo.modos.filter((m) => grupo.secundarios?.includes(m));
      expect(solapan, grupo.titulo).toEqual([]);
    }
  });

  it("toda capa definida es alcanzable desde el menú", () => {
    // El sentido contrario del test anterior: una capa en ESCALAS que no está en
    // ningún grupo existe en el código y se sirve por API, pero ningún usuario puede
    // llegar a ella. Se queda muerta sin que nada falle.
    const enMenu = new Set(GRUPOS_MODOS.flatMap(modosDeGrupo));
    const huerfanas = Object.keys(ESCALAS).filter((m) => !enMenu.has(m as Modo));
    expect(huerfanas).toEqual([]);
  });

  it("cada modo declara capa, campo y etiqueta", () => {
    for (const [modo, esc] of Object.entries(ESCALAS)) {
      expect(esc.capa, modo).toBeTruthy();
      expect(esc.campo, modo).toBeTruthy();
      expect(esc.etiqueta, modo).toBeTruthy();
    }
  });

  it("todo modo no categórico tiene buckets ordenados de mayor a menor", () => {
    for (const [modo, esc] of Object.entries(ESCALAS)) {
      if (esc.categorico) continue;
      expect(esc.buckets.length, modo).toBeGreaterThan(0);
      const umbrales = esc.buckets.map(([u]) => u);
      // `color` recorre los buckets en orden y devuelve el primero con v >= umbral.
      // Si no están ordenados descendentemente, devuelve el color equivocado.
      expect(umbrales, modo).toEqual([...umbrales].sort((a, b) => b - a));
    }
  });
});

describe("color", () => {
  const buckets: [number, string][] = [
    [70, "#alto"],
    [30, "#medio"],
    [0, "#bajo"],
  ];

  it("sin dato devuelve el beige de 'sin dato', no un gris frío", () => {
    // Tiene que salir de la gama del papel: un slate azulado sobre #F5F1EA se lee
    // como una clase más de una rampa fría, no como un hueco.
    expect(color(buckets, null)).toBe(SIN_DATO);
  });

  it("elige el primer bucket cuyo umbral alcanza el valor", () => {
    expect(color(buckets, 100)).toBe("#alto");
    expect(color(buckets, 70)).toBe("#alto");
    expect(color(buckets, 69.9)).toBe("#medio");
    expect(color(buckets, 0)).toBe("#bajo");
  });

  it("por debajo del último umbral cae al color más bajo", () => {
    expect(color(buckets, -5)).toBe("#bajo");
  });
});

describe("combinaCustom", () => {
  // Espejo en cliente de indice.combina() del backend
  // (services/orchestrator/src/territorio_pipelines/indice.py). La duplicación es
  // consciente —permite mover los pesos sin ir al servidor— pero las dos
  // implementaciones deben coincidir, así que aquí se fija el contrato.
  const todos = {
    c_renta: 80,
    c_paro: 60,
    c_alquiler: 40,
    c_envejecimiento: 20,
    c_servicios: 100,
  };

  it("hace la media ponderada con los pesos por defecto", () => {
    // 0.25*80 + 0.20*60 + 0.20*40 + 0.15*20 + 0.20*100 = 20+12+8+3+20 = 63
    expect(combinaCustom(todos, PESOS_DEFECTO)).toBe(63);
  });

  it("renormaliza sobre los componentes presentes", () => {
    // Solo renta (0.25) y paro (0.20): (0.25*80 + 0.20*60) / 0.45 = 32/0.45 = 71.1
    expect(combinaCustom({ c_renta: 80, c_paro: 60 }, PESOS_DEFECTO)).toBe(71.1);
  });

  it("ignora null y undefined en vez de contarlos como cero", () => {
    const conHuecos = { c_renta: 80, c_paro: null, c_alquiler: undefined };
    // Contar el hueco como 0 daría un valor mucho menor; debe devolver solo renta.
    expect(combinaCustom(conHuecos, PESOS_DEFECTO)).toBe(80);
  });

  it("devuelve null si no hay ningún componente", () => {
    expect(combinaCustom({}, PESOS_DEFECTO)).toBeNull();
    expect(combinaCustom(null, PESOS_DEFECTO)).toBeNull();
  });

  it("con pesos a cero devuelve null en lugar de dividir por cero", () => {
    const ceros = Object.fromEntries(CLAVES_INDICE.map((k) => [k, 0]));
    expect(combinaCustom(todos, ceros as typeof PESOS_DEFECTO)).toBeNull();
  });
});

describe("PESOS_DEFECTO", () => {
  it("suma 1 y cubre todas las claves del índice", () => {
    const suma = CLAVES_INDICE.reduce((acc, k) => acc + PESOS_DEFECTO[k], 0);
    expect(suma).toBeCloseTo(1, 10);
    expect(Object.keys(PESOS_DEFECTO).sort()).toEqual([...CLAVES_INDICE].sort());
  });

  it("coincide con los PESOS del backend (indice.py)", () => {
    // Si cambias uno, cambia el otro: el mapa y el ranking usarían escalas distintas.
    expect(PESOS_DEFECTO).toEqual({
      renta: 0.25,
      paro: 0.2,
      alquiler: 0.2,
      envejecimiento: 0.15,
      servicios: 0.2,
    });
  });
});

describe("cobertura del catálogo", () => {
  it("los modos con serie temporal apuntan a su capa", () => {
    // Desde el ADR 0007 la lista de años viene DENTRO del fichero de valores, no de un
    // endpoint `/xxx/anios`, así que aquí ya no hay nada que declarar. Lo que sigue
    // mereciendo protección es que estos modos existan y apunten a la capa correcta:
    // un renombrado silencioso dejaría el mapa pidiendo un fichero que nadie genera.
    const conAnios: Record<string, string> = {
      poblacion: "coropleta", renta: "renta", alquiler: "alquiler",
      paro: "paro", extranjeros: "extranjeros", envejecimiento: "envejecimiento",
    };
    for (const [modo, capa] of Object.entries(conAnios)) {
      expect(ESCALAS[modo as Modo].capa, modo).toBe(capa);
    }
  });
});

describe("accesibilidad de las paletas divergentes", () => {
  /* Antes esto era una lista blanca de prefijos hexadecimales, que sólo sabía
     reconocer los colores concretos de aquel día. Ahora que las rampas se generan
     y se miden, el test comprueba la PROPIEDAD que importa y no los literales:
     que ningún extremo divergente caiga en el verde.

     El motivo sigue siendo el mismo. Verde y rojo son los dos extremos del eje de
     confusión de la deuteranopia y la protanopia, y en estas capas es justo lo que
     hay que distinguir ("crece" frente a "se vacía"). El rediseño foral proponía
     esmeralda ↔ carmín por la bandera; medido, ese par cae a ΔE 4,7 en
     deuteranopia. De ahí que el polo positivo siga siendo azul. */

  /** Tono en grados OKLCH (0 = rojo, ~145 = verde, ~250 = azul). */
  function tono(hex: string): number {
    const n = parseInt(hex.slice(1), 16);
    const lineal = (c: number) => {
      const x = c / 255;
      return x <= 0.04045 ? x / 12.92 : ((x + 0.055) / 1.055) ** 2.4;
    };
    const r = lineal((n >> 16) & 255), g = lineal((n >> 8) & 255), b = lineal(n & 255);
    const l = Math.cbrt(0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b);
    const m = Math.cbrt(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b);
    const s = Math.cbrt(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b);
    const A = 1.9779984951 * l - 2.428592205 * m + 0.4505937099 * s;
    const B = 0.0259040371 * l + 0.7827717662 * m - 0.808675766 * s;
    return ((Math.atan2(B, A) * 180) / Math.PI + 360) % 360;
  }

  const DIVERGENTES = ["prediccion", "futuro", "futuro_cohorte", "rendimiento"] as const;

  it("ningún extremo divergente cae en el verde", () => {
    // franja verde de OKLCH, con margen a ambos lados
    const esVerde = (h: number) => h > 120 && h < 190;
    for (const modo of DIVERGENTES) {
      for (const [, hex] of ESCALAS[modo].buckets) {
        expect(esVerde(tono(hex)), `${modo} ${hex} (tono ${tono(hex).toFixed(0)}°)`).toBe(false);
      }
    }
  });

  it("los dos polos son azul y rojo, y están a más de 90° uno del otro", () => {
    const crece = tono(COLOR_CRECE), decae = tono(COLOR_DECAE);
    expect(crece, `crece ${COLOR_CRECE}`).toBeGreaterThan(220); // azul
    expect(crece).toBeLessThan(290);
    expect(decae, `decae ${COLOR_DECAE}`).toBeLessThan(60); // rojo
    const separacion = Math.min(Math.abs(crece - decae), 360 - Math.abs(crece - decae));
    expect(separacion).toBeGreaterThan(90);
  });

  it("las capas divergentes usan la rampa del sistema, no hexadecimales sueltos", () => {
    for (const modo of DIVERGENTES) {
      const hexes = ESCALAS[modo].buckets.map(([, h]) => h);
      expect(hexes, modo).toContain(COLOR_CRECE);
      expect(hexes, modo).toContain(COLOR_DECAE);
    }
  });
});
