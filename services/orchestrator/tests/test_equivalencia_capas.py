"""Criterio de aceptación del ADR 0007, decisión 5.

Los ficheros reconstruidos contra los endpoints en vivo, todas las combinaciones
`(capa, provincia, año)` más la capa base. Exhaustivo, no muestreado.

Igualdad exacta: se normaliza solo el orden de las claves. No se redondean floats, no se
funden `None` con clave ausente, y **no se relaja el orden de los `features`** — es el que
Leaflet usa para apilar los polígonos.

Se salta si no hay base de datos con datos. En CI el PostGIS del job `integracion` está
migrado pero vacío: ahí se salta, y hace bien.

Este fichero y `capas_legacy.py` se borran con el corte: sin los endpoints no hay contra
qué comparar, y un test que no puede fallar es peor que ninguno.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text

from territorio_pipelines.capas import (
    CAPAS,
    GEOM_SQL,
    construir_geometria,
    construir_valores,
    reconstruir,
    reconstruir_municipios,
)
from territorio_pipelines.capas_io import anios_de

URL = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+psycopg2://territorio:territorio@localhost:5544/territorio"
)
SALIDA = Path(os.environ.get("EQUIVALENCIA_SALIDA", "/tmp/equivalencia-capas.json"))


def _canon(doc: dict) -> str:
    return json.dumps(doc, sort_keys=True, ensure_ascii=False, default=str)


@pytest.fixture(scope="module")
def engine():
    try:
        eng = create_engine(URL, future=True)
        with eng.connect() as conn:
            n = conn.execute(text("SELECT count(*) FROM dim_municipio")).scalar_one()
    except Exception as exc:  # noqa: BLE001 — cualquier fallo = sin base utilizable
        pytest.skip(f"sin base de datos utilizable en {URL}: {type(exc).__name__}: {exc}")
    if n == 0:
        pytest.skip("la base está migrada pero vacía: nada que comparar")
    return eng


def test_las_capas_reconstruidas_son_identicas(engine):
    """Todas las combinaciones, una a una, contra la ruta que este trabajo va a borrar."""
    from territorio_pipelines.capas_legacy import capa_en_vivo, municipios_en_vivo

    with engine.connect() as conn:
        geometrias = construir_geometria([dict(m) for m in conn.execute(text(GEOM_SQL)).mappings()])
    provincias = sorted(geometrias)

    diferencias: list[dict] = []
    total = 0

    # La capa base: no tiene fichero de valores, sale de la geometría sola.
    for prov in provincias:
        total += 1
        if _canon(municipios_en_vivo(engine, prov)) != _canon(
            reconstruir_municipios(geometrias[prov])
        ):
            diferencias.append({"capa": "municipios", "prov": prov, "anio": None})

    for capa in CAPAS:
        por_anio: dict[int | None, list[dict]] = {}
        with engine.connect() as conn:
            for anio in anios_de(engine, capa):
                params = {"anio": anio} if anio is not None else {}
                por_anio[anio] = [
                    dict(m) for m in conn.execute(text(capa.sql_valores()), params).mappings()
                ]
        valores = construir_valores(capa, por_anio)
        for prov in provincias:
            for anio in por_anio:
                total += 1
                esperado = capa_en_vivo(engine, capa, prov, anio)
                obtenido = reconstruir(geometrias[prov], valores[prov], anio)
                if _canon(esperado) != _canon(obtenido):
                    diferencias.append(
                        {
                            "capa": capa.nombre,
                            "prov": prov,
                            "anio": anio,
                            "n_esperado": len(esperado["features"]),
                            "n_obtenido": len(obtenido["features"]),
                            "props_esperado": esperado.get("properties"),
                            "props_obtenido": obtenido.get("properties"),
                        }
                    )

    SALIDA.write_text(
        json.dumps(
            {"comparadas": total, "diferencias": diferencias},
            indent=2,
            ensure_ascii=False,
            default=str,
        ),
        encoding="utf-8",
    )

    por_capa: dict[str, int] = {}
    for d in diferencias:
        por_capa[d["capa"]] = por_capa.get(d["capa"], 0) + 1
    assert not diferencias, (
        f"{len(diferencias)} de {total} combinaciones difieren. "
        f"Por capa: {por_capa}. Detalle en {SALIDA}"
    )
