"""Criterio de aceptación del ADR 0006, decisión 5.

El documento materializado tiene que ser idéntico a la respuesta que `/municipio/{cod}`
devolvía con 19 consultas. Exhaustivo, no muestreado: los 8.217 municipios. Con cobertura
total no hay pregunta de sesgo muestral que responder.

Igualdad exacta: se normaliza solo el orden de las claves (`sort_keys`). No se redondean
floats, no se normalizan fechas, no se funden `None` con clave ausente.

Se salta solo si no hay base de datos **con datos cargados**. En CI el job `integracion`
levanta un PostGIS vacío: ahí este test se salta, y hace bien — no tiene nada que comparar.

Este fichero y `ficha_legacy.py` se borran en cuanto el corte esté hecho: sin la ruta
antigua no hay contra qué comparar, y un test que no puede fallar es peor que ninguno.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text

from territorio_pipelines.ficha import construir_fichas, leer_fuentes

URL = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+psycopg2://territorio:territorio@localhost:5544/territorio"
)

#: Dónde dejar el detalle de las diferencias para poder clasificarlas a mano.
SALIDA = Path(os.environ.get("EQUIVALENCIA_SALIDA", "/tmp/equivalencia-ficha.json"))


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


def test_el_documento_es_identico_a_la_ruta_antigua(engine):
    """Los 8.217, uno a uno, contra la ruta que este trabajo va a borrar."""
    from territorio_pipelines.ficha_legacy import ficha_en_vivo

    fichas = construir_fichas(leer_fuentes(engine))
    diferencias = []
    for cod in sorted(fichas):
        esperado = ficha_en_vivo(engine, cod)
        obtenido = fichas[cod]
        if _canon(esperado) != _canon(obtenido):
            claves_malas = sorted(
                k
                for k in set(esperado) | set(obtenido)
                if _canon({k: esperado.get(k)}) != _canon({k: obtenido.get(k)})
            )
            diferencias.append(
                {
                    "cod": cod,
                    "claves": claves_malas,
                    "esperado": {k: esperado.get(k) for k in claves_malas},
                    "obtenido": {k: obtenido.get(k) for k in claves_malas},
                }
            )

    SALIDA.write_text(
        json.dumps(
            {"comparados": len(fichas), "diferencias": diferencias},
            indent=2,
            ensure_ascii=False,
            default=str,
        ),
        encoding="utf-8",
    )

    if diferencias:
        por_clave: dict[str, int] = {}
        for d in diferencias:
            for k in d["claves"]:
                por_clave[k] = por_clave.get(k, 0) + 1
        resumen = ", ".join(f"{k}={n}" for k, n in sorted(por_clave.items(), key=lambda x: -x[1]))

    assert not diferencias, (
        f"{len(diferencias)} de {len(fichas)} municipios difieren. "
        f"Por clave: {resumen}. Detalle en {SALIDA}"
    )
