"""Tests del registro de capas en el orchestrator. Sin base de datos.

El registro se movió aquí desde la API (ADR 0007): quien genera los ficheros es el pipeline,
y la API deja de tener nada que ver con las capas. Estos tests son los que protegían el
registro en `services/api/tests/test_capas.py`, que se borra con él, más los que necesita el
formato nuevo.
"""

from __future__ import annotations

import pytest

from territorio_pipelines.capas import CAPAS, CAPAS_POR_NOMBRE, Capa


def test_nombres_unicos():
    nombres = [c.nombre for c in CAPAS]
    assert len(nombres) == len(set(nombres))


def test_lisa_esta_partida_en_dos_capas():
    """`var` era un parámetro de una ruta; aquí son dos capas.

    Arrastrar una dimensión `variable` que solo usa lisa habría metido una tercera forma de
    fichero para una sola capa.
    """
    assert "lisa-crecimiento" in CAPAS_POR_NOMBRE
    assert "lisa-renta" in CAPAS_POR_NOMBRE


def test_hay_22_capas_con_valores():
    """22 rutas en la API: menos `municipios`, más lisa partida en dos.

    `municipios.geojson` no entra: solo devolvía `cod_municipio`, `nombre` y geometría, que
    es exactamente el contenido del fichero de geometría. Darle un fichero de valores vacío
    sería duplicar 54 ficheros para no decir nada.
    """
    assert len(CAPAS) == 22


def test_municipios_no_es_una_capa():
    """La capa base del mapa se sirve desde el fichero de geometría, sin valores."""
    assert "municipios" not in CAPAS_POR_NOMBRE


def test_envejecimiento_si_es_una_capa():
    """Estaba fuera del registro en la API porque su SQL es una CTE, no un LEFT JOIN."""
    assert CAPAS_POR_NOMBRE["envejecimiento"].anio is not None


@pytest.mark.parametrize("capa", CAPAS, ids=lambda c: c.nombre)
def test_capa_bien_formada(capa: Capa):
    assert capa.campos, "una capa sin campos no aporta nada"
    props = [prop for _, prop in capa.campos]
    assert len(props) == len(set(props)), f"propiedades duplicadas en {capa.nombre}"
    # `cod_municipio` y `nombre` van en el fichero de geometría, no en el de valores.
    assert not {"cod_municipio", "nombre"} & set(props)


@pytest.mark.parametrize("capa", CAPAS, ids=lambda c: c.nombre)
def test_join_por_anio_requiere_anio(capa: Capa):
    if capa.join_por_anio:
        assert capa.anio is not None, f"{capa.nombre} filtra el JOIN por año pero no declara Anio"


@pytest.mark.parametrize("capa", CAPAS, ids=lambda c: c.nombre)
def test_sql_de_valores_no_pide_geometria(capa: Capa):
    """La consulta de valores no toca geometría: es lo que la hace barata.

    Solo una de las ~76 consultas del asset lleva `ST_AsGeoJSON`, y es la de geometría. Si
    una capa la arrastrase, volveríamos a pagar la simplificación 23 veces y por cada año.
    """
    sql = capa.sql_valores()
    assert "ST_AsGeoJSON" not in sql
    assert "ST_SimplifyPreserveTopology" not in sql
    assert "d.cod_municipio" in sql


@pytest.mark.parametrize("capa", CAPAS, ids=lambda c: c.nombre)
def test_sql_de_valores_no_filtra_por_provincia(capa: Capa):
    """Se lanza una vez para toda España y se parte en Python.

    Filtrar por provincia en SQL serían 54 consultas por capa y año en vez de una.
    """
    assert ":prov" not in capa.sql_valores()
