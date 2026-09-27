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
    """Genera los ficheros de geometría y de valores. Devuelve el recuento.

    **Se lee todo antes de escribir nada.** Escribir según se lee dejaría, si la base falla
    en la capa 10 de 22, diez capas nuevas junto a doce viejas en disco: un mapa que mezcla
    la población de este año con la renta del anterior, servido sin ninguna señal, porque
    el asset falla y la comprobación `blocking` ni siquiera llega a correr. Leyendo primero,
    un fallo de base no toca el disco, y la escritura entera es menos de un segundo.

    Los 26 MB caben de sobra en memoria, y la alternativa —un directorio de paso y un
    intercambio al final— cuesta más de lo que esta forma ya resuelve.
    """
    from .db import engine

    raiz = destino or DESTINO
    with engine.connect() as conn:
        geometrias = construir_geometria([dict(m) for m in conn.execute(text(GEOM_SQL)).mappings()])
        valores: dict[str, dict[str, dict]] = {}
        for capa in CAPAS:
            por_anio: dict[int | None, list[dict]] = {}
            for anio in anios_de(engine, capa):
                params = {"anio": anio} if anio is not None else {}
                por_anio[anio] = [
                    dict(m) for m in conn.execute(text(capa.sql_valores()), params).mappings()
                ]
            valores[capa.nombre] = construir_valores(capa, por_anio)

    bytes_escritos = 0
    esperados: set[Path] = set()
    for prov, doc in geometrias.items():
        ruta = raiz / "geometria" / f"{prov}.json"
        bytes_escritos += escribir(ruta, doc)
        esperados.add(ruta)
    for nombre, por_prov in valores.items():
        for prov, doc in por_prov.items():
            ruta = raiz / "valores" / prov / f"{nombre}.json"
            bytes_escritos += escribir(ruta, doc)
            esperados.add(ruta)

    # Una capa retirada de CAPAS o renombrada dejaría su .json servido para siempre:
    # `capas_completas` comprueba presencia, nunca ausencia.
    huerfanos = [f for f in raiz.rglob("*.json") if f not in esperados]
    for f in huerfanos:
        f.unlink()

    return {
        "geometrias": len(geometrias),
        "valores": sum(len(v) for v in valores.values()),
        "huerfanos_borrados": len(huerfanos),
        "mb": round(bytes_escritos / 1_000_000, 1),
    }
