"""Ensamblado de la ficha del municipio. Spec: docs/adr/0006-ficha-materializada.md.

`construir_fichas` es pura: recibe diccionarios y devuelve diccionarios, sin tocar la base
de datos. Eso es lo que permite probarla sin base y lo que permite que el mismo documento
acabe en DynamoDB cuando la plataforma salga a AWS.

La forma del documento **no se diseña aquí**: se copia de lo que `/municipio/{cod}` ya
devolvía. Cualquier mejora sobre esa forma rompe la igualdad exacta que hace seguro el
corte, y va en otro commit (ADR 0006, decisión 6).
"""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import Engine

from .provincias import PROVINCIAS

Fuentes = dict[str, Any]


def _nombre_provincia(cod_provincia: str | None) -> str | None:
    return PROVINCIAS.get(cod_provincia, cod_provincia) if cod_provincia else cod_provincia


def construir_ficha(cod: str, fuentes: Fuentes) -> dict[str, Any]:
    """Documento de un municipio. Espejo de `main.py:724-895`."""
    base = fuentes["base"][cod]
    wiki = fuentes["wiki"].get(cod)
    indice = fuentes["indice"].get(cod)
    pred = fuentes["pred"].get(cod)
    arq = fuentes["arq"].get(cod)
    serv = fuentes["serv"].get(cod)
    rsg = fuentes["rsg"].get(cod)
    aisl = fuentes["aisl"].get(cod)
    conect = fuentes["conect"].get(cod)
    aire_row = fuentes["aire"].get(cod)
    clima_row = fuentes["clima"].get(cod)
    rend = fuentes["rend"].get(cod)
    cohorte = fuentes["cohorte"].get(cod)
    infl = fuentes["infl"].get(cod)
    demo = fuentes["demo"].get(cod)
    gem = fuentes["gem"].get(cod)

    # La lista guardada puede citar municipios que ya no existen (fusiones): se filtran
    # conservando el orden, que es el del vecino más cercano al más lejano.
    sim = fuentes["sim"].get(cod)
    nombres = fuentes["nombres"]
    similares: list[dict[str, Any]] = []
    if sim and sim["similares"]:
        cods = [c for c in sim["similares"].split(",") if c]
        similares = [
            {
                "cod": c,
                "nombre": nombres[c]["nombre"],
                "provincia": _nombre_provincia(nombres[c]["cod_provincia"]),
            }
            for c in cods
            if c in nombres
        ]

    return {
        "cod": base["cod_municipio"],
        "nombre": base["nombre"],
        "provincia": {
            "cod": base["cod_provincia"],
            "nombre": _nombre_provincia(base["cod_provincia"]),
        },
        "cod_ccaa": base["cod_ccaa"],
        "superficie_km2": base["superficie_km2"],
        "centroide": {"lat": base["lat"], "lon": base["lon"]},
        "wiki": (
            {
                "descripcion": wiki["descripcion"],
                "gentilicio": wiki["gentilicio"],
                "altitud": wiki["altitud"],
                "web": wiki["web"],
                # La cadena vacía es falsy: cae a la imagen de Wikidata, igual que hacía
                # `wiki.wiki_imagen or wiki.imagen` en la ruta antigua.
                "imagen": wiki["wiki_imagen"] or wiki["imagen"],
                "escudo": wiki["escudo"],
                "wiki_titulo": wiki["wiki_titulo"],
            }
            if wiki
            else None
        ),
        "serie": [
            {
                "anio": r["anio"],
                "poblacion": r["poblacion_total"],
                "paro": r["paro_media_anual"],
                "renta": r["renta"],
                "alquiler": r["alquiler"],
                "temp": r["temp"],
                "precip": r["precip"],
                "pct_extranjeros": r["pct_extranjeros"],
                "renta_secreto": r["flag_renta_secreto"],
                "renta_asignada": r["flag_renta_asignada"],
                "paro_meses": r["paro_meses"],
            }
            for r in fuentes["serie"].get(cod, [])
        ],
        "indice": (
            {
                "anio": indice["anio"],
                "score": indice["score"],
                "componentes": {
                    "renta": indice["c_renta"],
                    "paro": indice["c_paro"],
                    "alquiler": indice["c_alquiler"],
                    "envejecimiento": indice["c_envejecimiento"],
                    "servicios": indice["c_servicios"],
                },
            }
            if indice
            else None
        ),
        "prediccion": (
            {
                "anio_base": pred["anio_base"],
                "anio_horizonte": pred["anio_horizonte"],
                "pob_base": pred["pob_base"],
                "pob_proyectada": pred["pob_proyectada"],
                "cambio_pct": pred["cambio_pct"],
                "cambio_inf": pred["cambio_inf"],
                "cambio_sup": pred["cambio_sup"],
                "drivers": pred["drivers"],
            }
            if pred
            else None
        ),
        "arquetipo": ({"cluster": arq["cluster"], "etiqueta": arq["etiqueta"]} if arq else None),
        "inflexion": (
            {
                "anio": infl["anio_inflexion"],
                "pend_antes": infl["pend_antes"],
                "pend_despues": infl["pend_despues"],
                "tipo": infl["tipo"],
                "magnitud": infl["magnitud"],
            }
            if infl
            else None
        ),
        "demografia": (
            {
                "saldo_vegetativo": demo["saldo_vegetativo"],
                "saldo_migratorio": demo["saldo_migratorio"],
                "cambio_total": demo["cambio_total"],
                "dominante": demo["dominante"],
                "tipo": demo["tipo"],
            }
            if demo
            else None
        ),
        "rendimiento": (
            {"residuo": rend["residuo"], "z": rend["z"], "clasificacion": rend["clasificacion"]}
            if rend
            else None
        ),
        "proyeccion_cohorte": (
            {
                "anio_horizonte": cohorte["anio_horizonte"],
                "pob_proyectada": cohorte["pob_proyectada"],
                "cambio_pct": cohorte["cambio_pct"],
                "trayectoria": cohorte["trayectoria"],
            }
            if cohorte
            else None
        ),
        "gemelo": (
            {
                "cod": gem["cod_gemelo"],
                "nombre": gem["nombre"],
                "provincia": _nombre_provincia(gem["cod_provincia"]),
                "distancia": gem["distancia"],
                "crec_propio": gem["crec_propio"],
                "crec_gemelo": gem["crec_gemelo"],
                "divergencia": gem["divergencia"],
            }
            if gem
            else None
        ),
        "servicios": (
            {
                "salud": serv["n_salud"],
                "educacion": serv["n_educacion"],
                "comercio": serv["n_comercio"],
                "total": serv["n_total"],
            }
            if serv
            else None
        ),
        "riesgo": (
            {"prob": round(rsg["prob"] * 100, 1), "nivel": rsg["nivel"]}
            if rsg and rsg["prob"] is not None
            else None
        ),
        "aislamiento": (
            {
                "km_salud": aisl["km_salud"],
                "km_educacion": aisl["km_educacion"],
                "km_capital": aisl["km_capital"],
            }
            if aisl
            else None
        ),
        "conectividad": (
            {
                "pct_fibra": conect["pct_fibra"],
                "pct_100mbps": conect["pct_100mbps"],
                "pct_5g": conect["pct_5g"],
            }
            if conect
            else None
        ),
        "aire": (
            {
                "pm25": aire_row["pm25"],
                "no2": aire_row["no2"],
                "pm10": aire_row["pm10"],
                "o3": aire_row["o3"],
            }
            if aire_row
            else None
        ),
        "clima": (
            {
                "temp": clima_row["temp"],
                "precip": clima_row["precip"],
                "temp_max_media": clima_row["temp_max_media"],
                "temp_min_media": clima_row["temp_min_media"],
                "temp_min_abs": clima_row["temp_min_abs"],
                "dias_despejados": clima_row["dias_despejados"],
                "humedad_media": clima_row["humedad_media"],
            }
            if clima_row
            else None
        ),
        "similares": similares,
    }


def construir_fichas(fuentes: Fuentes) -> dict[str, dict[str, Any]]:
    """Una ficha por municipio de `dim_municipio`."""
    return {cod: construir_ficha(cod, fuentes) for cod in fuentes["base"]}


#: Una consulta por tabla, todos los municipios de golpe. La ruta antigua hacía estas
#: mismas lecturas con `WHERE cod_municipio = :cod`, 19 veces por cada ficha servida.
_POR_CLAVE: dict[str, str] = {
    "base": """
        SELECT cod_municipio, nombre, cod_provincia, cod_ccaa, superficie_km2,
               ST_Y(ST_Centroid(geom_4326)) AS lat, ST_X(ST_Centroid(geom_4326)) AS lon
        FROM dim_municipio
    """,
    "wiki": """
        SELECT cod_municipio, altitud, web, imagen, escudo, gentilicio,
               wiki_titulo, descripcion, wiki_imagen
        FROM municipio_wiki
    """,
    # `DISTINCT ON` es el equivalente masivo de `ORDER BY anio DESC LIMIT 1` por municipio.
    "indice": """
        SELECT DISTINCT ON (cod_municipio)
               cod_municipio, anio, score, c_renta, c_paro, c_alquiler,
               c_envejecimiento, c_servicios
        FROM indice_municipio
        ORDER BY cod_municipio, anio DESC
    """,
    "clima": """
        SELECT DISTINCT ON (cod_municipio)
               cod_municipio, temp_media_anual AS temp, precip_anual_mm AS precip,
               temp_max_media, temp_min_media, temp_min_abs,
               dias_despejados, humedad_media
        FROM fact_municipio_anual
        WHERE temp_media_anual IS NOT NULL
        ORDER BY cod_municipio, anio DESC
    """,
    "pred": """
        SELECT cod_municipio, anio_base, anio_horizonte, pob_base, pob_proyectada,
               cambio_pct, cambio_inf, cambio_sup, drivers
        FROM prediccion_ml
    """,
    "arq": "SELECT cod_municipio, cluster, etiqueta FROM arquetipo_municipio",
    "serv": """
        SELECT cod_municipio, n_salud, n_educacion, n_comercio, n_total
        FROM municipio_servicios
    """,
    "rsg": "SELECT cod_municipio, prob, nivel FROM riesgo_municipio",
    "aisl": "SELECT cod_municipio, km_salud, km_educacion, km_capital FROM municipio_aislamiento",
    "conect": "SELECT cod_municipio, pct_fibra, pct_100mbps, pct_5g FROM municipio_conectividad",
    "aire": "SELECT cod_municipio, pm25, no2, pm10, o3 FROM municipio_aire",
    "rend": "SELECT cod_municipio, residuo, z, clasificacion FROM rendimiento_municipio",
    "cohorte": """
        SELECT cod_municipio, anio_horizonte, pob_proyectada, cambio_pct, trayectoria
        FROM proyeccion_cohorte
    """,
    "infl": """
        SELECT cod_municipio, anio_inflexion, pend_antes, pend_despues, tipo, magnitud
        FROM inflexion_municipio
    """,
    "demo": """
        SELECT cod_municipio, saldo_vegetativo, saldo_migratorio, cambio_total,
               dominante, tipo
        FROM demografia_municipio
    """,
    "gem": """
        SELECT g.cod_municipio, g.cod_gemelo, d.nombre, d.cod_provincia, g.distancia,
               g.crec_propio, g.crec_gemelo, g.divergencia
        FROM gemelo_municipio g
        JOIN dim_municipio d ON d.cod_municipio = g.cod_gemelo
    """,
    "sim": "SELECT cod_municipio, similares FROM similar_municipio",
}

_SERIE = """
    SELECT cod_municipio, anio, poblacion_total, paro_media_anual,
           renta_neta_media_persona AS renta, alquiler_eur_m2 AS alquiler,
           temp_media_anual AS temp, precip_anual_mm AS precip, pct_extranjeros,
           flag_renta_secreto, flag_renta_asignada, paro_meses
    FROM fact_municipio_anual
    ORDER BY cod_municipio, anio
"""

_NOMBRES = "SELECT cod_municipio, nombre, cod_provincia FROM dim_municipio"


def leer_fuentes(engine: Engine) -> Fuentes:
    """Las 17 tablas, de una en una y enteras. 19 consultas en total, no 19 × 8.217."""
    fuentes: Fuentes = {}
    with engine.connect() as conn:
        for clave, sql in _POR_CLAVE.items():
            fuentes[clave] = {
                fila["cod_municipio"]: fila
                for fila in (dict(m) for m in conn.execute(text(sql)).mappings())
            }
        serie: dict[str, list[dict[str, Any]]] = {}
        for fila in conn.execute(text(_SERIE)).mappings():
            serie.setdefault(fila["cod_municipio"], []).append(dict(fila))
        fuentes["serie"] = serie
        fuentes["nombres"] = {
            m["cod_municipio"]: dict(m) for m in conn.execute(text(_NOMBRES)).mappings()
        }
    return fuentes


_UPSERT = """
INSERT INTO ficha_municipio (cod_municipio, doc, generado_en)
VALUES (:cod, CAST(:doc AS jsonb), now())
ON CONFLICT (cod_municipio) DO UPDATE SET
    doc = EXCLUDED.doc,
    generado_en = EXCLUDED.generado_en
"""

_HUERFANAS = """
DELETE FROM ficha_municipio
WHERE cod_municipio NOT IN (SELECT cod_municipio FROM dim_municipio)
"""


def load_fichas() -> dict[str, int]:
    """Materializa las fichas de todos los municipios. Nunca deja la tabla vacía.

    Upsert más borrado de huérfanas en una transacción, no TRUNCATE + INSERT: desde el
    ADR 0006 la ficha no tiene ruta de respaldo, y `make datos` vuelca esta tabla a los
    ficheros que sirve la aplicación (ADR 0008): una tabla vacía en el momento del volcado
    es la aplicación caída, y el TRUNCATE deja una ventana en la que lo estaría.
    """
    from .db import engine

    fuentes = leer_fuentes(engine)
    fichas = construir_fichas(fuentes)
    with engine.begin() as conn:
        conn.execute(
            text(_UPSERT),
            [
                {"cod": cod, "doc": json.dumps(doc, ensure_ascii=False, sort_keys=True)}
                for cod, doc in fichas.items()
            ],
        )
        huerfanas = conn.execute(text(_HUERFANAS)).rowcount
    return {"municipios": len(fichas), "huerfanas_borradas": int(huerfanas or 0)}
