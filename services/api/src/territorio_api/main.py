from collections.abc import Sequence

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import Row, text

from .constants import PROVINCIAS, PROVINCIAS_NOTICIAS
from .db import engine
from .routers import capas, ficha

app = FastAPI(title="territorio-engine API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_methods=["GET"],
    allow_headers=["*"],
)

# Las ~19 capas coropléticas se generan desde el registro declarativo de `capas.py`;
# el router añade además las tres que no comparten esa forma.
app.include_router(capas.router)
# La ficha se sirve desde `ficha_municipio`, ya ensamblada por el pipeline (ADR 0006).
app.include_router(ficha.router)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/health/db")
async def health_db() -> dict[str, str]:
    """Comprueba la conexión a PostGIS (prueba de extremo a extremo del stack)."""
    async with engine.connect() as conn:
        await conn.execute(text("SELECT 1"))
    return {"db": "ok"}


@app.get("/provincias")
async def provincias() -> list[dict]:
    """Provincias con datos, con nombre y si tienen pirámide (para el selector)."""
    async with engine.connect() as conn:
        munis = (
            await conn.execute(
                text("SELECT DISTINCT cod_provincia FROM dim_municipio ORDER BY cod_provincia")
            )
        ).all()
        con_pir = {
            r[0]
            for r in (
                await conn.execute(
                    text("SELECT DISTINCT left(cod_municipio, 2) FROM fact_piramide")
                )
            ).all()
        }
    return [
        {
            "cod": r.cod_provincia,
            "nombre": PROVINCIAS.get(r.cod_provincia, r.cod_provincia),
            "piramide": r.cod_provincia in con_pir,
        }
        for r in munis
    ]


@app.get("/resumen")
async def resumen(prov: str | None = None) -> dict:
    """Panel-resumen (España o una provincia): agregados, rankings y distribución."""
    filtro = "WHERE d.cod_provincia = :prov" if prov else ""
    p = {"prov": prov} if prov else {}

    async def top(
        orden: str, extra_join: str = "", extra_where: str = "", campo: str = ""
    ) -> Sequence[Row]:
        sel = f", {campo}" if campo else ""
        # si ya hay un WHERE por provincia, la condición extra se encadena con AND
        prefijo = "AND" if filtro else "WHERE"
        cond = f"{prefijo} {extra_where}" if extra_where else ""
        sql = text(f"""
            SELECT d.cod_municipio AS cod, d.nombre {sel}
            FROM dim_municipio d {extra_join}
            {filtro} {cond}
            ORDER BY {orden} LIMIT 6
        """)  # noqa: S608 — fragmentos literales fijos, `prov` va parametrizado
        async with engine.connect() as conn:
            return (await conn.execute(sql, p)).all()

    anio_idx = "(SELECT max(anio) FROM indice_municipio)"
    async with engine.connect() as conn:
        agg = (
            await conn.execute(
                text(f"""
                    SELECT count(*) AS n,
                           sum(f.poblacion_total) AS pob,
                           round(avg(i.score)::numeric, 1) AS indice_medio
                    FROM dim_municipio d
                    LEFT JOIN indice_municipio i
                           ON i.cod_municipio = d.cod_municipio AND i.anio = {anio_idx}
                    LEFT JOIN fact_municipio_anual f
                           ON f.cod_municipio = d.cod_municipio
                          AND f.anio = (SELECT max(anio) FROM fact_municipio_anual
                                        WHERE poblacion_total IS NOT NULL)
                    {filtro}
                """),  # noqa: S608
                p,
            )
        ).one()
        ext_medio = (
            await conn.execute(
                text(f"""
                    SELECT round(avg(f.pct_extranjeros)::numeric, 1) AS m
                    FROM fact_municipio_anual f JOIN dim_municipio d USING (cod_municipio)
                    WHERE f.anio = (SELECT max(anio) FROM fact_municipio_anual
                                    WHERE pct_extranjeros IS NOT NULL)
                    {("AND d.cod_provincia = :prov") if prov else ""}
                """),  # noqa: S608
                p,
            )
        ).scalar_one_or_none()
        riesgo = {
            r.nivel: r.n
            for r in (
                await conn.execute(
                    text(f"""
                        SELECT r.nivel, count(*) AS n
                        FROM riesgo_municipio r JOIN dim_municipio d USING (cod_municipio)
                        {filtro} GROUP BY r.nivel
                    """),  # noqa: S608
                    p,
                )
            ).all()
        }
        giros = {
            r.tipo: r.n
            for r in (
                await conn.execute(
                    text(f"""
                        SELECT i.tipo, count(*) AS n
                        FROM inflexion_municipio i JOIN dim_municipio d USING (cod_municipio)
                        {filtro} GROUP BY i.tipo
                    """),  # noqa: S608
                    p,
                )
            ).all()
        }
        # distribución del índice en tramos de 20
        dist = (
            await conn.execute(
                text(f"""
                    SELECT width_bucket(i.score, 0, 100, 5) AS tramo, count(*) AS n
                    FROM indice_municipio i JOIN dim_municipio d USING (cod_municipio)
                    WHERE i.anio = {anio_idx} {("AND d.cod_provincia = :prov") if prov else ""}
                    GROUP BY tramo ORDER BY tramo
                """),  # noqa: S608
                p,
            )
        ).all()
        # La respuesta agregada a la pregunta bandera: cuántos municipios el modelo
        # predice que crecen, cuántos que se vacían, y cuántos no permiten afirmar
        # ninguna de las dos cosas (banda de incertidumbre que cruza cero) — el mismo
        # criterio que `veredicto.ts::cruzaCero` en la ficha de un municipio, aplicado
        # aquí a los 8.217 (o los de la provincia) de golpe. No repite también el
        # criterio de discrepancia con la proyección cohorte-componente: esa segunda
        # condición existe para no afirmar una dirección en la ficha de UN municipio, y
        # aquí el peso lo lleva la banda —duplicar la lógica completa en SQL por una
        # agregación no compensa la deuda de mantener dos implementaciones sincronizadas.
        veredictos = (
            await conn.execute(
                text(f"""
                    SELECT
                        count(*) FILTER (WHERE p.cod_municipio IS NULL) AS sin_datos,
                        count(*) FILTER (WHERE p.cod_municipio IS NOT NULL
                                          AND p.cambio_inf >= 0) AS crece,
                        count(*) FILTER (WHERE p.cod_municipio IS NOT NULL
                                          AND p.cambio_sup <= 0) AS se_vacia,
                        count(*) FILTER (WHERE p.cod_municipio IS NOT NULL
                                          AND p.cambio_inf < 0 AND p.cambio_sup > 0) AS incierto
                    FROM dim_municipio d
                    LEFT JOIN prediccion_ml p ON p.cod_municipio = d.cod_municipio
                    {filtro}
                """),  # noqa: S608
                p,
            )
        ).one()

    def fmt(rows, campo):
        return [
            {"cod": r.cod, "nombre": r.nombre, "valor": getattr(r, campo)}
            for r in rows
            if getattr(r, campo) is not None
        ][:5]

    join_i = f"JOIN indice_municipio i ON i.cod_municipio = d.cod_municipio AND i.anio = {anio_idx}"
    mejor_indice = await top("i.score DESC NULLS LAST", join_i, campo="i.score AS score")
    peor_riesgo = await top(
        "r.prob DESC NULLS LAST",
        "JOIN riesgo_municipio r ON r.cod_municipio = d.cod_municipio",
        campo="r.prob AS prob",
    )
    mas_crecen = await top(
        "p.cambio_pct DESC NULLS LAST",
        "JOIN prediccion_ml p ON p.cod_municipio = d.cod_municipio",
        campo="p.cambio_pct AS cambio",
    )
    # El extremo que faltaba: "mas_crecen" solo enseñaba la cola de arriba. En un
    # proyecto sobre despoblación, la cola de abajo —quién se vacía más rápido— no es
    # opcional.
    mas_caen = await top(
        "p.cambio_pct ASC NULLS LAST",
        "JOIN prediccion_ml p ON p.cod_municipio = d.cod_municipio",
        campo="p.cambio_pct AS cambio",
    )
    # Gemelo divergente: dos municipios casi idénticos en datos que han tirado por
    # caminos distintos (ver ml/gemelos.py). Calculado desde hace tiempo, mostrado hasta
    # ahora solo en la ficha de un municipio a la vez; aquí sale el ranking de quiénes
    # divergen más de su par, en el ámbito entero.
    mas_divergen = await top(
        "g.divergencia DESC NULLS LAST",
        "JOIN gemelo_municipio g ON g.cod_municipio = d.cod_municipio",
        campo="g.divergencia AS divergencia",
    )
    remontan = await top(
        "inf.magnitud DESC NULLS LAST",
        "JOIN inflexion_municipio inf ON inf.cod_municipio = d.cod_municipio",
        "inf.tipo = 'remonta'",
        campo="inf.anio_inflexion AS anio",
    )

    return {
        "ambito": PROVINCIAS.get(prov, prov) if prov else "España",
        "n_municipios": agg.n,
        "poblacion": agg.pob,
        "indice_medio": float(agg.indice_medio) if agg.indice_medio is not None else None,
        "extranjeros_medio": float(ext_medio) if ext_medio is not None else None,
        "riesgo": {k: riesgo.get(k, 0) for k in ("verde", "ambar", "rojo")},
        "giros": {
            "remonta": giros.get("remonta", 0),
            "se_hunde": giros.get("se hunde", 0) + giros.get("acelera caída", 0),
        },
        # Respuesta agregada a la pregunta bandera. Mismo criterio que
        # veredicto.ts::cruzaCero, en SQL: ver el comentario junto a la consulta.
        "veredictos": {
            "crece": veredictos.crece,
            "se_vacia": veredictos.se_vacia,
            "incierto": veredictos.incierto,
            "sin_datos": veredictos.sin_datos,
        },
        "distribucion_indice": [{"tramo": r.tramo, "n": r.n} for r in dist if r.tramo],
        "rankings": {
            "mejor_indice": fmt(mejor_indice, "score"),
            "mayor_riesgo": [
                {"cod": r.cod, "nombre": r.nombre, "valor": round(r.prob * 100, 1)}
                for r in peor_riesgo
                if r.prob is not None
            ][:5],
            "mas_crecen": fmt(mas_crecen, "cambio"),
            "mas_caen": fmt(mas_caen, "cambio"),
            "mas_divergen": fmt(mas_divergen, "divergencia"),
            "remontan": fmt(remontan, "anio"),
        },
    }


@app.get("/municipios/count")
async def municipios_count() -> dict[str, int]:
    async with engine.connect() as conn:
        total = (await conn.execute(text("SELECT count(*) FROM dim_municipio"))).scalar_one()
    return {"total": total}


@app.get("/buscar")
async def buscar(q: str, limit: int = 12) -> list[dict]:
    """Busca municipios por nombre (prefijo primero, luego contiene). Case/acento-insensible."""
    q = q.strip()
    if len(q) < 2:
        return []
    limit = max(1, min(limit, 50))
    async with engine.connect() as conn:
        rows = (
            await conn.execute(
                text("""
                    SELECT cod_municipio, nombre, cod_provincia
                    FROM dim_municipio,
                         LATERAL (SELECT f_unaccent(lower(:qq)) AS q) q
                    WHERE f_unaccent(lower(nombre)) LIKE '%' || q.q || '%'
                    ORDER BY (f_unaccent(lower(nombre)) LIKE q.q || '%') DESC,
                             length(nombre), nombre
                    LIMIT :lim
                """),
                {"qq": q, "lim": limit},
            )
        ).all()
    return [
        {
            "cod": r.cod_municipio,
            "nombre": r.nombre,
            "provincia": PROVINCIAS.get(r.cod_provincia, r.cod_provincia),
            "cod_provincia": r.cod_provincia,
        }
        for r in rows
    ]


@app.get("/poblacion/anios")
async def poblacion_anios() -> list[int]:
    """Años con dato de población, no años presentes en la tabla.

    El filtro `IS NOT NULL` no es decorativo: `fact_municipio_anual` contiene años a
    medio cargar. 2026 tiene 7.030 filas de paro y cero de población, porque el CSV del
    SEPE del año en curso sale antes que el Padrón. Sin filtrar, este endpoint devolvía
    2026 el primero, el frontend lo tomaba como año por defecto y **el mapa abría vacío**.
    Es la misma trampa que `calendario.py` resuelve en el orquestador.
    """
    async with engine.connect() as conn:
        rows = (
            await conn.execute(
                text(
                    "SELECT DISTINCT anio FROM fact_municipio_anual "
                    "WHERE poblacion_total IS NOT NULL ORDER BY anio DESC"
                )
            )
        ).all()
    return [r.anio for r in rows]


@app.get("/envejecimiento/anios")
async def envejecimiento_anios() -> list[int]:
    async with engine.connect() as conn:
        rows = (
            await conn.execute(text("SELECT DISTINCT anio FROM fact_piramide ORDER BY anio DESC"))
        ).all()
    return [r.anio for r in rows]


@app.get("/paro/anios")
async def paro_anios() -> list[int]:
    async with engine.connect() as conn:
        rows = (
            await conn.execute(
                text(
                    "SELECT DISTINCT anio FROM fact_municipio_anual "
                    "WHERE paro_media_anual IS NOT NULL ORDER BY anio DESC"
                )
            )
        ).all()
    return [r.anio for r in rows]


@app.get("/renta/anios")
async def renta_anios() -> list[int]:
    async with engine.connect() as conn:
        rows = (
            await conn.execute(
                text(
                    "SELECT DISTINCT anio FROM fact_municipio_anual "
                    "WHERE renta_neta_media_persona IS NOT NULL ORDER BY anio DESC"
                )
            )
        ).all()
    return [r.anio for r in rows]


@app.get("/extranjeros/anios")
async def extranjeros_anios() -> list[int]:
    async with engine.connect() as conn:
        rows = (
            await conn.execute(
                text(
                    "SELECT DISTINCT anio FROM fact_municipio_anual "
                    "WHERE pct_extranjeros IS NOT NULL ORDER BY anio DESC"
                )
            )
        ).all()
    return [r.anio for r in rows]


@app.get("/alquiler/anios")
async def alquiler_anios() -> list[int]:
    async with engine.connect() as conn:
        rows = (
            await conn.execute(
                text(
                    "SELECT DISTINCT anio FROM fact_municipio_anual "
                    "WHERE alquiler_eur_m2 IS NOT NULL ORDER BY anio DESC"
                )
            )
        ).all()
    return [r.anio for r in rows]


# Etiquetas legibles de cada componente del índice, para explicar las recomendaciones.
_ETIQUETA_COMP = {
    "renta": "renta alta",
    "paro": "empleo sano",
    "alquiler": "alquiler asequible",
    "envejecimiento": "población joven",
    "servicios": "buenos servicios",
}


@app.get("/recomendar")
async def recomendar(
    pob_min: int | None = None,
    pob_max: int | None = None,
    alquiler_max: float | None = None,
    temp_min: float | None = None,
    temp_max: float | None = None,
    km_salud_max: float | None = None,
    w_renta: float = 0.25,
    w_paro: float = 0.20,
    w_alquiler: float = 0.20,
    w_envejecimiento: float = 0.15,
    w_servicios: float = 0.20,
    limit: int = 20,
) -> list[dict]:
    """'¿Dónde debería vivir yo?': filtros duros + pesos → top-N nacional explicado."""
    limit = max(1, min(limit, 100))
    pesos = {
        "renta": w_renta,
        "paro": w_paro,
        "alquiler": w_alquiler,
        "envejecimiento": w_envejecimiento,
        "servicios": w_servicios,
    }
    sql = text("""
        SELECT d.cod_municipio AS cod, d.nombre, d.cod_provincia,
               i.c_renta, i.c_paro, i.c_alquiler, i.c_envejecimiento, i.c_servicios,
               f.poblacion_total AS pob, f.alquiler_eur_m2 AS alquiler,
               f.temp_media_anual AS temp,
               a.km_salud, r.prob AS riesgo_prob, p.cambio_pct
        FROM indice_municipio i
        JOIN dim_municipio d ON d.cod_municipio = i.cod_municipio
        LEFT JOIN fact_municipio_anual f
               ON f.cod_municipio = i.cod_municipio AND f.anio = i.anio
        LEFT JOIN municipio_aislamiento a ON a.cod_municipio = i.cod_municipio
        LEFT JOIN riesgo_municipio r ON r.cod_municipio = i.cod_municipio
        LEFT JOIN prediccion_ml p ON p.cod_municipio = i.cod_municipio
        WHERE i.anio = (SELECT max(anio) FROM indice_municipio)
    """)
    async with engine.connect() as conn:
        rows = (await conn.execute(sql)).all()

    candidatos = []
    for r in rows:
        if pob_min is not None and (r.pob is None or r.pob < pob_min):
            continue
        if pob_max is not None and (r.pob is None or r.pob > pob_max):
            continue
        if alquiler_max is not None and r.alquiler is not None and r.alquiler > alquiler_max:
            continue
        if temp_min is not None and (r.temp is None or r.temp < temp_min):
            continue
        if temp_max is not None and (r.temp is None or r.temp > temp_max):
            continue
        if km_salud_max is not None and (r.km_salud is None or r.km_salud > km_salud_max):
            continue
        comps = {
            "renta": r.c_renta,
            "paro": r.c_paro,
            "alquiler": r.c_alquiler,
            "envejecimiento": r.c_envejecimiento,
            "servicios": r.c_servicios,
        }
        num = den = 0.0
        for k, v in comps.items():
            if v is None:
                continue
            num += pesos[k] * v
            den += pesos[k]
        if den == 0:
            continue
        score = num / den
        razones = sorted(
            ((k, v) for k, v in comps.items() if v is not None and pesos[k] > 0),
            key=lambda kv: kv[1] * pesos[kv[0]],
            reverse=True,
        )[:2]
        candidatos.append(
            {
                "cod": r.cod,
                "nombre": r.nombre,
                "provincia": PROVINCIAS.get(r.cod_provincia, r.cod_provincia),
                "score": round(score, 1),
                "razones": [_ETIQUETA_COMP[k] for k, _ in razones],
                "pob": r.pob,
                "alquiler": r.alquiler,
                "temp": r.temp,
                "riesgo_pct": round(r.riesgo_prob * 100, 1) if r.riesgo_prob is not None else None,
                "cambio_pct": r.cambio_pct,
            }
        )
    candidatos.sort(key=lambda c: c["score"], reverse=True)
    return candidatos[:limit]


#: Tope de titulares por ficha. Es un panel, no un archivo de prensa.
NOTICIAS_LIMITE = 20


@app.get("/municipio/{cod}/noticias")
async def municipio_noticias(cod: str, limit: int = NOTICIAS_LIMITE) -> dict:
    """Titulares atribuidos a un municipio, con enlace al medio original.

    Solo metadatos: titular, fecha, medio y enlace. Nunca el cuerpo del artículo
    (ver ADR 0005). El enlace lleva tráfico al medio, no lo sustituye.

    **`consultado` es la parte importante de esta respuesta.** La capa cubre solo
    Navarra, así que fuera de ahí una lista vacía significa "no se ha preguntado", no
    "no hay noticias". Servir esa diferencia es lo que impide que la interfaz enseñe un
    municipio de Cuenca como si no saliera nunca en la prensa.

    Se sirven únicamente los titulares que el clasificador dio por pertenecientes a este
    municipio: sin ese filtro, la ficha de Tudela (Navarra) mostraría noticias de Tudela
    de Duero (Valladolid).
    """
    async with engine.connect() as conn:
        prov = (
            await conn.execute(
                text("SELECT cod_provincia FROM dim_municipio WHERE cod_municipio = :cod"),
                {"cod": cod},
            )
        ).scalar_one_or_none()
        if prov is None:
            raise HTTPException(status_code=404, detail="municipio no encontrado")
        if prov not in PROVINCIAS_NOTICIAS:
            return {"consultado": False, "ambito": "Navarra", "noticias": []}

        filas = (
            await conn.execute(
                text("""
                    SELECT titular, medio, url, fecha, tema, signo
                    FROM noticia_municipio
                    WHERE cod_municipio = :cod AND pertenece
                    ORDER BY fecha DESC NULLS LAST
                    LIMIT :limit
                """),
                {"cod": cod, "limit": max(1, min(limit, 100))},
            )
        ).all()
    return {
        "consultado": True,
        "ambito": "Navarra",
        "noticias": [
            {
                "titular": f.titular,
                "medio": f.medio,
                "url": f.url,
                "fecha": f.fecha.isoformat() if f.fecha else None,
                "tema": f.tema,
                "signo": f.signo,
            }
            for f in filas
        ],
    }


@app.get("/municipio/{cod}/narrativa")
async def municipio_narrativa(cod: str) -> dict:
    """Informe narrativo precalculado con grounding determinista."""
    async with engine.connect() as conn:
        fila = (
            await conn.execute(
                text("""
                    SELECT texto, modelo, aceptado
                    FROM narrativa_municipio
                    WHERE cod_municipio = :cod AND aceptado
                """),
                {"cod": cod},
            )
        ).one_or_none()
    if fila is None:
        return {"disponible": False}
    return {
        "disponible": True,
        "texto": fila.texto,
        "modelo": fila.modelo,
    }
