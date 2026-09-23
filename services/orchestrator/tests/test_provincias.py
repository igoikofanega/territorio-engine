"""Las dos copias de PROVINCIAS no pueden divergir.

El orchestrator necesita el nombre de la provincia para meterlo en la ficha materializada
(ADR 0006); la API lo necesita para `/provincias` y `/resumen`. Son servicios
independientes, sin paquete común, así que hay dos diccionarios iguales en dos sitios.

Este test lee el fichero de la API como texto —no se puede importar: es otro entorno
virtual— y compara. Sin él, la ficha podría decir un nombre de provincia y `/provincias`
otro, y nada fallaría.

Si algún día aparece un paquete compartido o una tabla `dim_provincia`, este test sobra.
"""

from __future__ import annotations

import ast
from pathlib import Path

from territorio_pipelines.provincias import PROVINCIAS

# tests/ → orchestrator/ → services/ ; de ahí a services/api.
_API_CONSTANTS = (
    Path(__file__).resolve().parents[2] / "api" / "src" / "territorio_api" / "constants.py"
)


def _provincias_de_la_api() -> dict[str, str]:
    arbol = ast.parse(_API_CONSTANTS.read_text(encoding="utf-8"))
    for nodo in arbol.body:
        destino = getattr(nodo, "target", None) or next(iter(getattr(nodo, "targets", [])), None)
        if isinstance(destino, ast.Name) and destino.id == "PROVINCIAS":
            return ast.literal_eval(nodo.value)
    raise AssertionError(f"PROVINCIAS no encontrado en {_API_CONSTANTS}")


def test_el_fichero_de_la_api_existe():
    """Si la API se mueve de sitio, este test lo dice en vez de comparar contra nada."""
    assert _API_CONSTANTS.is_file(), f"no está {_API_CONSTANTS}"


def test_las_dos_copias_son_identicas():
    assert _provincias_de_la_api() == PROVINCIAS


def test_estan_las_52_provincias():
    assert len(PROVINCIAS) == 52
