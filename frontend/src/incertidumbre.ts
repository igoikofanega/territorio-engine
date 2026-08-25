import type { GeoJsonProperties } from "geojson";

/* ══════════════════════════════════════════════════════════════════════════
   LO QUE EL MODELO NO SABE

   `prediccion_ml` no devuelve un número: devuelve un número Y una banda
   (`cambio_inf`, `cambio_sup`). Las dos cosas viajaban ya al cliente en
   /prediccion.geojson, pero el mapa sólo pintaba la primera — así que 207 de los
   272 municipios de Navarra salían de un azul o un rojo tan rotundo como el de
   los 65 que el modelo sí sabe leer. En esos 207 la banda cruza el cero: el
   modelo no distingue si crecen o se vacían.

   La ficha ya lo decía («El modelo no distingue si X crecerá o perderá
   población…») y el resumen también. El mapa era el único sitio donde el motor
   afirmaba más de lo que sabe, y es justo el que más se mira.

   Esto es el vocabulario común de esa duda: lo usan la ficha (confianza),
   la capa «Predicción ML» (rayado) y la capa «Cuánta duda» (anchura).
   ══════════════════════════════════════════════════════════════════════════ */

/** Anchura de la banda, en puntos, que separa confianza alta / media / baja.
 *
 *  Vive aquí y no en `veredicto.ts` porque ahora corta en dos sitios: la palabra de
 *  la ficha y los tramos de la capa del mapa. Si cada uno llevara sus números, el
 *  mapa podría decir «mucha duda» donde la ficha dice «confianza alta», y una de
 *  las dos estaría mintiendo. */
export const ANCHO_CONFIANZA = { alta: 6, media: 14 } as const;

/** Anchura de la banda de predicción, en puntos porcentuales. `null` si el
 *  municipio no tiene predicción o le falta un extremo. */
export function anchuraBanda(p: GeoJsonProperties): number | null {
  const inf = p?.cambio_inf as number | null | undefined;
  const sup = p?.cambio_sup as number | null | undefined;
  if (inf == null || sup == null) return null;
  return Math.round((sup - inf) * 10) / 10;
}

/** El modelo no distingue el signo: la banda cruza el cero.
 *
 *  Misma condición que `cruzaCero` en `veredicto.ts` — estrictamente por debajo y
 *  por encima. Una banda que toca el cero por un lado (`inf = 0`) sí tiene signo:
 *  no cabe el caso contrario dentro de ella. */
export function sinSigno(p: GeoJsonProperties): boolean {
  const inf = p?.cambio_inf as number | null | undefined;
  const sup = p?.cambio_sup as number | null | undefined;
  return inf != null && sup != null && inf < 0 && sup > 0;
}

/** Cuántos municipios del mapa cargado no tienen signo determinado. Es el número
 *  que la leyenda necesita para que el rayado no sea un adorno: «207 de 272». */
export function cuentaSinSigno(features: { properties: GeoJsonProperties }[]): number {
  return features.filter((f) => sinSigno(f.properties)).length;
}
