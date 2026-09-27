"""Tests del registro de capas en el orchestrator. Sin base de datos.

El registro se movió aquí desde la API (ADR 0007): quien genera los ficheros es el pipeline,
y la API deja de tener nada que ver con las capas. Estos tests son los que protegían el
registro en `services/api/tests/test_capas.py`, que se borra con él, más los que necesita el
formato nuevo.
"""

from __future__ import annotations

import pytest

from territorio_pipelines.capas import (
    CAPAS,
    CAPAS_POR_NOMBRE,
    Capa,
    construir_geometria,
    construir_valores,
    reconstruir,
    reconstruir_municipios,
)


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


# ─────────────────────────────────────────────────────────────────────────────
# Ensamblado: de filas de la base a los ficheros que sirve el mapa.
# ─────────────────────────────────────────────────────────────────────────────


def _fila(cod, nombre="Pueblo", prov=None, geom=None):
    return {
        "cod_municipio": cod,
        "nombre": nombre,
        "cod_provincia": prov or cod[:2],
        "geom": geom or {"type": "MultiPolygon", "coordinates": []},
    }


def test_la_geometria_sale_ordenada_por_codigo():
    """El endpoint ordenaba por `ORDER BY d.cod_municipio`; el fichero también.

    Es la predicción registrada del ADR 0007. El orden es observable: es el que Leaflet usa
    para apilar los polígonos, así que dos ficheros con los mismos municipios en distinto
    orden NO son equivalentes.
    """
    geom = construir_geometria([_fila("31201"), _fila("31001"), _fila("31100")])
    assert [m["cod"] for m in geom["31"]["municipios"]] == ["31001", "31100", "31201"]


def test_la_geometria_se_parte_por_provincia():
    geom = construir_geometria([_fila("31001"), _fila("01059"), _fila("31002")])
    assert sorted(geom) == ["01", "31"]
    assert len(geom["31"]["municipios"]) == 2
    assert geom["01"]["prov"] == "01"


def test_valores_conserva_todos_los_campos_de_la_capa():
    """16 de las 22 capas tienen más de un campo; `clima` tiene siete.

    Un valor escalar por municipio perdería todos menos uno. Por eso el fichero lleva
    `props` con el orden y una lista por municipio.
    """
    capa = CAPAS_POR_NOMBRE["clima"]
    filas = [
        {
            "cod_municipio": "31001",
            "temp": 12.1,
            "precip": 800.0,
            "temp_max_media": 18.0,
            "temp_min_media": 6.0,
            "temp_min_abs": -5.0,
            "dias_despejados": 60.0,
            "humedad_media": 70.0,
        }
    ]
    out = construir_valores(capa, {2024: filas})
    assert out["31"]["props"] == [
        "temp",
        "precip",
        "temp_max_media",
        "temp_min_media",
        "temp_min_abs",
        "dias_despejados",
        "humedad_media",
    ]
    assert out["31"]["valores"]["2024"]["31001"] == [12.1, 800.0, 18.0, 6.0, -5.0, 60.0, 70.0]


def test_hay_tres_categorias_de_anio_y_no_dos():
    """El año lo elige el cliente, lo elige el servidor, o no hay año.

    La categoría de en medio —`servicios`, `clima`, `indice`— es la que se pasa por alto:
    el endpoint les ponía `max(anio)` por su cuenta y emitía `properties: {"anio": N}`
    igualmente. Su fichero lleva UN año, no todos: servir todos cambiaría lo que el
    endpoint hacía, y ofrecer un selector que nunca existió.
    """
    elige_cliente = {c.nombre for c in CAPAS if c.anio is not None and c.anio.parametro}
    elige_servidor = {c.nombre for c in CAPAS if c.anio is not None and not c.anio.parametro}
    sin_anio = {c.nombre for c in CAPAS if c.anio is None}
    assert elige_cliente == {
        "coropleta",
        "renta",
        "alquiler",
        "paro",
        "extranjeros",
        "envejecimiento",
    }
    assert elige_servidor == {"servicios", "clima", "indice"}
    assert len(sin_anio) == 13


def test_un_municipio_sin_dato_conserva_sus_nulls():
    """Medido: /fibra.geojson?prov=54 devuelve 5 features con pct_fibra=None.

    No una lista vacía, y no `properties` sin la clave. El frontend distingue "no hay dato"
    de "no hay municipio", y fundirlos enseñaría un mapa en blanco como si el territorio no
    existiera.
    """
    capa = CAPAS_POR_NOMBRE["fibra"]
    filas = [{"cod_municipio": "54001", "pct_fibra": None, "pct_100mbps": None, "pct_5g": None}]
    out = construir_valores(capa, {None: filas})
    assert out["54"]["valores"]["54001"] == [None, None, None]


def test_una_capa_con_anio_agrupa_sus_anios_de_mas_reciente_a_mas_antiguo():
    capa = CAPAS_POR_NOMBRE["renta"]
    out = construir_valores(
        capa,
        {
            2022: [{"cod_municipio": "31001", "renta": 9012}],
            2023: [{"cod_municipio": "31001", "renta": 9284}],
        },
    )
    assert out["31"]["anios"] == [2023, 2022]
    assert out["31"]["valores"]["2023"]["31001"] == [9284]


_GEOM = {
    "prov": "31",
    "municipios": [
        {
            "cod": "31001",
            "nombre": "Abáigar",
            "geometry": {"type": "MultiPolygon", "coordinates": []},
        },
        {
            "cod": "31002",
            "nombre": "Abárzuza",
            "geometry": {"type": "MultiPolygon", "coordinates": []},
        },
    ],
}


def test_reconstruir_reproduce_el_featurecollection_del_endpoint():
    valores = {
        "capa": "renta",
        "prov": "31",
        "props": ["renta"],
        "anios": [2023],
        "valores": {"2023": {"31001": [9284], "31002": [8100]}},
    }
    fc = reconstruir(_GEOM, valores, 2023)
    assert fc["type"] == "FeatureCollection"
    assert fc["properties"] == {"anio": 2023}
    assert fc["features"][0] == {
        "type": "Feature",
        "properties": {"cod_municipio": "31001", "nombre": "Abáigar", "renta": 9284},
        "geometry": {"type": "MultiPolygon", "coordinates": []},
    }


def test_una_capa_sin_anio_no_lleva_properties_de_primer_nivel():
    """El endpoint solo emitía `properties` con año o en lisa.

    Añadirla siempre —aunque fuese null— rompería la igualdad exacta.
    """
    valores = {
        "capa": "riesgo",
        "prov": "31",
        "props": ["prob", "nivel"],
        "anios": None,
        "valores": {"31001": [0.0, "verde"], "31002": [0.1, "verde"]},
    }
    assert "properties" not in reconstruir(_GEOM, valores, None)


def test_lisa_lleva_la_variable_en_properties():
    valores = {
        "capa": "lisa-renta",
        "prov": "31",
        "props": ["valor", "categoria", "p"],
        "anios": None,
        "valores": {"31001": [1.2, "HH", 0.01]},
    }
    assert reconstruir(_GEOM, valores, None)["properties"] == {"variable": "renta"}


def test_un_municipio_sin_fila_de_valores_sale_con_las_props_a_null():
    """La geometría manda: si el municipio existe, el feature existe.

    El endpoint hacía LEFT JOIN desde dim_municipio, así que un municipio sin fila en la
    tabla de datos salía igualmente, con sus propiedades a null.
    """
    valores = {
        "capa": "riesgo",
        "prov": "31",
        "props": ["prob", "nivel"],
        "anios": None,
        "valores": {"31001": [0.0, "verde"]},
    }
    fc = reconstruir(_GEOM, valores, None)
    assert len(fc["features"]) == 2
    assert fc["features"][1]["properties"] == {
        "cod_municipio": "31002",
        "nombre": "Abárzuza",
        "prob": None,
        "nivel": None,
    }


def test_la_capa_base_es_la_geometria_sin_mas():
    """`municipios.geojson` no tiene fichero de valores: se sirve desde la geometría."""
    fc = reconstruir_municipios(_GEOM)
    assert "properties" not in fc
    assert fc["features"][0]["properties"] == {"cod_municipio": "31001", "nombre": "Abáigar"}


def test_el_anio_de_cada_capa_filtra_como_su_endpoint_de_anios():
    """La lista de años del fichero tiene que ser la que `/xxx/anios` devolvía.

    `fact_municipio_anual` tiene años a medio cargar: 2026 llegó con paro del SEPE y sin
    Padrón. El endpoint `/poblacion/anios` filtra `poblacion_total IS NOT NULL` justo por
    eso —su docstring cuenta que sin el filtro el mapa abría vacío— pero el `Anio` de
    `coropleta` en el registro no declaraba columna, así que `max(anio)` daba 2026.

    Nunca se notó porque el frontend siempre manda el año explícito. Al pasar a ficheros sí
    se notaría: 2026 entraría en la lista, sería el primero del selector y el mapa abriría
    en blanco. El registro pasa a decir lo que el endpoint ya hacía.
    """
    filtros = {
        "coropleta": ("fact_municipio_anual", "poblacion_total"),
        "renta": ("fact_municipio_anual", "renta_neta_media_persona"),
        "alquiler": ("fact_municipio_anual", "alquiler_eur_m2"),
        "paro": ("fact_municipio_anual", "paro_media_anual"),
        "extranjeros": ("fact_municipio_anual", "pct_extranjeros"),
        "envejecimiento": ("fact_piramide", None),
    }
    for nombre, (tabla, columna) in filtros.items():
        anio = CAPAS_POR_NOMBRE[nombre].anio
        assert anio is not None, nombre
        assert (anio.tabla, anio.columna) == (tabla, columna), nombre


def test_el_fichero_dice_si_el_ANIO_lo_elige_el_cliente():
    """`anios` con un solo elemento no significa "hay selector".

    Tres capas —servicios, clima, indice— tienen año que elegía el SERVIDOR: su fichero
    lleva uno, y su lista no está vacía. Decidir el selector por `anios.length > 0` le
    pondría al usuario un desplegable de una sola opción inerte donde nunca hubo ninguno.
    El fichero lo dice explícitamente en vez de dejarlo a un proxy que hoy funciona por
    coincidencia.
    """

    def flag(nombre, anio):
        capa = CAPAS_POR_NOMBRE[nombre]
        filas = [{"cod_municipio": "31001", **{p: None for _, p in capa.campos}}]
        return construir_valores(capa, {anio: filas})["31"]["elige_anio"]

    assert flag("renta", 2023) is True, "renta tiene selector"
    assert flag("clima", 2022) is False, "clima lo elegía el servidor"
    assert flag("indice", 2022) is False, "indice lo elegía el servidor"
    assert flag("servicios", 2025) is False, "servicios lo elegía el servidor"
    assert flag("riesgo", None) is False, "riesgo no tiene año"


def test_reconstruir_falla_claro_si_el_anio_no_esta_en_el_fichero():
    """Los dos `reconstruir` —Python y TypeScript— tienen que fallar igual.

    Divergían: Python lanzaba KeyError y TypeScript caía a `?? {}`, devolviendo un mapa
    entero con todas las propiedades a null y etiquetado con un año que no existe. Un mapa
    en blanco que parece un dato es peor que un error.
    """
    valores = {
        "capa": "renta",
        "prov": "31",
        "props": ["renta"],
        "elige_anio": True,
        "anios": [2023],
        "valores": {"2023": {"31001": [9284]}},
    }
    with pytest.raises(KeyError, match="2019"):
        reconstruir(_GEOM, valores, 2019)


def test_reconstruir_falla_claro_si_la_fila_tiene_menos_valores_que_props():
    """Un fichero a medio escribir no debe pintarse como si tuviera huecos legítimos."""
    valores = {
        "capa": "riesgo",
        "prov": "31",
        "props": ["prob", "nivel"],
        "elige_anio": False,
        "anios": None,
        "valores": {"31001": [0.0]},
    }
    with pytest.raises(ValueError):
        reconstruir(_GEOM, valores, None)
