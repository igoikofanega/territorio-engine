"""Ensamblado de la ficha del municipio. Spec: docs/adr/0006-ficha-materializada.md.

`construir_fichas` es pura: recibe diccionarios y devuelve diccionarios, sin tocar la base
de datos. Eso es lo que permite probarla sin base y lo que permite que el mismo documento
acabe en DynamoDB cuando la plataforma salga a AWS.

La forma del documento **no se diseña aquí**: se copia de lo que `/municipio/{cod}` ya
devolvía. Cualquier mejora sobre esa forma rompe la igualdad exacta que hace seguro el
corte, y va en otro commit (ADR 0006, decisión 6).
"""

from __future__ import annotations

from typing import Any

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
