"""Espejo desechable de los endpoints de capas, portado a síncrono.

**Copia literal de `services/api/src/territorio_api/capas.py` y `routers/capas.py`, sin
refactorizar nada.** Es el patrón contra el que `tests/test_equivalencia_capas.py` compara
los ficheros (ADR 0007, decisión 5). Cualquier mejora aquí invalidaría la comparación: lo
que se mide es la igualdad con lo que la API devuelve HOY, verrugas incluidas.

Se borra en cuanto el corte esté hecho.

Transformación aplicada, mecánica y completa: la corrutina pasa a función con `engine` como
primer argumento, el gestor de contexto asíncrono a síncrono, y desaparecen las esperas de
`conn.execute`. El SQL se reconstruye aquí porque el `Capa` del orchestrator ya no tiene el
método `sql(con_prov)` de la API — es un porte literal de aquel método, no una reescritura.
"""

from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.engine import Engine

from .capas import Capa

__all__ = ["capa_en_vivo", "municipios_en_vivo"]

#: Literal de `services/api/src/territorio_api/capas.py`.
GEOM = "ST_AsGeoJSON(ST_SimplifyPreserveTopology(d.geom_4326, 0.001))::json AS geom"


def _sql_api(capa: Capa, con_prov: bool) -> str:
    """Porte literal de `Capa.sql(con_prov)` de la API: con geometría y con filtro."""
    seleccion = ", ".join(f"{expr} AS {prop}" for expr, prop in capa.campos)
    joins = []
    if capa.tabla:
        cond = f"{capa.alias}.cod_municipio = d.cod_municipio"
        if capa.join_por_anio:
            cond += f" AND {capa.alias}.anio = :anio"
        joins.append(f"LEFT JOIN {capa.tabla} {capa.alias} ON {cond}")
    joins.extend(capa.joins_extra)
    where = "WHERE d.cod_provincia = :prov" if con_prov else ""
    return f"""
        SELECT d.cod_municipio, d.nombre, {seleccion}, {GEOM}
        FROM dim_municipio d
        {" ".join(joins)}
        {where}
        ORDER BY d.cod_municipio
    """  # noqa: S608 — literales del registro, no entrada de usuario


def _coleccion(capa: Capa, rows, anio: int | None) -> dict:
    """Porte literal de `_coleccion` de la API."""
    props = [prop for _, prop in capa.campos]
    salida: dict = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "properties": {
                    "cod_municipio": r.cod_municipio,
                    "nombre": r.nombre,
                    **{p: getattr(r, p) for p in props},
                },
                "geometry": r.geom,
            }
            for r in rows
        ],
    }
    if capa.anio is not None:
        salida["properties"] = {"anio": anio}
    return salida


def _consultar(engine: Engine, capa: Capa, prov: str | None, anio: int | None) -> dict:
    """Porte literal de `consultar` de la API."""
    with engine.connect() as conn:
        if capa.anio is not None and anio is None:
            anio = conn.execute(text(capa.anio.sql())).scalar_one_or_none()
        params: dict[str, object] = {}
        if capa.anio is not None:
            params["anio"] = anio
        if prov:
            params["prov"] = prov
        rows = conn.execute(text(_sql_api(capa, bool(prov))), params).all()
    return _coleccion(capa, rows, anio)


def _envejecimiento(engine: Engine, prov: str | None, anio: int | None) -> dict:
    """Porte literal de `envejecimiento_geojson` de `routers/capas.py`."""
    with engine.connect() as conn:
        if anio is None:
            anio = conn.execute(text("SELECT max(anio) FROM fact_piramide")).scalar_one_or_none()
        where = "WHERE d.cod_provincia = :prov" if prov else ""
        sql = text(f"""
            WITH agg AS (
                SELECT cod_municipio,
                       sum(poblacion) FILTER (WHERE edad_min < 15) AS pob_0_14,
                       sum(poblacion) FILTER (WHERE edad_min >= 65) AS pob_65_mas
                FROM fact_piramide WHERE anio = :anio GROUP BY cod_municipio
            )
            SELECT d.cod_municipio, d.nombre,
                   round(a.pob_65_mas::numeric / NULLIF(a.pob_0_14, 0) * 100)::int AS indice,
                   {GEOM}
            FROM dim_municipio d
            LEFT JOIN agg a ON a.cod_municipio = d.cod_municipio
            {where}
            ORDER BY d.cod_municipio
        """)  # noqa: S608 — `where` es literal fijo, no entrada de usuario
        params: dict[str, object] = {"anio": anio}
        if prov:
            params["prov"] = prov
        rows = conn.execute(sql, params).all()
    return {
        "type": "FeatureCollection",
        "properties": {"anio": anio},
        "features": [
            {
                "type": "Feature",
                "properties": {
                    "cod_municipio": r.cod_municipio,
                    "nombre": r.nombre,
                    "indice": r.indice,
                },
                "geometry": r.geom,
            }
            for r in rows
        ],
    }


def _lisa(engine: Engine, var: str, prov: str | None) -> dict:
    """Porte literal de `lisa_geojson` de `routers/capas.py`."""
    if var not in ("crecimiento", "renta"):
        raise ValueError(var)
    where = "AND d.cod_provincia = :prov" if prov else ""
    sql = text(f"""
        SELECT d.cod_municipio, d.nombre, l.valor, l.categoria, l.p, {GEOM}
        FROM dim_municipio d
        LEFT JOIN lisa_municipio l
               ON l.cod_municipio = d.cod_municipio AND l.variable = :var
        WHERE true {where}
        ORDER BY d.cod_municipio
    """)  # noqa: S608 — `where` es literal fijo, no entrada de usuario
    params: dict[str, object] = {"var": var}
    if prov:
        params["prov"] = prov
    with engine.connect() as conn:
        rows = conn.execute(sql, params).all()
    return {
        "type": "FeatureCollection",
        "properties": {"variable": var},
        "features": [
            {
                "type": "Feature",
                "properties": {
                    "cod_municipio": r.cod_municipio,
                    "nombre": r.nombre,
                    "valor": r.valor,
                    "categoria": r.categoria,
                    "p": r.p,
                },
                "geometry": r.geom,
            }
            for r in rows
        ],
    }


def municipios_en_vivo(engine: Engine, prov: str | None) -> dict:
    """Porte literal de `municipios_geojson` de `routers/capas.py`."""
    where = "WHERE cod_provincia = :prov" if prov else ""
    sql = text(f"""
        SELECT cod_municipio, nombre,
               ST_AsGeoJSON(ST_SimplifyPreserveTopology(geom_4326, 0.001))::json AS geom
        FROM dim_municipio
        {where}
        ORDER BY cod_municipio
    """)  # noqa: S608 — `where` es literal fijo, no entrada de usuario
    with engine.connect() as conn:
        rows = conn.execute(sql, {"prov": prov} if prov else {}).all()
    return {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "properties": {"cod_municipio": r.cod_municipio, "nombre": r.nombre},
                "geometry": r.geom,
            }
            for r in rows
        ],
    }


def capa_en_vivo(engine: Engine, capa: Capa, prov: str | None, anio: int | None) -> dict:
    """Despacha a la función que la API usaba para esta capa."""
    if capa.nombre == "envejecimiento":
        return _envejecimiento(engine, prov, anio)
    if capa.nombre.startswith("lisa-"):
        return _lisa(engine, capa.nombre.removeprefix("lisa-"), prov)
    return _consultar(engine, capa, prov, anio)
