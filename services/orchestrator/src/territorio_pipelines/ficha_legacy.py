"""Espejo desechable de la ruta antigua de `/municipio/{cod}`, portado a sincrono.

**Copia literal de `services/api/src/territorio_api/main.py`, sin refactorizar nada.** Es
el patron contra el que `tests/test_equivalencia_ficha.py` compara el documento
materializado (ADR 0006, decision 5). Cualquier mejora aqui invalidaria la comparacion: lo
que se quiere medir es la igualdad con lo que la API devuelve HOY, verrugas incluidas.

Se borra en cuanto el corte este hecho.

Transformacion aplicada, mecanica y completa: la corrutina pasa a funcion, el gestor de
contexto asincrono a sincrono, las esperas de `conn.execute` desaparecen y el 404 de
FastAPI pasa a `LookupError`. Nada mas cambia.
"""

from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.engine import Engine

from .provincias import PROVINCIAS

__all__ = ["ficha_en_vivo"]


def ficha_en_vivo(engine: Engine, cod: str) -> dict:
    """Ficha completa de un municipio: identidad, wiki, serie, índice, ML, arquetipo y similares."""
    with engine.connect() as conn:
        base = (
            conn.execute(
                text("""
                    SELECT cod_municipio, nombre, cod_provincia, cod_ccaa, superficie_km2,
                           ST_Y(ST_Centroid(geom_4326)) AS lat,
                           ST_X(ST_Centroid(geom_4326)) AS lon
                    FROM dim_municipio WHERE cod_municipio = :cod
                """),
                {"cod": cod},
            )
        ).one_or_none()
        if base is None:
            raise LookupError(cod)

        serie = (
            conn.execute(
                text("""
                    SELECT anio, poblacion_total, paro_media_anual,
                           renta_neta_media_persona AS renta, alquiler_eur_m2 AS alquiler,
                           temp_media_anual AS temp, precip_anual_mm AS precip,
                           pct_extranjeros,
                           -- Banderas de calidad: un hueco enmascarado por secreto
                           -- estadístico no es lo mismo que un dato no publicado, y la
                           -- media anual de paro sobre 7 meses no es la de 12. Y la
                           -- renta de un municipio de menos de 100 habitantes es, desde
                           -- 2020, la media de su comarca que asigna el INE.
                           flag_renta_secreto, flag_renta_asignada, paro_meses
                    FROM fact_municipio_anual
                    WHERE cod_municipio = :cod
                    ORDER BY anio
                """),
                {"cod": cod},
            )
        ).all()

        indice = (
            conn.execute(
                text("""
                    SELECT anio, score, c_renta, c_paro, c_alquiler, c_envejecimiento, c_servicios
                    FROM indice_municipio WHERE cod_municipio = :cod
                    ORDER BY anio DESC LIMIT 1
                """),
                {"cod": cod},
            )
        ).one_or_none()

        pred = (
            conn.execute(
                text("""
                    SELECT anio_base, anio_horizonte, pob_base, pob_proyectada,
                           cambio_pct, cambio_inf, cambio_sup, drivers
                    FROM prediccion_ml WHERE cod_municipio = :cod
                """),
                {"cod": cod},
            )
        ).one_or_none()

        arq = (
            conn.execute(
                text("""
                    SELECT cluster, etiqueta FROM arquetipo_municipio
                    WHERE cod_municipio = :cod
                """),
                {"cod": cod},
            )
        ).one_or_none()

        wiki = (
            conn.execute(
                text("""
                    SELECT altitud, web, imagen, escudo, gentilicio,
                           wiki_titulo, descripcion, wiki_imagen
                    FROM municipio_wiki WHERE cod_municipio = :cod
                """),
                {"cod": cod},
            )
        ).one_or_none()

        serv = (
            conn.execute(
                text("""
                    SELECT n_salud, n_educacion, n_comercio, n_total
                    FROM municipio_servicios WHERE cod_municipio = :cod
                """),
                {"cod": cod},
            )
        ).one_or_none()

        rsg = (
            conn.execute(
                text("SELECT prob, nivel FROM riesgo_municipio WHERE cod_municipio = :cod"),
                {"cod": cod},
            )
        ).one_or_none()

        aisl = (
            conn.execute(
                text("""
                    SELECT km_salud, km_educacion, km_capital FROM municipio_aislamiento
                    WHERE cod_municipio = :cod
                """),
                {"cod": cod},
            )
        ).one_or_none()

        conect = (
            conn.execute(
                text("""
                    SELECT pct_fibra, pct_100mbps, pct_5g FROM municipio_conectividad
                    WHERE cod_municipio = :cod
                """),
                {"cod": cod},
            )
        ).one_or_none()

        aire_row = (
            conn.execute(
                text("SELECT pm25, no2, pm10, o3 FROM municipio_aire WHERE cod_municipio = :cod"),
                {"cod": cod},
            )
        ).one_or_none()

        clima_row = (
            conn.execute(
                text("""
                    SELECT temp_media_anual AS temp, precip_anual_mm AS precip,
                           temp_max_media, temp_min_media, temp_min_abs,
                           dias_despejados, humedad_media
                    FROM fact_municipio_anual
                    WHERE cod_municipio = :cod AND temp_media_anual IS NOT NULL
                    ORDER BY anio DESC LIMIT 1
                """),
                {"cod": cod},
            )
        ).one_or_none()

        rend = (
            conn.execute(
                text("""
                    SELECT residuo, z, clasificacion FROM rendimiento_municipio
                    WHERE cod_municipio = :cod
                """),
                {"cod": cod},
            )
        ).one_or_none()

        # Proyección cohorte-componente (Hamilton-Perry): el "contraste metodológico"
        # que registra el ADR 0004 frente al modelo estadístico. Se calcula desde hace
        # tiempo y hasta ahora no llegaba a ninguna pantalla. No se trae también
        # `proyeccion_municipio` (tendencia simple): nada la usaría, y una consulta más
        # en una función que ya encadena casi 20 no se paga sin motivo.
        cohorte = (
            conn.execute(
                text("""
                    SELECT anio_horizonte, pob_proyectada, cambio_pct, trayectoria
                    FROM proyeccion_cohorte WHERE cod_municipio = :cod
                """),
                {"cod": cod},
            )
        ).one_or_none()

        infl = (
            conn.execute(
                text("""
                    SELECT anio_inflexion, pend_antes, pend_despues, tipo, magnitud
                    FROM inflexion_municipio WHERE cod_municipio = :cod
                """),
                {"cod": cod},
            )
        ).one_or_none()

        demo = (
            conn.execute(
                text("""
                    SELECT saldo_vegetativo, saldo_migratorio, cambio_total, dominante, tipo
                    FROM demografia_municipio WHERE cod_municipio = :cod
                """),
                {"cod": cod},
            )
        ).one_or_none()

        gem = (
            conn.execute(
                text("""
                    SELECT g.cod_gemelo, d.nombre, d.cod_provincia, g.distancia,
                           g.crec_propio, g.crec_gemelo, g.divergencia
                    FROM gemelo_municipio g
                    JOIN dim_municipio d ON d.cod_municipio = g.cod_gemelo
                    WHERE g.cod_municipio = :cod
                """),
                {"cod": cod},
            )
        ).one_or_none()

        sim_row = (
            conn.execute(
                text("SELECT similares FROM similar_municipio WHERE cod_municipio = :cod"),
                {"cod": cod},
            )
        ).one_or_none()
        similares: list[dict] = []
        if sim_row and sim_row.similares:
            cods = [c for c in sim_row.similares.split(",") if c]
            if cods:
                nombres = (
                    conn.execute(
                        text("""
                            SELECT cod_municipio, nombre, cod_provincia
                            FROM dim_municipio WHERE cod_municipio = ANY(:cods)
                        """),
                        {"cods": cods},
                    )
                ).all()
                by_cod = {r.cod_municipio: r for r in nombres}
                similares = [
                    {
                        "cod": c,
                        "nombre": by_cod[c].nombre,
                        "provincia": PROVINCIAS.get(
                            by_cod[c].cod_provincia, by_cod[c].cod_provincia
                        ),
                    }
                    for c in cods
                    if c in by_cod
                ]

    return {
        "cod": base.cod_municipio,
        "nombre": base.nombre,
        "provincia": {
            "cod": base.cod_provincia,
            "nombre": PROVINCIAS.get(base.cod_provincia, base.cod_provincia),
        },
        "cod_ccaa": base.cod_ccaa,
        "superficie_km2": base.superficie_km2,
        "centroide": {"lat": base.lat, "lon": base.lon},
        "wiki": (
            {
                "descripcion": wiki.descripcion,
                "gentilicio": wiki.gentilicio,
                "altitud": wiki.altitud,
                "web": wiki.web,
                "imagen": wiki.wiki_imagen or wiki.imagen,
                "escudo": wiki.escudo,
                "wiki_titulo": wiki.wiki_titulo,
            }
            if wiki
            else None
        ),
        "serie": [
            {
                "anio": r.anio,
                "poblacion": r.poblacion_total,
                "paro": r.paro_media_anual,
                "renta": r.renta,
                "alquiler": r.alquiler,
                "temp": r.temp,
                "precip": r.precip,
                "pct_extranjeros": r.pct_extranjeros,
                "renta_secreto": r.flag_renta_secreto,
                "renta_asignada": r.flag_renta_asignada,
                "paro_meses": r.paro_meses,
            }
            for r in serie
        ],
        "indice": (
            {
                "anio": indice.anio,
                "score": indice.score,
                "componentes": {
                    "renta": indice.c_renta,
                    "paro": indice.c_paro,
                    "alquiler": indice.c_alquiler,
                    "envejecimiento": indice.c_envejecimiento,
                    "servicios": indice.c_servicios,
                },
            }
            if indice
            else None
        ),
        "prediccion": (
            {
                "anio_base": pred.anio_base,
                "anio_horizonte": pred.anio_horizonte,
                "pob_base": pred.pob_base,
                "pob_proyectada": pred.pob_proyectada,
                "cambio_pct": pred.cambio_pct,
                "cambio_inf": pred.cambio_inf,
                "cambio_sup": pred.cambio_sup,
                "drivers": pred.drivers,
            }
            if pred
            else None
        ),
        "arquetipo": ({"cluster": arq.cluster, "etiqueta": arq.etiqueta} if arq else None),
        "inflexion": (
            {
                "anio": infl.anio_inflexion,
                "pend_antes": infl.pend_antes,
                "pend_despues": infl.pend_despues,
                "tipo": infl.tipo,
                "magnitud": infl.magnitud,
            }
            if infl
            else None
        ),
        "demografia": (
            {
                "saldo_vegetativo": demo.saldo_vegetativo,
                "saldo_migratorio": demo.saldo_migratorio,
                "cambio_total": demo.cambio_total,
                "dominante": demo.dominante,
                "tipo": demo.tipo,
            }
            if demo
            else None
        ),
        "rendimiento": (
            {"residuo": rend.residuo, "z": rend.z, "clasificacion": rend.clasificacion}
            if rend
            else None
        ),
        "proyeccion_cohorte": (
            {
                "anio_horizonte": cohorte.anio_horizonte,
                "pob_proyectada": cohorte.pob_proyectada,
                "cambio_pct": cohorte.cambio_pct,
                "trayectoria": cohorte.trayectoria,
            }
            if cohorte
            else None
        ),
        "gemelo": (
            {
                "cod": gem.cod_gemelo,
                "nombre": gem.nombre,
                "provincia": PROVINCIAS.get(gem.cod_provincia, gem.cod_provincia),
                "distancia": gem.distancia,
                "crec_propio": gem.crec_propio,
                "crec_gemelo": gem.crec_gemelo,
                "divergencia": gem.divergencia,
            }
            if gem
            else None
        ),
        "servicios": (
            {
                "salud": serv.n_salud,
                "educacion": serv.n_educacion,
                "comercio": serv.n_comercio,
                "total": serv.n_total,
            }
            if serv
            else None
        ),
        "riesgo": (
            {"prob": round(rsg.prob * 100, 1), "nivel": rsg.nivel}
            if rsg and rsg.prob is not None
            else None
        ),
        "aislamiento": (
            {
                "km_salud": aisl.km_salud,
                "km_educacion": aisl.km_educacion,
                "km_capital": aisl.km_capital,
            }
            if aisl
            else None
        ),
        "conectividad": (
            {
                "pct_fibra": conect.pct_fibra,
                "pct_100mbps": conect.pct_100mbps,
                "pct_5g": conect.pct_5g,
            }
            if conect
            else None
        ),
        "aire": (
            {"pm25": aire_row.pm25, "no2": aire_row.no2, "pm10": aire_row.pm10, "o3": aire_row.o3}
            if aire_row
            else None
        ),
        "clima": (
            {
                "temp": clima_row.temp,
                "precip": clima_row.precip,
                "temp_max_media": clima_row.temp_max_media,
                "temp_min_media": clima_row.temp_min_media,
                "temp_min_abs": clima_row.temp_min_abs,
                "dias_despejados": clima_row.dias_despejados,
                "humedad_media": clima_row.humedad_media,
            }
            if clima_row
            else None
        ),
        "similares": similares,
    }
