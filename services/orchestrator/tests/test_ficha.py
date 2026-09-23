"""Tests del ensamblado de la ficha. Sin base de datos: las fuentes son diccionarios.

Lo que se protege es la **igualdad exacta** con la respuesta que la API devolvía cuando la
construía con 19 consultas (ADR 0006, decisión 5). Cada test de aquí fija un detalle que
la ruta antigua tenía y que un ensamblado ingenuo perdería.
"""

from __future__ import annotations

from territorio_pipelines.ficha import construir_ficha

_CLAVES = {
    "cod",
    "nombre",
    "provincia",
    "cod_ccaa",
    "superficie_km2",
    "centroide",
    "wiki",
    "serie",
    "indice",
    "prediccion",
    "arquetipo",
    "inflexion",
    "demografia",
    "rendimiento",
    "proyeccion_cohorte",
    "gemelo",
    "servicios",
    "riesgo",
    "aislamiento",
    "conectividad",
    "aire",
    "clima",
    "similares",
}

_SIN_DATO = (
    "wiki",
    "indice",
    "prediccion",
    "arquetipo",
    "inflexion",
    "demografia",
    "rendimiento",
    "proyeccion_cohorte",
    "gemelo",
    "servicios",
    "riesgo",
    "aislamiento",
    "conectividad",
    "aire",
    "clima",
)

_POR_MUNICIPIO = (
    "wiki",
    "indice",
    "pred",
    "arq",
    "serv",
    "rsg",
    "aisl",
    "conect",
    "aire",
    "clima",
    "rend",
    "cohorte",
    "infl",
    "demo",
    "gem",
    "sim",
)


def _vacias(cod: str = "31201", **extra):
    """Fuentes con el municipio en dim_municipio y nada más."""
    fuentes: dict = {
        "base": {
            cod: {
                "cod_municipio": cod,
                "nombre": "Pueblo",
                "cod_provincia": "31",
                "cod_ccaa": "15",
                "superficie_km2": 12.5,
                "lat": 42.8,
                "lon": -1.6,
            }
        },
        "nombres": {cod: {"nombre": "Pueblo", "cod_provincia": "31"}},
        "serie": {},
    }
    fuentes.update({k: {} for k in _POR_MUNICIPIO})
    fuentes.update(extra)
    return fuentes


def test_municipio_sin_tablas_auxiliares_tiene_todas_las_claves():
    """Un municipio solo en dim_municipio devuelve las 23 claves, con None donde no hay dato.

    La ruta antigua construía el dict con literales, así que las claves estaban SIEMPRE.
    Un ensamblado desde diccionarios tiende a omitirlas, y omitir una clave no es lo mismo
    que ponerla a null: el frontend lee `ficha.riesgo?.prob`, no `"riesgo" in ficha`.
    """
    doc = construir_ficha("31201", _vacias())
    assert set(doc) == _CLAVES
    for clave in _SIN_DATO:
        assert doc[clave] is None, clave
    assert doc["serie"] == []
    assert doc["similares"] == []
    assert doc["provincia"] == {"cod": "31", "nombre": "Navarra"}
    assert doc["centroide"] == {"lat": 42.8, "lon": -1.6}


def test_serie_conserva_orden_y_banderas_de_calidad():
    """`flag_renta_secreto` y `flag_renta_asignada` viajan renombradas en la ficha.

    Se llaman `renta_secreto` y `renta_asignada` en la respuesta: el frontend decide con
    ellas si enseña la variación de renta (ver calidad.ts). Perderlas al materializar haría
    que la ficha presentase como renta del municipio la media comarcal que el INE asigna
    desde 2020.
    """
    filas = [
        {
            "anio": 2015,
            "poblacion_total": 100,
            "paro_media_anual": 5.0,
            "renta": 18000.0,
            "alquiler": None,
            "temp": None,
            "precip": None,
            "pct_extranjeros": 1.0,
            "flag_renta_secreto": True,
            "flag_renta_asignada": False,
            "paro_meses": 12,
        },
        {
            "anio": 2023,
            "poblacion_total": 90,
            "paro_media_anual": 4.0,
            "renta": 18318.0,
            "alquiler": None,
            "temp": None,
            "precip": None,
            "pct_extranjeros": 2.0,
            "flag_renta_secreto": False,
            "flag_renta_asignada": True,
            "paro_meses": 7,
        },
    ]
    doc = construir_ficha("31201", _vacias(serie={"31201": filas}))
    assert [r["anio"] for r in doc["serie"]] == [2015, 2023]
    assert doc["serie"][1]["renta_asignada"] is True
    assert doc["serie"][1]["renta_secreto"] is False
    assert doc["serie"][1]["paro_meses"] == 7
    assert doc["serie"][0]["poblacion"] == 100


def test_riesgo_con_prob_nula_es_none_entero():
    """`round(prob * 100, 1)` revienta con None. La ruta antigua se protegía; esta también.

    La clave vale None, no {"prob": None, "nivel": ...}: es lo que hacía
    `if rsg and rsg.prob is not None` en main.py.
    """
    doc = construir_ficha("31201", _vacias(rsg={"31201": {"prob": None, "nivel": "bajo"}}))
    assert doc["riesgo"] is None


def test_riesgo_se_expresa_en_porcentaje_con_un_decimal():
    doc = construir_ficha("31201", _vacias(rsg={"31201": {"prob": 0.8677, "nivel": "alto"}}))
    assert doc["riesgo"] == {"prob": 86.8, "nivel": "alto"}


def test_similares_filtra_codigos_inexistentes_y_conserva_el_orden():
    """Un municipio fusionado desaparece de dim_municipio pero sigue en la lista guardada.

    La ruta antigua lo filtraba en silencio con `if c in by_cod`, conservando el orden de
    los que sí existen. El orden importa: es el del vecino más cercano al más lejano.
    """
    fuentes = _vacias(sim={"31201": {"similares": "31202,99999,31203"}})
    fuentes["nombres"].update(
        {
            "31202": {"nombre": "Otro", "cod_provincia": "31"},
            "31203": {"nombre": "Tercero", "cod_provincia": "01"},
        }
    )
    doc = construir_ficha("31201", fuentes)
    assert [s["cod"] for s in doc["similares"]] == ["31202", "31203"]
    assert doc["similares"][1]["provincia"] == "Araba/Álava"


def test_similares_vacio_cuando_la_cadena_esta_vacia():
    doc = construir_ficha("31201", _vacias(sim={"31201": {"similares": ""}}))
    assert doc["similares"] == []


def test_gemelo_resuelve_el_nombre_de_su_provincia():
    gem = {
        "cod_gemelo": "01059",
        "nombre": "Vitoria-Gasteiz",
        "cod_provincia": "01",
        "distancia": 0.42,
        "crec_propio": -1.2,
        "crec_gemelo": 0.8,
        "divergencia": 2.0,
    }
    doc = construir_ficha("31201", _vacias(gem={"31201": gem}))
    assert doc["gemelo"]["cod"] == "01059"
    assert doc["gemelo"]["provincia"] == "Araba/Álava"
    assert doc["gemelo"]["divergencia"] == 2.0


def _wiki(**kw):
    base = {
        "altitud": None,
        "web": None,
        "imagen": None,
        "escudo": None,
        "gentilicio": None,
        "wiki_titulo": None,
        "descripcion": None,
        "wiki_imagen": None,
    }
    base.update(kw)
    return base


def test_wiki_imagen_vacia_cae_a_la_imagen_de_wikidata():
    """`wiki.wiki_imagen or wiki.imagen`: la cadena vacía es falsy, no solo None.

    Un `if wiki_imagen is not None` dejaría la ficha con una imagen vacía, y el frontend
    pintaría un hueco roto en vez de la foto de Wikidata que sí existe.
    """
    wiki = _wiki(imagen="https://ej/wikidata.jpg", wiki_imagen="")
    doc = construir_ficha("31201", _vacias(wiki={"31201": wiki}))
    assert doc["wiki"]["imagen"] == "https://ej/wikidata.jpg"


def test_wiki_imagen_presente_gana_a_la_de_wikidata():
    wiki = _wiki(imagen="https://ej/wikidata.jpg", wiki_imagen="https://ej/wikipedia.jpg")
    doc = construir_ficha("31201", _vacias(wiki={"31201": wiki}))
    assert doc["wiki"]["imagen"] == "https://ej/wikipedia.jpg"


def test_wiki_no_expone_wiki_imagen_como_clave_propia():
    """La ficha tiene 7 claves en `wiki`; `wiki_imagen` se funde en `imagen`."""
    doc = construir_ficha("31201", _vacias(wiki={"31201": _wiki(descripcion="Un pueblo.")}))
    assert set(doc["wiki"]) == {
        "descripcion",
        "gentilicio",
        "altitud",
        "web",
        "imagen",
        "escudo",
        "wiki_titulo",
    }
