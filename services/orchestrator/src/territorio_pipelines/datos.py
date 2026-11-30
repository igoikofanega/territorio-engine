"""Los ficheros que sustituyen a la API. Spec: docs/adr/0008-sin-api.md.

Lo que antes servían nueve endpoints se escribe aquí como JSON estático bajo
`frontend/public/datos/`, junto a las capas del ADR 0007:

    ficha/<cod>.json       8.217 · /municipio/{cod}, volcado de `ficha_municipio`
    noticias/<cod>.json    Navarra · /municipio/{cod}/noticias
    narrativa/<cod>.json   Navarra · /municipio/{cod}/narrativa
    resumen/<prov>.json    54 · /resumen?prov=
    provincias.json        /provincias y /municipios/count
    buscar.json            los datos de /buscar; la lógica va al navegador
    indice.json            los datos de /recomendar; la lógica va al navegador

**La forma de cada documento no se diseña aquí: se copia de lo que el endpoint devolvía.**
Cualquier mejora rompe la igualdad exacta que hace seguro el corte (ADR 0008, decisión 5).

Dos decisiones que no son volcado:

- `buscar.json` lleva cada nombre **ya normalizado con `f_unaccent(lower())`** y **ya en el
  orden de la colación de la base**. La base ordena con la colación `en_US.utf8` de glibc,
  que ignora los espacios y trata la ñ como n acentuada; ni `localeCompare` ni `<` en el
  navegador hacen eso. Exportar el orden en vez de traducirlo es lo que hace exacta la
  equivalencia sin depender del motor de JavaScript.
- Noticias y narrativa se escriben para **todos** los municipios de las provincias con
  capa de noticias, tengan o no contenido, para que el cliente nunca pida un fichero que
  no existe. Fuera de esas provincias el cliente no pide nada: `provincias.json` le dice
  cuáles son, y la respuesta «no consultado» la compone él.
"""

from __future__ import annotations

import datetime as dt
import json
import os
from decimal import Decimal
from pathlib import Path
from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import Connection

from .provincias import PROVINCIAS

#: Dentro del contenedor es el volumen montado desde `frontend/public/datos`.
DESTINO = Path(os.environ.get("DATOS_DIR", "/data/datos"))

#: Provincias con capa de noticias (ADR 0005). Fuera de aquí no hay «cero noticias», hay
#: «no consultado». Copia de `territorio_api.constants.PROVINCIAS_NOTICIAS` hasta el corte.
PROVINCIAS_NOTICIAS: tuple[str, ...] = ("31",)

#: Tope de titulares por ficha. Mismo valor que tenía el endpoint.
NOTICIAS_LIMITE = 20


def _json_default(v: Any) -> Any:
    """Lo que FastAPI convertía solo al serializar la respuesta."""
    if isinstance(v, Decimal):
        return float(v)
    if isinstance(v, dt.date):
        return v.isoformat()
    raise TypeError(f"no serializable: {type(v).__name__}")


def escribir(destino: Path, doc: Any) -> int:
    """JSON atómico (temporal + `os.replace`), como `capas_io.escribir`."""
    destino.parent.mkdir(parents=True, exist_ok=True)
    tmp = destino.with_suffix(".tmp")
    datos = json.dumps(doc, ensure_ascii=False, separators=(",", ":"), default=_json_default)
    tmp.write_text(datos, encoding="utf-8")
    os.replace(tmp, destino)
    return len(datos.encode("utf-8"))


def _prov(cod: str) -> str:
    return PROVINCIAS.get(cod, cod)


# ── Construcción pura ────────────────────────────────────────────────────────────────


def construir_provincias(cods: list[str], con_piramide: set[str], total: int) -> dict[str, Any]:
    """`/provincias` (la lista) y `/municipios/count` (el total), en un documento."""
    return {
        "provincias": [{"cod": c, "nombre": _prov(c), "piramide": c in con_piramide} for c in cods],
        "total": total,
        "noticias": list(PROVINCIAS_NOTICIAS),
    }


def construir_noticias(filas: list[dict]) -> dict[str, Any]:
    """`/municipio/{cod}/noticias` de un municipio de una provincia con capa de noticias."""
    return {
        "consultado": True,
        "ambito": "Navarra",
        "noticias": [
            {
                "titular": f["titular"],
                "medio": f["medio"],
                "url": f["url"],
                "fecha": f["fecha"].isoformat() if f["fecha"] else None,
                "tema": f["tema"],
                "signo": f["signo"],
            }
            for f in filas
        ],
    }


def construir_narrativa(fila: dict | None) -> dict[str, Any]:
    """`/municipio/{cod}/narrativa`: solo las aceptadas por el grounding."""
    if fila is None:
        return {"disponible": False}
    return {"disponible": True, "texto": fila["texto"], "modelo": fila["modelo"]}


def construir_buscar(filas: list[dict]) -> dict[str, Any]:
    """Datos de `/buscar`. `filas` llega ya en el orden de la colación de la base.

    Cada municipio es `[cod, nombre, cod_provincia, nombre_normalizado]`; su posición en la
    lista es el tercer criterio de orden. La provincia va en un mapa aparte para no repetir
    «Valencia/València» 266 veces.
    """
    return {
        "provincias": dict(PROVINCIAS),
        "municipios": [[f["cod"], f["nombre"], f["cod_provincia"], f["norm"]] for f in filas],
    }


#: Columnas de `indice.json`, en el orden de cada fila.
COLUMNAS_INDICE = (
    "cod", "nombre", "cod_provincia",
    "c_renta", "c_paro", "c_alquiler", "c_envejecimiento", "c_servicios",
    "pob", "alquiler", "temp", "km_salud", "riesgo_prob", "cambio_pct",
)  # fmt: skip


def construir_indice(filas: list[dict]) -> dict[str, Any]:
    """Datos de `/recomendar`: una fila por municipio con índice, sin filtrar ni puntuar."""
    return {
        "provincias": dict(PROVINCIAS),
        "columnas": list(COLUMNAS_INDICE),
        "filas": [[f[c] for c in COLUMNAS_INDICE] for f in filas],
    }


# ── Lectura ──────────────────────────────────────────────────────────────────────────

_BUSCAR_SQL = """
    SELECT cod_municipio AS cod, nombre, cod_provincia, f_unaccent(lower(nombre)) AS norm
    FROM dim_municipio
    ORDER BY nombre, cod_municipio
"""
# El `cod_municipio` final rompe los empates entre homónimos (dos Cabanes, dos Sada, dos
# Rebollar…), que sin él dejaba al plan de Postgres. Misma regla que la decisión 4 del
# ADR 0008 para `/recomendar`; ver docs/evaluacion/equivalencia-datos.md.

# Copia de la consulta de `/recomendar`, sin el filtrado ni la puntuación, que pasan al
# navegador.
_INDICE_SQL = """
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
    ORDER BY d.cod_municipio
"""


def _filas(conn: Connection, sql: str, params: dict | None = None) -> list[dict]:
    return [dict(m) for m in conn.execute(text(sql), params or {}).mappings()]


def leer_resumen(conn: Connection, prov: str) -> dict[str, Any]:
    """`/resumen?prov=`. Las consultas son las del endpoint, sin tocar una coma de SQL."""
    filtro = "WHERE d.cod_provincia = :prov"
    p = {"prov": prov}
    anio_idx = "(SELECT max(anio) FROM indice_municipio)"

    def top(orden: str, extra_join: str = "", extra_where: str = "", campo: str = ""):
        sel = f", {campo}" if campo else ""
        cond = f"AND {extra_where}" if extra_where else ""
        sql = f"""
            SELECT d.cod_municipio AS cod, d.nombre {sel}
            FROM dim_municipio d {extra_join}
            {filtro} {cond}
            ORDER BY {orden}, d.cod_municipio LIMIT 6
        """  # noqa: S608 — fragmentos literales fijos, `prov` va parametrizado
        return conn.execute(text(sql), p).all()

    agg = conn.execute(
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
    ).one()
    ext_medio = conn.execute(
        text("""
            SELECT round(avg(f.pct_extranjeros)::numeric, 1) AS m
            FROM fact_municipio_anual f JOIN dim_municipio d USING (cod_municipio)
            WHERE f.anio = (SELECT max(anio) FROM fact_municipio_anual
                            WHERE pct_extranjeros IS NOT NULL)
            AND d.cod_provincia = :prov
        """),
        p,
    ).scalar_one_or_none()
    riesgo = {
        r.nivel: r.n
        for r in conn.execute(
            text(f"""
                SELECT r.nivel, count(*) AS n
                FROM riesgo_municipio r JOIN dim_municipio d USING (cod_municipio)
                {filtro} GROUP BY r.nivel
            """),  # noqa: S608
            p,
        ).all()
    }
    giros = {
        r.tipo: r.n
        for r in conn.execute(
            text(f"""
                SELECT i.tipo, count(*) AS n
                FROM inflexion_municipio i JOIN dim_municipio d USING (cod_municipio)
                {filtro} GROUP BY i.tipo
            """),  # noqa: S608
            p,
        ).all()
    }
    dist = conn.execute(
        text(f"""
            SELECT width_bucket(i.score, 0, 100, 5) AS tramo, count(*) AS n
            FROM indice_municipio i JOIN dim_municipio d USING (cod_municipio)
            WHERE i.anio = {anio_idx} AND d.cod_provincia = :prov
            GROUP BY tramo ORDER BY tramo
        """),  # noqa: S608
        p,
    ).all()
    # Mismo criterio que `veredicto.ts::cruzaCero`; ver el comentario que acompañaba a
    # esta consulta en el endpoint.
    veredictos = conn.execute(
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
    ).one()

    def fmt(rows, campo):
        return [
            {"cod": r.cod, "nombre": r.nombre, "valor": getattr(r, campo)}
            for r in rows
            if getattr(r, campo) is not None
        ][:5]

    join_i = f"JOIN indice_municipio i ON i.cod_municipio = d.cod_municipio AND i.anio = {anio_idx}"
    peor_riesgo = top(
        "r.prob DESC NULLS LAST",
        "JOIN riesgo_municipio r ON r.cod_municipio = d.cod_municipio",
        campo="r.prob AS prob",
    )
    pred = "JOIN prediccion_ml p ON p.cod_municipio = d.cod_municipio"
    return {
        "ambito": _prov(prov),
        "n_municipios": agg.n,
        "poblacion": agg.pob,
        "indice_medio": float(agg.indice_medio) if agg.indice_medio is not None else None,
        "extranjeros_medio": float(ext_medio) if ext_medio is not None else None,
        "riesgo": {k: riesgo.get(k, 0) for k in ("verde", "ambar", "rojo")},
        "giros": {
            "remonta": giros.get("remonta", 0),
            "se_hunde": giros.get("se hunde", 0) + giros.get("acelera caída", 0),
        },
        "veredictos": {
            "crece": veredictos.crece,
            "se_vacia": veredictos.se_vacia,
            "incierto": veredictos.incierto,
            "sin_datos": veredictos.sin_datos,
        },
        "distribucion_indice": [{"tramo": r.tramo, "n": r.n} for r in dist if r.tramo],
        "rankings": {
            "mejor_indice": fmt(
                top("i.score DESC NULLS LAST", join_i, campo="i.score AS score"), "score"
            ),
            "mayor_riesgo": [
                {"cod": r.cod, "nombre": r.nombre, "valor": round(r.prob * 100, 1)}
                for r in peor_riesgo
                if r.prob is not None
            ][:5],
            "mas_crecen": fmt(
                top("p.cambio_pct DESC NULLS LAST", pred, campo="p.cambio_pct AS cambio"),
                "cambio",
            ),
            "mas_caen": fmt(
                top("p.cambio_pct ASC NULLS LAST", pred, campo="p.cambio_pct AS cambio"),
                "cambio",
            ),
            "mas_divergen": fmt(
                top(
                    "g.divergencia DESC NULLS LAST",
                    "JOIN gemelo_municipio g ON g.cod_municipio = d.cod_municipio",
                    campo="g.divergencia AS divergencia",
                ),
                "divergencia",
            ),
            "remontan": fmt(
                top(
                    "inf.magnitud DESC NULLS LAST",
                    "JOIN inflexion_municipio inf ON inf.cod_municipio = d.cod_municipio",
                    "inf.tipo = 'remonta'",
                    campo="inf.anio_inflexion AS anio",
                ),
                "anio",
            ),
        },
    }


def leer_todo(conn: Connection) -> dict[str, Any]:
    """Todos los documentos, por ruta relativa a `DESTINO`. Se lee todo antes de escribir."""
    docs: dict[str, Any] = {}
    provs = [r[0] for r in conn.execute(text(
        "SELECT DISTINCT cod_provincia FROM dim_municipio ORDER BY cod_provincia"
    ))]  # fmt: skip
    con_pir = {r[0] for r in conn.execute(text(
        "SELECT DISTINCT left(cod_municipio, 2) FROM fact_piramide"
    ))}  # fmt: skip
    total = conn.execute(text("SELECT count(*) FROM dim_municipio")).scalar_one()
    docs["provincias.json"] = construir_provincias(provs, con_pir, total)

    for r in conn.execute(text("SELECT cod_municipio, doc FROM ficha_municipio")):
        docs[f"ficha/{r.cod_municipio}.json"] = r.doc

    for prov in provs:
        docs[f"resumen/{prov}.json"] = leer_resumen(conn, prov)

    cods_noticias = [
        r[0]
        for r in conn.execute(
            text("SELECT cod_municipio FROM dim_municipio WHERE cod_provincia = ANY(:p)"),
            {"p": list(PROVINCIAS_NOTICIAS)},
        )
    ]
    narrativas = {
        f["cod_municipio"]: f
        for f in _filas(
            conn,
            "SELECT cod_municipio, texto, modelo FROM narrativa_municipio WHERE aceptado",
        )
    }
    for cod in cods_noticias:
        # La misma consulta que el endpoint, municipio a municipio. `url_sha1` desempata los
        # titulares del mismo día, que con LIMIT dejaban al plan decidir cuáles entraban.
        filas = _filas(
            conn,
            """
            SELECT titular, medio, url, fecha, tema, signo
            FROM noticia_municipio
            WHERE cod_municipio = :cod AND pertenece
            ORDER BY fecha DESC NULLS LAST, url_sha1
            LIMIT :limit
            """,
            {"cod": cod, "limit": NOTICIAS_LIMITE},
        )
        docs[f"noticias/{cod}.json"] = construir_noticias(filas)
        docs[f"narrativa/{cod}.json"] = construir_narrativa(narrativas.get(cod))

    docs["buscar.json"] = construir_buscar(_filas(conn, _BUSCAR_SQL))
    docs["indice.json"] = construir_indice(_filas(conn, _INDICE_SQL))
    return docs


def load_datos(destino: Path | None = None) -> dict[str, int | float]:
    """Escribe todos los ficheros. Mismo contrato que `capas_io.load_capas`.

    Se lee todo antes de escribir nada: un fallo de base a mitad no deja en disco una
    mezcla de fichas nuevas y viejas. Y se borran los huérfanos, porque la comprobación
    `datos_completos` vigila presencia, nunca ausencia: el fichero de un municipio
    desaparecido por fusión se serviría para siempre.
    """
    from .db import engine

    raiz = destino or DESTINO
    with engine.connect() as conn:
        docs = leer_todo(conn)

    bytes_escritos = sum(escribir(raiz / ruta, doc) for ruta, doc in docs.items())
    esperados = {raiz / ruta for ruta in docs}
    huerfanos = [f for f in raiz.rglob("*.json") if f not in esperados]
    for f in huerfanos:
        f.unlink()

    return {
        "ficheros": len(docs),
        "fichas": sum(1 for r in docs if r.startswith("ficha/")),
        "huerfanos_borrados": len(huerfanos),
        "mb": round(bytes_escritos / 1_000_000, 1),
    }
