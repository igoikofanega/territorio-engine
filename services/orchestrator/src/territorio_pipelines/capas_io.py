"""Lectura masiva y escritura de los ficheros de capas. Spec: docs/adr/0007.

La escritura es atómica —temporal y `os.replace`— porque el servidor de desarrollo sirve
este mismo directorio: sin eso, recargar el mapa mientras corre el pipeline puede leer un
JSON a medio escribir.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.engine import Engine

from .capas import CAPAS, GEOM_SQL, Capa, construir_geometria, construir_valores

#: Dentro del contenedor es el volumen montado desde `frontend/public/capas`.
DESTINO = Path(os.environ.get("CAPAS_DIR", "/data/capas"))


def escribir(destino: Path, doc: dict) -> int:
    """Escribe `doc` como JSON de forma atómica. Devuelve los bytes escritos."""
    destino.parent.mkdir(parents=True, exist_ok=True)
    tmp = destino.with_suffix(".tmp")
    datos = json.dumps(doc, ensure_ascii=False, separators=(",", ":"))
    tmp.write_text(datos, encoding="utf-8")
    os.replace(tmp, destino)
    return len(datos.encode("utf-8"))


def anios_de(engine: Engine, capa: Capa) -> list[int | None]:
    """Los años que van al fichero de esta capa. Hay tres casos, no dos.

    - Sin año: una sola entrada `None`.
    - Año que elegía el CLIENTE (`parametro=True`): todos, con el mismo filtro
      `IS NOT NULL` que usaba su endpoint `/xxx/anios`. El filtro no es decorativo:
      `fact_municipio_anual` tiene años a medio cargar y sin él 2026 encabezaría el
      selector de población con el mapa vacío.
    - Año que elegía el SERVIDOR (`parametro=False`): solo `max(anio)`, que es lo que el
      endpoint ponía por su cuenta. Servir todos ofrecería un selector que nunca existió.
    """
    if capa.anio is None:
        return [None]
    with engine.connect() as conn:
        if not capa.anio.parametro:
            return [conn.execute(text(capa.anio.sql())).scalar_one_or_none()]
        filtro = f" WHERE {capa.anio.columna} IS NOT NULL" if capa.anio.columna else ""
        sql = f"SELECT DISTINCT anio FROM {capa.anio.tabla}{filtro} ORDER BY anio DESC"  # noqa: S608
        return [r[0] for r in conn.execute(text(sql))]


def load_capas(destino: Path | None = None) -> dict[str, int | float]:
    """Genera los ficheros de geometría y de valores. Devuelve el recuento."""
    from .db import engine

    raiz = destino or DESTINO
    with engine.connect() as conn:
        geom_filas = [dict(m) for m in conn.execute(text(GEOM_SQL)).mappings()]
    geometrias = construir_geometria(geom_filas)
    bytes_escritos = sum(
        escribir(raiz / "geometria" / f"{prov}.json", doc) for prov, doc in geometrias.items()
    )

    n_valores = 0
    for capa in CAPAS:
        por_anio: dict[int | None, list[dict]] = {}
        with engine.connect() as conn:
            for anio in anios_de(engine, capa):
                params = {"anio": anio} if anio is not None else {}
                por_anio[anio] = [
                    dict(m) for m in conn.execute(text(capa.sql_valores()), params).mappings()
                ]
        for prov, doc in construir_valores(capa, por_anio).items():
            bytes_escritos += escribir(raiz / "valores" / prov / f"{capa.nombre}.json", doc)
            n_valores += 1

    return {
        "geometrias": len(geometrias),
        "valores": n_valores,
        "mb": round(bytes_escritos / 1_000_000, 1),
    }
