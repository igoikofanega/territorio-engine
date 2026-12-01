import { Component, type ErrorInfo, type ReactNode } from "react";

/** Un panel que se rompe no puede apagar la aplicación entera.
 *
 * React desmonta TODO el árbol cuando una excepción sube sin que nadie la pare. Eso
 * es lo que pasaba al pulsar «Resumen» contra un contenedor `api` más antiguo que el
 * panel: `/resumen` no traía `veredictos` y la pantalla entera —barra, sidebar y
 * mapa— se quedaba en negro. Negro no es un estado de la interfaz: no dice qué ha
 * pasado, no se puede volver atrás y parece que la aplicación no existe.
 *
 * Con un límite por vista, lo que se rompe es el hueco de esa vista y el resto sigue
 * en pie. No sustituye a manejar el caso conocido —el panel dice aparte qué campos le
 * faltan a la respuesta—, es la red por debajo de lo que no se ha previsto.
 */
export default class LimiteError extends Component<
  { que: string; children: ReactNode },
  { error: Error | null }
> {
  state: { error: Error | null } = { error: null };

  static getDerivedStateFromError(error: Error) {
    return { error };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    // La consola se queda con la traza completa: el mensaje de la interfaz es para
    // el que mira la pantalla, no para el que depura.
    console.error(`Fallo al pintar ${this.props.que}:`, error, info.componentStack);
  }

  render() {
    const { error } = this.state;
    if (!error) return this.props.children;
    return (
      <div style={{ height: "100%", overflowY: "auto", padding: 40, background: "var(--bg)" }}>
        <div className="panel" style={{ padding: 20, maxWidth: 560 }}>
          <h2 style={{ margin: "0 0 8px", fontSize: 16 }}>No se ha podido pintar {this.props.que}</h2>
          <p style={{ margin: "0 0 12px", fontSize: 13, color: "var(--text-2)", lineHeight: 1.5 }}>
            El resto del panel sigue funcionando. Si acabas de cambiar el pipeline, lo
            más probable es que los ficheros sean anteriores a esta interfaz: regenéralos
            con <span className="mono">make datos</span>.
          </p>
          <div
            className="mono"
            style={{ fontSize: 11, color: "var(--text-3)", background: "var(--panel-alt)", borderRadius: "var(--radius-sm)", padding: "8px 10px", marginBottom: 14, overflowX: "auto" }}
          >
            {error.message}
          </div>
          <button className="btn-primary" onClick={() => this.setState({ error: null })}>
            Reintentar
          </button>
        </div>
      </div>
    );
  }
}
