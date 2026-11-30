import { describe, expect, it } from "vitest";

import { buscar, type BuscarDatos, type IndiceDatos, normaliza, recomendar, redondeaPy } from "./datos";

const B: BuscarDatos = {
  provincias: { "05": "Ávila", "33": "Asturias", "31": "Navarra" },
  // Ya en el orden de la colación de la base, que es lo que fija el tercer criterio.
  municipios: [
    ["05019", "Ávila", "05", "avila"],
    ["33004", "Avilés", "33", "aviles"],
    ["31001", "Abáigar", "31", "abaigar"],
    ["31002", "Navila", "31", "navila"],
    ["31003", "Ola_vide", "31", "ola_vide"],
  ],
};

describe("buscar", () => {
  it("prefijo primero, luego longitud, luego el orden de la base", () => {
    expect(buscar(B, "avil").map((s) => s.nombre)).toEqual(["Ávila", "Avilés", "Navila"]);
  });

  it("no distingue acentos ni mayúsculas en lo que se teclea", () => {
    expect(buscar(B, "ÁBAI").map((s) => s.cod)).toEqual(["31001"]);
  });

  it("menos de dos caracteres no busca", () => {
    expect(buscar(B, " a ")).toEqual([]);
  });

  it("reproduce los comodines de LIKE: _ es un carácter cualquiera", () => {
    expect(buscar(B, "av_l").map((s) => s.cod)).toEqual(["05019", "33004", "31002"]);
    expect(buscar(B, "a\\_v").map((s) => s.cod)).toEqual(["31003"]);
  });

  it("devuelve la forma del endpoint", () => {
    expect(buscar(B, "aviles")[0]).toEqual({ cod: "33004", nombre: "Avilés", provincia: "Asturias", cod_provincia: "33" });
  });

  it("normaliza como f_unaccent(lower())", () => {
    expect(normaliza("Peñíscola")).toBe("peniscola");
    expect(normaliza("Çàü")).toBe("cau");
  });

  it("conserva el punto volado, como unaccent: «l·l» no es «ll»", () => {
    expect(normaliza("Col·legats")).toBe("col·legats");
  });

  it("translitera lo que NFD no descompone, igual que la base", () => {
    expect(normaliza("L’Hospitalet")).toBe("l'hospitalet");
    expect(normaliza("Æß")).toBe("aess");
  });
});

describe("redondeaPy", () => {
  it("empata al par como round() de Python", () => {
    expect(redondeaPy(98.25)).toBe(98.2);
    expect(redondeaPy(98.75)).toBe(98.8);
    expect(redondeaPy(-0.25)).toBe(-0.2);
  });

  it("sin empate exacto redondea al más cercano", () => {
    expect(redondeaPy(2.675)).toBe(2.7); // 2.67499999… en binario: a un decimal, 2.7
    expect(redondeaPy(0.15)).toBe(0.1); // 0.1499999… en binario
    expect(redondeaPy(12.34)).toBe(12.3);
  });
});

const columnas = [
  "cod", "nombre", "cod_provincia", "c_renta", "c_paro", "c_alquiler", "c_envejecimiento",
  "c_servicios", "pob", "alquiler", "temp", "km_salud", "riesgo_prob", "cambio_pct",
];
const fila = (cod: string, c: (number | null)[], extra: Partial<Record<string, number | null>> = {}) => {
  const base: Record<string, unknown> = {
    cod, nombre: cod, cod_provincia: "31",
    c_renta: c[0], c_paro: c[1], c_alquiler: c[2], c_envejecimiento: c[3], c_servicios: c[4],
    pob: 1000, alquiler: 6, temp: 13, km_salud: 3, riesgo_prob: 0.1234, cambio_pct: -1.5, ...extra,
  };
  return columnas.map((k) => base[k]);
};

describe("recomendar", () => {
  const I: IndiceDatos = {
    provincias: { "31": "Navarra" },
    columnas,
    filas: [
      fila("31002", [80, 80, 80, 80, 80]),
      fila("31001", [80, 80, 80, 80, 80]),
      fila("31003", [100, null, null, null, null], { alquiler: null }),
      fila("31004", [null, null, null, null, null]),
    ],
  };

  it("media ponderada de los no nulos; sin componentes, fuera", () => {
    const r = recomendar(I);
    expect(r.map((x) => [x.cod, x.score])).toEqual([["31003", 100], ["31001", 80], ["31002", 80]]);
  });

  it("los empates se rompen por código (ADR 0008, decisión 4)", () => {
    expect(recomendar(I).slice(1).map((x) => x.cod)).toEqual(["31001", "31002"]);
  });

  it("sin dato de alquiler no se descarta por el tope de alquiler", () => {
    expect(recomendar(I, { alquiler_max: 5 }).map((x) => x.cod)).toEqual(["31003"]);
  });

  it("sin dato de población sí se descarta si hay filtro de población", () => {
    const J = { ...I, filas: [fila("31005", [50, 50, 50, 50, 50], { pob: null })] };
    expect(recomendar(J, { pob_min: 1 })).toEqual([]);
  });

  it("razones: los dos de mayor valor × peso, entre los de peso positivo", () => {
    const J = { ...I, filas: [fila("31006", [10, 90, 50, 90, 20])] };
    expect(recomendar(J, { w_paro: 0 })[0].razones).toEqual(["población joven", "alquiler asequible"]);
    expect(recomendar(J)[0].riesgo_pct).toBe(12.3);
  });
});
