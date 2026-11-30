import { Search } from "lucide-react";
import { useEffect, useState } from "react";

import { buscar, cargarBuscar } from "../datos";
import type { Sugerencia } from "../types";

export default function Buscador({ onSelect }: { onSelect: (cod: string) => void }) {
  const [q, setQ] = useState("");
  const [items, setItems] = useState<Sugerencia[]>([]);
  const [abierto, setAbierto] = useState(false);
  const [cursor, setCursor] = useState(0);

  useEffect(() => {
    if (q.trim().length < 2) { setItems([]); return; }
    // La búsqueda es local (ADR 0008): el índice se descarga una vez y cada tecla es
    // una pasada sobre 8.217 nombres, sin red. `vigente` descarta la respuesta de una
    // tecla anterior si el índice aún estaba llegando.
    let vigente = true;
    cargarBuscar()
      .then((d) => { if (vigente) { setItems(buscar(d, q)); setCursor(0); } })
      .catch(() => setItems([]));
    return () => { vigente = false; };
  }, [q]);

  const pick = (s: Sugerencia) => {
    onSelect(s.cod);
    setQ(""); setItems([]); setAbierto(false);
  };

  return (
    <div style={{ position: "relative" }}>
      <Search
        size={14}
        strokeWidth={1.75}
        style={{ position: "absolute", left: 9, top: "50%", transform: "translateY(-50%)", color: "var(--text-2)", pointerEvents: "none" }}
      />
      <input
        className="input"
        style={{ paddingLeft: 28 }}
        value={q}
        onChange={(e) => { setQ(e.target.value); setAbierto(true); }}
        onFocus={() => setAbierto(true)}
        onBlur={() => setTimeout(() => setAbierto(false), 150)}
        onKeyDown={(e) => {
          if (!items.length) return;
          if (e.key === "ArrowDown") { e.preventDefault(); setCursor((c) => (c + 1) % items.length); }
          else if (e.key === "ArrowUp") { e.preventDefault(); setCursor((c) => (c - 1 + items.length) % items.length); }
          else if (e.key === "Enter") { e.preventDefault(); pick(items[cursor]); }
          else if (e.key === "Escape") { setAbierto(false); }
        }}
        placeholder="Buscar municipio…"
      />
      {abierto && items.length > 0 && (
        <ul className="panel" style={{ position: "absolute", top: "calc(100% + 4px)", left: 0, right: 0, margin: 0, padding: 4, listStyle: "none", maxHeight: 280, overflowY: "auto", zIndex: 1200 }}>
          {items.map((s, i) => (
            <li
              key={s.cod}
              onMouseDown={() => pick(s)}
              onMouseEnter={() => setCursor(i)}
              style={{ padding: "6px 8px", cursor: "pointer", borderRadius: 4, background: i === cursor ? "var(--accent-soft)" : "transparent", fontSize: 12 }}
            >
              <strong>{s.nombre}</strong>
              <span style={{ color: "var(--text-2)" }}> · {s.provincia}</span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
