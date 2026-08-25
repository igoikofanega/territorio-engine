// El orden importa y no es cosmético: leaflet.css trae su propio
// `.leaflet-container { background: #ddd }`, con la misma especificidad que el
// nuestro. Importado después (colgando de App.tsx, como estaba) ganaba él, y
// mientras las teselas no habían cargado el mapa era gris de Leaflet en vez del
// papel del sistema. Primero el de la librería, luego el nuestro.
import "leaflet/dist/leaflet.css";
import "./index.css";

import React from "react";
import ReactDOM from "react-dom/client";

import App from "./App";
import Movimiento from "./components/Movimiento";

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <Movimiento>
      <App />
    </Movimiento>
  </React.StrictMode>,
);
