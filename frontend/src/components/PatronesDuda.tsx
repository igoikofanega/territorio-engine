import { ESCALAS } from "../escalas";

/** Los patrones SVG del rayado de la capa «Predicción ML»: uno por clase de la rampa.
 *
 * Hace falta uno por clase porque el rayado no sustituye al color, se le pone encima:
 * el municipio sigue diciendo cuánto predice el modelo (el color) y además dice que no
 * se fía del signo (las rayas). Un único patrón gris borraría la primera mitad.
 *
 * Van en un `<svg>` de tamaño cero fuera del mapa a propósito: Leaflet reconstruye su
 * propio `<svg>` cada vez que cambia la capa, y unos `<defs>` metidos ahí dentro se
 * irían con él. Las referencias `url(#duda-N)` se resuelven en todo el documento, así
 * que desde el mapa se ven igual.
 */
export default function PatronesDuda() {
  return (
    <svg width="0" height="0" focusable="false" aria-hidden="true" style={{ position: "absolute" }}>
      <defs>
        {ESCALAS.prediccion.buckets.map(([, c], i) => (
          <pattern
            key={i}
            id={`duda-${i}`}
            width="8"
            height="8"
            patternUnits="userSpaceOnUse"
            patternTransform="rotate(45)"
          >
            <rect width="8" height="8" fill={c} />
            {/* La raya es del papel del mapa: sobre el coropleta se lee como un hueco
                en el color, que es justo lo que significa. */}
            <rect width="3" height="8" style={{ fill: "var(--papel)" }} opacity="0.92" />
          </pattern>
        ))}
      </defs>
    </svg>
  );
}
