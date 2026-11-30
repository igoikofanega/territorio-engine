"""Los ficheros que sustituyen a la API (ADR 0008), sin base de datos.

La equivalencia exacta con los endpoints la prueba otro test, contra la API en vivo. Aquí
solo lo que puede romperse sin que esa comparación lo vea: la forma de cada documento y la
serialización de lo que FastAPI convertía por su cuenta.
"""

from __future__ import annotations

import datetime as dt
import json
from decimal import Decimal

import pytest

from territorio_pipelines.datos import (
    COLUMNAS_INDICE,
    construir_buscar,
    construir_indice,
    construir_narrativa,
    construir_noticias,
    construir_provincias,
    escribir,
)


def test_provincias_lleva_lista_total_y_ambito_de_noticias():
    doc = construir_provincias(["01", "31", "53"], {"31"}, 8217)
    assert doc["total"] == 8217
    assert doc["noticias"] == ["31"]
    assert doc["provincias"][1] == {"cod": "31", "nombre": "Navarra", "piramide": True}
    # La rareza del ADR 0007 se reproduce: una provincia sin nombre conocido sale con el código.
    assert doc["provincias"][2] == {"cod": "53", "nombre": "53", "piramide": False}


def test_noticias_serializa_la_fecha_como_el_endpoint():
    fila = {
        "titular": "t",
        "medio": "m",
        "url": "u",
        "fecha": dt.date(2024, 3, 1),
        "tema": "empleo",
        "signo": 1.0,
    }
    doc = construir_noticias([fila, {**fila, "fecha": None}])
    assert doc["consultado"] is True
    assert [n["fecha"] for n in doc["noticias"]] == ["2024-03-01", None]


def test_municipio_sin_titulares_es_cero_noticias_no_no_consultado():
    assert construir_noticias([]) == {"consultado": True, "ambito": "Navarra", "noticias": []}


def test_narrativa():
    assert construir_narrativa(None) == {"disponible": False}
    assert construir_narrativa({"texto": "x", "modelo": "m"}) == {
        "disponible": True,
        "texto": "x",
        "modelo": "m",
    }


def test_buscar_conserva_el_orden_que_le_llega():
    """El orden es el de la colación de la base: reordenar aquí lo destruiría."""
    filas = [
        {"cod": "05019", "nombre": "Ávila", "cod_provincia": "05", "norm": "avila"},
        {"cod": "33004", "nombre": "Avilés", "cod_provincia": "33", "norm": "aviles"},
    ]
    doc = construir_buscar(filas)
    assert doc["municipios"] == [
        ["05019", "Ávila", "05", "avila"],
        ["33004", "Avilés", "33", "aviles"],
    ]
    assert doc["provincias"]["33"] == "Asturias"


def test_indice_respeta_las_columnas():
    fila = dict.fromkeys(COLUMNAS_INDICE, 1)
    fila["cod"] = "31201"
    doc = construir_indice([fila])
    assert doc["columnas"][0] == "cod"
    assert doc["filas"] == [[fila[c] for c in COLUMNAS_INDICE]]


def test_escribir_convierte_lo_que_convertia_fastapi(tmp_path):
    ruta = tmp_path / "a" / "x.json"
    escribir(ruta, {"d": Decimal("1.5"), "f": dt.date(2024, 1, 2)})
    assert json.loads(ruta.read_text()) == {"d": 1.5, "f": "2024-01-02"}
    assert not list(tmp_path.rglob("*.tmp"))


def test_escribir_no_traga_tipos_desconocidos(tmp_path):
    with pytest.raises(TypeError):
        escribir(tmp_path / "x.json", {"x": object()})
