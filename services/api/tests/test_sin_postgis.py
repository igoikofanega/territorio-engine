"""La API no vuelve a depender de PostGIS. ADR 0007, decisión 3.

Es la condición que permite que sea una función sin estado sobre DynamoDB en el
despliegue. El ADR 0006 dio esto por hecho antes de tiempo —la ficha dejó de calcular el
centroide, pero las capas seguían usando ST_AsGeoJSON—; es aquí donde se cumple, así que
conviene que un test lo diga si alguien lo deshace.
"""

from __future__ import annotations

from pathlib import Path

_SRC = Path(__file__).resolve().parents[1] / "src" / "territorio_api"
_POSTGIS = (
    "ST_AsGeoJSON",
    "ST_SimplifyPreserveTopology",
    "ST_Centroid",
    "geom_4326",
    "geom_25830",
)


def test_ningun_fichero_de_la_api_usa_postgis():
    culpables = [
        f"{f.relative_to(_SRC)}: {marca}"
        for f in sorted(_SRC.rglob("*.py"))
        for marca in _POSTGIS
        if marca in f.read_text(encoding="utf-8")
    ]
    assert not culpables, "la API volvió a depender de PostGIS:\n  " + "\n  ".join(culpables)


def test_no_quedan_endpoints_de_capas_ni_de_anios():
    """Las capas son ficheros y los años viven dentro de ellos."""
    fuente = (_SRC / "main.py").read_text(encoding="utf-8")
    assert "geojson" not in fuente
    assert "/anios" not in fuente
