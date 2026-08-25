import { Pause, Play } from "lucide-react";

import { type Cobertura, notaTiempo, pasosTiempo, progresoTiempo } from "../tiempo";

/** La línea de tiempo bajo el mapa: el segundo eje del producto, fuera del cajón.
 *
 * Era un `<select>` de 92 px en la cabecera de la sidebar, a media pantalla del mapa
 * que gobierna y sin decir nada de la serie: cuántos años hay, dónde estás, cuáles
 * tienen dato. Aquí los once años se ven a la vez, el año activo es un punto de oro y
 * el estado de cada uno se dibuja (ver `tiempo.ts` para qué se sabe y qué no).
 *
 * Ningún año se desactiva aunque se sepa que está vacío: el mapa es la única fuente
 * de cobertura que hay, así que impedir la visita sería impedir la comprobación. Lo
 * que sí cambia es lo que se lee al llegar — «sin publicar todavía» en vez de un mapa
 * entero en beige sin explicación.
 */
export default function LineaTiempo({
  anios,
  anioSel,
  onAnio,
  cobertura,
  clave,
  etiqueta,
  total,
  reproduciendo,
  onReproducir,
}: {
  anios: number[];
  anioSel: number | null;
  onAnio: (a: number) => void;
  cobertura: Cobertura;
  /** Ámbito de la cobertura aprendida: `capa|provincia` (ver `claveCobertura`). */
  clave: string;
  /** Nombre de la capa, para las frases: «Población de 2026: sin publicar todavía». */
  etiqueta: string;
  /** Municipios del mapa, el denominador de la cobertura. */
  total: number | null;
  reproduciendo: boolean;
  onReproducir: () => void;
}) {
  const pasos = pasosTiempo(anios, anioSel, cobertura, clave, etiqueta);
  const nota = notaTiempo(anioSel, cobertura, clave, total);
  const puedeReproducir = pasos.length > 1;

  return (
    <div className="linea-tiempo">
      <button
        className={`tiempo-play${reproduciendo ? " activo" : ""}`}
        onClick={onReproducir}
        disabled={!puedeReproducir}
        aria-pressed={reproduciendo}
        aria-label={reproduciendo ? "Pausar la serie" : "Recorrer la serie año a año"}
        title={reproduciendo ? "Pausar" : "Recorrer la serie año a año"}
      >
        {reproduciendo ? <Pause size={14} strokeWidth={0} fill="currentColor" /> : <Play size={14} strokeWidth={0} fill="currentColor" />}
      </button>

      <div style={{ flex: 1, minWidth: 0 }}>
        <div className="tiempo-anios">
          {pasos.map((p) => (
            <button
              key={p.anio}
              className={`tiempo-anio${p.activo ? " activo" : ""}${p.estado === "sin-datos" ? " vacio" : ""}`}
              onClick={() => onAnio(p.anio)}
              title={p.titulo}
              aria-current={p.activo ? "true" : undefined}
            >
              <span className="tiempo-punto" aria-hidden="true" />
              <span className="mono">{p.anio}</span>
            </button>
          ))}
        </div>
        {/* La barra no es decorativa: con once años, los puntos solos no dicen a qué
            altura de la serie estás de un vistazo. */}
        <div className="tiempo-barra">
          <div className="tiempo-progreso" style={{ width: `${progresoTiempo(anios, anioSel)}%` }} />
        </div>
      </div>

      <div className="tiempo-lectura">
        <div className="label-caps">{anioSel == null ? etiqueta : `${etiqueta} ${anioSel}`}</div>
        {/* Mientras no se sepa la cobertura no se escribe nada: el hueco se mantiene
            para que la línea no dé un salto al llegar el dato. */}
        <div className="tiempo-nota">{nota ?? " "}</div>
      </div>
    </div>
  );
}
