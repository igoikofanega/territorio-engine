// @vitest-environment node
/**
 * Equivalencia exhaustiva de los ficheros contra la API en vivo. ADR 0008, decisión 5.
 *
 * Solo corre con `EQUIVALENCIA_API` (la URL de la API) y `public/datos` generado:
 *
 *     make equivalencia-datos
 *
 * Usa las funciones reales de `datos.ts`, no un espejo: `fetch` sirve `/datos/*` desde el
 * disco y todo lo demás va a la API. Se borra con el corte, junto con la API.
 */
// Sin @types/node en el proyecto, y no merece la dependencia para un test que se borra con
// el corte: vitest corre en Node, así que esto existe en tiempo de ejecución.
// @ts-expect-error — módulo de Node sin tipos
import { readFileSync } from "node:fs";

declare const process: { env: Record<string, string | undefined> };

import { describe, expect, it } from "vitest";

import {
  buscar,
  type BuscarDatos,
  cargarBuscar,
  cargarFicha,
  cargarIndice,
  cargarNarrativa,
  cargarNoticias,
  cargarProvincias,
  cargarResumen,
  type IndiceDatos,
  type ParamsRecomendar,
  recomendar,
} from "./datos";

const API = process.env.EQUIVALENCIA_API;
const fetchReal = globalThis.fetch;

if (API) {
  globalThis.fetch = (async (url: string | URL | Request, init?: RequestInit) => {
    const u = String(url);
    if (!u.startsWith("/datos/")) return fetchReal(url, init);
    try {
      const cuerpo = readFileSync(`public${u}`, "utf-8");
      return new Response(cuerpo, { status: 200, headers: { "content-type": "application/json" } });
    } catch {
      return new Response("no existe", { status: 404, headers: { "content-type": "text/plain" } });
    }
  }) as typeof fetch;
}

const api = async (ruta: string) => {
  const r = await fetchReal(`${API}${ruta}`);
  if (!r.ok) throw new Error(`${ruta}: HTTP ${r.status}`);
  return r.json();
};
// El cliente y la API se comparan tras un viaje por JSON: 12.0 y 12 son el mismo número.
const json = (x: unknown) => JSON.parse(JSON.stringify(x));

/** Recorre `items` con `n` peticiones en vuelo; devuelve las diferencias. */
async function comparar<T>(items: T[], n: number, f: (x: T) => Promise<string | null>) {
  const difs: string[] = [];
  let i = 0;
  await Promise.all(
    Array.from({ length: n }, async () => {
      while (i < items.length) {
        const d = await f(items[i++]);
        if (d) difs.push(d);
      }
    }),
  );
  return difs;
}

const igual = (a: unknown, b: unknown) => JSON.stringify(json(a)) === JSON.stringify(json(b));
const informe: Record<string, { combinaciones: number; diferencias: number; ejemplos: string[] }> = {};
const anota = (que: string, n: number, difs: string[]) => {
  informe[que] = { combinaciones: n, diferencias: difs.length, ejemplos: difs.slice(0, 5) };
  console.log(`[equivalencia] ${que}: ${n} combinaciones, ${difs.length} diferencias`, difs.slice(0, 5));
};

// Igualdad que no depende del orden de las claves: la API y el fichero pueden emitirlas
// distinto (jsonb las reordena) sin que eso sea una diferencia.
const canon = (x: unknown): unknown =>
  Array.isArray(x)
    ? x.map(canon)
    : x && typeof x === "object"
      ? Object.fromEntries(Object.keys(x).sort().map((k) => [k, canon((x as Record<string, unknown>)[k])]))
      : x;
const mismo = (a: unknown, b: unknown) => igual(canon(json(a)), canon(json(b)));

describe.runIf(API)("equivalencia ficheros ↔ API (ADR 0008)", { timeout: 1_800_000 }, () => {
  it("todo el espacio enumerable", async () => {
    const prov = await cargarProvincias();
    const b: BuscarDatos = await cargarBuscar();
    const idx: IndiceDatos = await cargarIndice();
    const cods = b.municipios.map(([c]) => c);

    anota("/provincias", 1, mismo(prov.provincias, await api("/provincias")) ? [] : ["difiere"]);
    anota("/municipios/count", 1, mismo({ total: prov.total }, await api("/municipios/count")) ? [] : ["difiere"]);

    anota("/municipio/{cod}", cods.length, await comparar(cods, 24, async (c) =>
      mismo(await cargarFicha(c), await api(`/municipio/${c}`)) ? null : c));

    const provs = prov.provincias.map((p) => p.cod);
    anota("/resumen?prov=", provs.length, await comparar(provs, 8, async (p) =>
      mismo(await cargarResumen(p), await api(`/resumen?prov=${p}`)) ? null : p));

    anota("/municipio/{cod}/noticias", cods.length, await comparar(cods, 24, async (c) =>
      mismo(await cargarNoticias(c, prov.noticias), await api(`/municipio/${c}/noticias`)) ? null : c));
    anota("/municipio/{cod}/narrativa", cods.length, await comparar(cods, 24, async (c) =>
      mismo(await cargarNarrativa(c, prov.noticias), await api(`/municipio/${c}/narrativa`)) ? null : c));

    // /buscar: nombres completos, prefijos de 2 a 4 letras y términos con trampa.
    const terminos = new Set<string>();
    for (const [, nombre] of b.municipios) {
      terminos.add(nombre);
      for (const k of [2, 3, 4]) if ([...nombre].length >= k) terminos.add([...nombre].slice(0, k).join(""));
    }
    for (const t of ["ÁVILA", "avila", "Ávila", "peñ", "PEÑA", "pena", "Ñ", "ñu", "l·l", "L'Hospitalet",
      "  san  ", "SaN JuAn", "çà", "ü", "àr", "Ç", "o'", "-de-", "%", "a%b", "_a", "fac", "facería", "53", "ç", "L’Hospitalet", "l’h", "æ", "ß",
      "ss", "Col·legats", "…", "ł", "œ"]) {
      terminos.add(t);
    }
    const lista = [...terminos];
    // Contrafactual de la predicción del ADR: ¿cuántas listas cambiarían si el tercer
    // criterio de orden fuese el del navegador y no el exportado de la base?
    const alternativas = {
      "<": { ...b, municipios: [...b.municipios].sort((x, y) => (x[1] < y[1] ? -1 : x[1] > y[1] ? 1 : 0)) },
      "localeCompare(es)": { ...b, municipios: [...b.municipios].sort((x, y) => x[1].localeCompare(y[1], "es")) },
    };
    const alt: Record<string, number> = { "<": 0, "localeCompare(es)": 0 };
    anota("/buscar?q=", lista.length, await comparar(lista, 24, async (q) => {
      const r = await api(`/buscar?q=${encodeURIComponent(q)}`);
      for (const [k, d2] of Object.entries(alternativas)) if (!mismo(buscar(d2, q), r)) alt[k]++;
      const nuestro = buscar(b, q);
      return mismo(nuestro, r) ? null : `${q} → ${JSON.stringify(r.map((x: { cod: string }) => x.cod))} vs ${JSON.stringify(nuestro.map((x) => x.cod))}`;
    }));
    console.log("[equivalencia] contrafactual /buscar (listas que diferirían):", alt);

    // /recomendar: pesos por defecto, las 32 combinaciones 0/1 y cinco repartos con semilla,
    // cada uno sin filtros y con cada filtro duro por separado. Los 20 primeros.
    let s = 20261130;
    const azar = () => ((s = (s * 1103515245 + 12345) % 2 ** 31) / 2 ** 31);
    const claves = ["w_renta", "w_paro", "w_alquiler", "w_envejecimiento", "w_servicios"] as const;
    const repartos: ParamsRecomendar[] = [{}];
    for (let m = 0; m < 32; m++) repartos.push(Object.fromEntries(claves.map((k, j) => [k, (m >> j) & 1])));
    for (let m = 0; m < 5; m++) repartos.push(Object.fromEntries(claves.map((k) => [k, Number(azar().toFixed(2))])));
    const filtros: ParamsRecomendar[] = [{}, { pob_min: 5000 }, { pob_max: 5000 }, { alquiler_max: 8 },
      { temp_min: 12 }, { temp_max: 17 }, { km_salud_max: 5 }];
    const casos = repartos.flatMap((w) => filtros.map((f) => ({ ...w, ...f })));
    anota("/recomendar", casos.length, await comparar(casos, 4, async (p) => {
      const q = new URLSearchParams(Object.entries(p).map(([k, v]) => [k, String(v)]));
      const r = await api(`/recomendar?${q}`);
      return mismo(recomendar(idx, p), r) ? null : `${q}`;
    }));

    console.log("[equivalencia] INFORME", JSON.stringify(informe));
    expect(Object.values(informe).every((x) => x.diferencias === 0)).toBe(true);
  });
});
