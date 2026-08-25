import type { FeatureCollection } from "geojson";

/* ══════════════════════════════════════════════════════════════════════════
   EL AÑO SALE DEL CAJÓN

   El tiempo es el segundo eje del producto y vivía en un <select> de 92 px
   metido en la cabecera de la sidebar, lejos del mapa que gobierna. Aquí está
   la lógica de la línea de tiempo que lo sustituye; el dibujo, en
   `components/LineaTiempo.tsx`.

   Lo único que sabe la API es QUÉ AÑOS EXISTEN para una capa (`/{capa}/anios`),
   no cuántos municipios tiene cada uno. Y esa diferencia importa: 2026 aparece
   en `/poblacion/anios` porque `fact_municipio_anual` ya tiene sus 7.030 filas
   de paro, pero cero de padrón (ver `calendario.py` y el README). Con el
   <select> eso significaba elegir 2026 y quedarse mirando un mapa entero en
   beige «sin dato», sin que nada dijera por qué.

   Como no hay endpoint de cobertura por año, la cobertura se APRENDE: cada vez
   que el mapa carga un año, se cuenta cuántos municipios traen dato y se
   recuerda. El año seleccionado siempre tiene cuenta (acaba de cargarse), así
   que la lectura de la derecha nunca miente; los años aún no visitados se
   dibujan neutros en vez de fingir un estado que no se conoce. Y al reproducir
   la serie se recorren todos, con lo que la línea acaba completa.
   ══════════════════════════════════════════════════════════════════════════ */

/** Lo que se sabe de un año en la línea. `sin-visitar` no es «no hay datos»:
 *  es «todavía no se ha cargado ese año», y se dibuja distinto a propósito. */
export type EstadoAnio = "con-datos" | "sin-datos" | "sin-visitar";

export type PasoTiempo = {
  anio: number;
  activo: boolean;
  estado: EstadoAnio;
  /** Texto del `title`: dice el número real cuando se conoce. */
  titulo: string;
};

/** Cobertura aprendida, con la clave del ámbito al que pertenece.
 *
 *  La clave es `capa|provincia`: la cobertura de «alquiler en Navarra» no dice
 *  nada de «alquiler en Soria» ni de «paro en Navarra». Guardarla junto a los
 *  datos —en vez de vaciar el diccionario en un efecto aparte— hace que una
 *  respuesta que llega tarde, cuando el usuario ya cambió de capa, se ignore
 *  sola: viene con la clave vieja y `coberturaDe` no la encuentra. */
export type Cobertura = { clave: string; porAnio: Record<number, number> };

export const COBERTURA_VACIA: Cobertura = { clave: "", porAnio: {} };

export function claveCobertura(modo: string, prov: string): string {
  return `${modo}|${prov}`;
}

export function registraCobertura(
  actual: Cobertura,
  clave: string,
  anio: number,
  municipios: number,
): Cobertura {
  const porAnio = actual.clave === clave ? { ...actual.porAnio, [anio]: municipios } : { [anio]: municipios };
  return { clave, porAnio };
}

export function coberturaDe(cobertura: Cobertura, clave: string, anio: number | null): number | null {
  if (anio == null || cobertura.clave !== clave) return null;
  return cobertura.porAnio[anio] ?? null;
}

/** Municipios con dato en la capa activa. El coropleta llega con LEFT JOIN, así
 *  que el año sin publicar no viene vacío: viene entero y con el campo a null. */
export function municipiosConDato(geo: FeatureCollection | null, campo: string): number {
  if (!geo) return 0;
  return geo.features.filter((f) => f.properties?.[campo] != null).length;
}

/** La API devuelve los años de más reciente a más antiguo (bien para un
 *  desplegable, al revés para una línea que se lee de izquierda a derecha). */
export function aniosAscendentes(anios: number[]): number[] {
  return [...anios].sort((a, b) => a - b);
}

const fmt = (n: number) => n.toLocaleString("es");

export function pasosTiempo(
  anios: number[],
  anioSel: number | null,
  cobertura: Cobertura,
  clave: string,
  etiqueta: string,
): PasoTiempo[] {
  return aniosAscendentes(anios).map((anio) => {
    const n = coberturaDe(cobertura, clave, anio);
    const estado: EstadoAnio = n == null ? "sin-visitar" : n > 0 ? "con-datos" : "sin-datos";
    return {
      anio,
      activo: anio === anioSel,
      estado,
      titulo:
        estado === "con-datos"
          ? `${fmt(n as number)} municipios con dato en ${anio}`
          : estado === "sin-datos"
            ? `${etiqueta} de ${anio}: sin publicar todavía`
            : `Ver ${etiqueta.toLowerCase()} en ${anio}`,
    };
  });
}

/** Posición del año activo en la barra, en %. El +0,5 la centra bajo su punto:
 *  cada año ocupa una franja de la línea, no un borde. */
export function progresoTiempo(anios: number[], anioSel: number | null): number {
  const asc = aniosAscendentes(anios);
  const i = anioSel == null ? -1 : asc.indexOf(anioSel);
  if (i < 0) return 0;
  return ((i + 0.5) / asc.length) * 100;
}

/** Lectura de la derecha: qué cubre exactamente el año que se está viendo.
 *  `null` mientras no se sepa (la primera carga), para no escribir un número
 *  inventado ni un «0 de 272» que sería falso. */
export function notaTiempo(
  anioSel: number | null,
  cobertura: Cobertura,
  clave: string,
  total: number | null,
): string | null {
  const n = coberturaDe(cobertura, clave, anioSel);
  if (n == null || total == null) return null;
  return n === 0 ? "sin publicar todavía" : `${fmt(n)} de ${fmt(total)} municipios`;
}

/** Año anterior de la serie, o `null` si el activo ya es el primero.
 *
 *  Lo usa el retroceso de apertura: `/poblacion/anios` incluye 2026 porque la tabla
 *  ya tiene sus filas de paro, así que el panel abría —siempre— en un mapa entero
 *  en beige. Decirlo con palabras no basta si lo primero que se ve no enseña nada:
 *  el año de apertura retrocede hasta el último con padrón publicado, y 2026 se
 *  queda en la línea, atenuado y a un clic. */
export function anioAnterior(anios: number[], anioSel: number | null): number | null {
  const asc = aniosAscendentes(anios);
  const i = anioSel == null ? -1 : asc.indexOf(anioSel);
  return i > 0 ? asc[i - 1] : null;
}

/** Siguiente año de la serie, o `null` si el activo ya es el último: eso es lo
 *  que para la reproducción. */
export function siguienteAnio(anios: number[], anioSel: number | null): number | null {
  const asc = aniosAscendentes(anios);
  if (!asc.length) return null;
  const i = anioSel == null ? -1 : asc.indexOf(anioSel);
  return i + 1 < asc.length ? asc[i + 1] : null;
}
