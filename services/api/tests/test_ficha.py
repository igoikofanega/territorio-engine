"""Tests del endpoint de ficha. Sin base de datos."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from territorio_api import main
from territorio_api.routers import ficha as ficha_router


class _Fila:
    def __init__(self, **kw):
        self.__dict__.update(kw)


class _Conn:
    def __init__(self, fila=None):
        self._fila = fila

    async def execute(self, *_a, **_k):
        return self

    def one_or_none(self):
        return self._fila


class _Engine:
    def __init__(self, conn):
        self.conn = conn

    def connect(self):
        conn = self.conn

        class _Ctx:
            async def __aenter__(self):
                return conn

            async def __aexit__(self, *_a):
                return False

        return _Ctx()


@pytest.fixture
def cliente(monkeypatch):
    """Ojo: se parchea el engine DEL ROUTER, no el de `main`.

    `routers/ficha.py` hace `from ..db import engine`, así que se lleva su propia
    referencia al objeto. Parchear `main.engine` —como hace test_narrativa.py, cuyo
    endpoint sí vive en main— no tendría ningún efecto aquí, y el test pasaría a hablar con
    la base de datos de verdad o a fallar por timeout.
    """

    def _con(fila):
        monkeypatch.setattr(ficha_router, "engine", _Engine(_Conn(fila)))
        return TestClient(main.app)

    return _con


def test_devuelve_el_documento_tal_cual(cliente):
    """La API no transforma nada: sirve el JSONB que el pipeline dejó escrito."""
    doc = {"cod": "31201", "nombre": "Pamplona", "riesgo": None, "similares": []}
    r = cliente(_Fila(doc=doc)).get("/municipio/31201")
    assert r.status_code == 200
    assert r.json() == doc


def test_municipio_sin_ficha_es_404(cliente):
    """Sin ruta de respaldo (ADR 0006, decisión 2): si no hay documento, no hay ficha."""
    r = cliente(None).get("/municipio/99999")
    assert r.status_code == 404
    assert r.json()["detail"] == "municipio no encontrado"


def test_la_ficha_ya_no_se_construye_en_la_peticion():
    """El corte borra las 404 líneas, no las deja comentadas ni tras un flag.

    Las dos marcas son las que solo usaba la ficha. `ST_Centroid` es la importante: mientras
    la ficha calculase el centroide en tiempo de petición, esa ruta no podía ser una función
    sin estado, que es lo que hace falta para la Lambda del despliegue.

    No se comprueba `gemelo_municipio`: lo usa `/resumen` para el ranking `mas_divergen`, y
    ese endpoint está fuera del alcance del ADR 0006.
    """
    from pathlib import Path

    fuente = Path(main.__file__).read_text(encoding="utf-8")
    assert "ST_Centroid" not in fuente, "la ficha no debe calcular geometría en la petición"
    assert "similar_municipio" not in fuente
    assert "municipio_ficha" not in fuente, "la función antigua sigue en main.py"
