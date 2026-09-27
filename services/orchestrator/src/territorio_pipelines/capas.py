"""Registro declarativo de las capas del mapa. Spec: docs/adr/0007-capas-como-ficheros.md.

Vivía en la API, que generaba un endpoint por capa. Desde el ADR 0007 las capas son
ficheros estáticos que produce el pipeline, así que el registro vive donde se usa. Es el
mismo `dataclass` y el mismo SQL; lo único que cambia es que `ruta` pasa a `nombre` —ya no
hay rutas— y que `sql()` pasa a `sql_valores()`, sin geometría y sin filtro de provincia.

`lisa` era una ruta con un parámetro `variable`; aquí son dos capas, `lisa-crecimiento` y
`lisa-renta`, para no arrastrar una dimensión que solo usa ella.

Este registro es el **espejo servidor** de `frontend/src/escalas.ts`: si añades una capa
aquí, el frontend la consume añadiendo su entrada allí.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field

#: La ÚNICA consulta que toca geometría. La tolerancia de 0.001 grados es lo que hace que
#: un coroplético provincial viaje en un tamaño razonable; viene tal cual de la API.
GEOM_SQL = """
    SELECT cod_municipio, nombre, cod_provincia,
           ST_AsGeoJSON(ST_SimplifyPreserveTopology(geom_4326, 0.001))::json AS geom
    FROM dim_municipio
    ORDER BY cod_municipio
"""


@dataclass(frozen=True)
class Anio:
    """De dónde sale el año de la capa y si el cliente puede elegirlo.

    `columna` restringe el `max(anio)` a las filas donde esa columna tiene dato: el
    último año del padrón no tiene por qué ser el último con renta publicada.
    """

    tabla: str
    columna: str | None = None
    parametro: bool = False

    def sql(self) -> str:
        filtro = f" WHERE {self.columna} IS NOT NULL" if self.columna else ""
        return f"SELECT max(anio) FROM {self.tabla}{filtro}"  # noqa: S608 — literales fijos


@dataclass(frozen=True)
class Capa:
    """Una capa coroplética: de dónde sale el dato y qué campos expone."""

    nombre: str
    resumen: str
    #: (expresión SQL, nombre de la propiedad en el GeoJSON)
    campos: tuple[tuple[str, str], ...]
    tabla: str | None = None
    alias: str = "x"
    #: el LEFT JOIN principal filtra además por `:anio` (tablas con grano municipio×año)
    join_por_anio: bool = False
    #: JOINs adicionales, escritos tal cual (p. ej. servicios necesita la población)
    joins_extra: tuple[str, ...] = field(default_factory=tuple)
    anio: Anio | None = None

    def sql_valores(self) -> str:
        """Valores de esta capa para TODOS los municipios.

        Sin geometría y sin filtro de provincia: se lanza una vez y se parte por provincia
        en Python. Filtrar aquí serían 54 consultas por capa y año en vez de una, y
        arrastrar la geometría pagaría la simplificación 23 veces.
        """
        seleccion = ", ".join(f"{expr} AS {prop}" for expr, prop in self.campos)
        joins = []
        if self.tabla:
            cond = f"{self.alias}.cod_municipio = d.cod_municipio"
            if self.join_por_anio:
                cond += f" AND {self.alias}.anio = :anio"
            joins.append(f"LEFT JOIN {self.tabla} {self.alias} ON {cond}")
        joins.extend(self.joins_extra)
        return f"""
            SELECT d.cod_municipio, {seleccion}
            FROM dim_municipio d
            {" ".join(joins)}
            ORDER BY d.cod_municipio
        """  # noqa: S608 — todos los fragmentos son literales del registro


_FMA = Anio("fact_municipio_anual")

CAPAS: tuple[Capa, ...] = (
    Capa(
        nombre="coropleta",
        resumen="Población y densidad por municipio para un año.",
        tabla="fact_municipio_anual",
        alias="f",
        join_por_anio=True,
        # `poblacion_total` no estaba declarada en el registro de la API, pero
        # `/poblacion/anios` sí la filtraba. Sin ella, max(anio) da 2026 —el año que llegó
        # con paro del SEPE y sin Padrón— y el mapa abriría en blanco.
        anio=Anio("fact_municipio_anual", "poblacion_total", parametro=True),
        campos=(
            ("f.poblacion_total", "poblacion_total"),
            ("round(f.poblacion_total / NULLIF(d.superficie_km2, 0))::int", "densidad"),
        ),
    ),
    Capa(
        nombre="renta",
        resumen="Renta neta media por persona (€/año) por municipio (INE ADRH).",
        tabla="fact_municipio_anual",
        alias="f",
        join_por_anio=True,
        anio=Anio("fact_municipio_anual", "renta_neta_media_persona", parametro=True),
        campos=(("round(f.renta_neta_media_persona)::int", "renta"),),
    ),
    Capa(
        nombre="alquiler",
        resumen="Alquiler de referencia (€/m² al mes) por municipio (SERPAVI).",
        tabla="fact_municipio_anual",
        alias="f",
        join_por_anio=True,
        anio=Anio("fact_municipio_anual", "alquiler_eur_m2", parametro=True),
        campos=(("f.alquiler_eur_m2", "alquiler"),),
    ),
    Capa(
        nombre="paro",
        resumen="Paro registrado: media anual y tasa por mil habitantes.",
        tabla="fact_municipio_anual",
        alias="f",
        join_por_anio=True,
        anio=Anio("fact_municipio_anual", "paro_media_anual", parametro=True),
        campos=(
            ("f.paro_media_anual", "paro_media_anual"),
            (
                "round(f.paro_media_anual::numeric / NULLIF(f.poblacion_total, 0) * 1000)::int",
                "paro_1000",
            ),
        ),
    ),
    Capa(
        nombre="extranjeros",
        resumen="Población de nacionalidad extranjera y su porcentaje (INE 33571).",
        tabla="fact_municipio_anual",
        alias="f",
        join_por_anio=True,
        anio=Anio("fact_municipio_anual", "pct_extranjeros", parametro=True),
        campos=(
            ("f.pct_extranjeros", "pct_extranjeros"),
            ("f.poblacion_extranjera", "poblacion_extranjera"),
        ),
    ),
    Capa(
        nombre="servicios",
        resumen="Servicios OSM per cápita por municipio (‰ hab).",
        tabla="municipio_servicios",
        alias="s",
        anio=Anio("fact_municipio_anual", "poblacion_total"),
        joins_extra=(
            "LEFT JOIN fact_municipio_anual f "
            "ON f.cod_municipio = d.cod_municipio AND f.anio = :anio",
        ),
        campos=(
            ("s.n_salud", "n_salud"),
            ("s.n_educacion", "n_educacion"),
            ("s.n_comercio", "n_comercio"),
            ("s.n_total", "n_total"),
            (
                "CASE WHEN f.poblacion_total > 0 "
                "THEN round((s.n_total::numeric / f.poblacion_total * 1000), 2)::float8 "
                "ELSE NULL END",
                "serv_1000",
            ),
        ),
    ),
    Capa(
        nombre="fibra",
        resumen="Cobertura de banda ancha: % de hogares con fibra (FTTH), ≥100 Mbps y 5G.",
        tabla="municipio_conectividad",
        alias="c",
        campos=(
            ("c.pct_fibra", "pct_fibra"),
            ("c.pct_100mbps", "pct_100mbps"),
            ("c.pct_5g", "pct_5g"),
        ),
    ),
    Capa(
        nombre="aire",
        resumen="Calidad del aire (EEA interpolado): PM2.5, NO2, PM10 y O3 en µg/m³.",
        tabla="municipio_aire",
        alias="a",
        campos=(("a.pm25", "pm25"), ("a.no2", "no2"), ("a.pm10", "pm10"), ("a.o3", "o3")),
    ),
    Capa(
        nombre="aislamiento",
        resumen="Distancia por carretera a sanidad, educación y capital de provincia (km).",
        tabla="municipio_aislamiento",
        alias="a",
        campos=(
            ("a.km_salud", "km_salud"),
            ("a.km_educacion", "km_educacion"),
            ("a.km_capital", "km_capital"),
        ),
    ),
    Capa(
        nombre="clima",
        resumen="Clima por municipio: temperaturas, precipitación, días despejados y humedad.",
        tabla="fact_municipio_anual",
        alias="f",
        join_por_anio=True,
        anio=Anio("fact_municipio_anual", "temp_media_anual"),
        campos=(
            ("f.temp_media_anual", "temp"),
            ("f.precip_anual_mm", "precip"),
            ("f.temp_max_media", "temp_max_media"),
            ("f.temp_min_media", "temp_min_media"),
            ("f.temp_min_abs", "temp_min_abs"),
            ("f.dias_despejados", "dias_despejados"),
            ("f.humedad_media", "humedad_media"),
        ),
    ),
    Capa(
        nombre="indice",
        resumen='Índice "¿dónde vivir?" (0-100) y percentiles por componente.',
        tabla="indice_municipio",
        alias="i",
        join_por_anio=True,
        anio=Anio("indice_municipio"),
        campos=(
            ("i.score", "score"),
            ("i.c_renta", "c_renta"),
            ("i.c_paro", "c_paro"),
            ("i.c_alquiler", "c_alquiler"),
            ("i.c_envejecimiento", "c_envejecimiento"),
            ("i.c_servicios", "c_servicios"),
        ),
    ),
    Capa(
        nombre="arquetipos",
        resumen="Arquetipo (clúster) de cada municipio y su etiqueta.",
        tabla="arquetipo_municipio",
        alias="a",
        campos=(("a.cluster", "cluster"), ("a.etiqueta", "etiqueta")),
    ),
    Capa(
        nombre="rendimiento",
        resumen="Residuo out-of-sample: municipios que van por encima o por debajo de lo predicho.",
        tabla="rendimiento_municipio",
        alias="r",
        campos=(("r.residuo", "residuo"), ("r.z", "z"), ("r.clasificacion", "clasificacion")),
    ),
    Capa(
        nombre="inflexion",
        resumen="Punto de inflexión de la serie de población: el año en que cambió la tendencia.",
        tabla="inflexion_municipio",
        alias="i",
        campos=(
            ("i.anio_inflexion", "anio_inflexion"),
            ("i.pend_antes", "pend_antes"),
            ("i.pend_despues", "pend_despues"),
            ("i.tipo", "tipo"),
            ("i.magnitud", "magnitud"),
        ),
    ),
    Capa(
        nombre="demografia",
        resumen="Descomposición del cambio de población: saldo vegetativo frente a migratorio.",
        tabla="demografia_municipio",
        alias="x",
        campos=(
            ("x.saldo_vegetativo", "saldo_vegetativo"),
            ("x.saldo_migratorio", "saldo_migratorio"),
            ("x.cambio_total", "cambio_total"),
            ("x.dominante", "dominante"),
            ("x.tipo", "tipo"),
        ),
    ),
    Capa(
        nombre="prediccion",
        resumen="Predicción ML del cambio de población a 5 años, con banda de incertidumbre.",
        tabla="prediccion_ml",
        alias="p",
        campos=(
            ("p.cambio_pct", "cambio_pct"),
            ("p.cambio_inf", "cambio_inf"),
            ("p.cambio_sup", "cambio_sup"),
            ("p.pob_base", "pob_base"),
            ("p.pob_proyectada", "pob_proyectada"),
            ("p.anio_horizonte", "anio_horizonte"),
            ("p.drivers", "drivers"),
        ),
    ),
    Capa(
        nombre="riesgo",
        resumen="Semáforo de despoblación: probabilidad calibrada de perder >10% en 5 años.",
        tabla="riesgo_municipio",
        alias="r",
        campos=(
            # La probabilidad se guarda en 0-1 y se sirve en porcentaje.
            ("round((r.prob * 100)::numeric, 1)::float8", "prob"),
            ("r.nivel", "nivel"),
        ),
    ),
    Capa(
        nombre="futuro",
        resumen="Proyección demográfica v1 (tendencia log-lineal).",
        tabla="proyeccion_municipio",
        alias="p",
        campos=(
            ("p.cambio_pct", "cambio_pct"),
            ("p.trayectoria", "trayectoria"),
            ("p.pob_base", "pob_base"),
            ("p.pob_proyectada", "pob_proyectada"),
            ("p.anio_horizonte", "anio_horizonte"),
        ),
    ),
    Capa(
        nombre="futuro-cohorte",
        resumen="Proyección demográfica v2 (cohorte-componente, Hamilton-Perry).",
        tabla="proyeccion_cohorte",
        alias="p",
        campos=(
            ("p.cambio_pct", "cambio_pct"),
            ("p.trayectoria", "trayectoria"),
            ("p.pob_base", "pob_base"),
            ("p.pob_proyectada", "pob_proyectada"),
            ("p.anio_horizonte", "anio_horizonte"),
        ),
    ),
)


@dataclass(frozen=True)
class CapaEnvejecimiento(Capa):
    """Fuera del registro en la API: agrega `fact_piramide` con una CTE propia."""

    def sql_valores(self) -> str:
        return """
            WITH agg AS (
                SELECT cod_municipio,
                       sum(poblacion) FILTER (WHERE edad_min < 15) AS pob_0_14,
                       sum(poblacion) FILTER (WHERE edad_min >= 65) AS pob_65_mas
                FROM fact_piramide WHERE anio = :anio GROUP BY cod_municipio
            )
            SELECT d.cod_municipio,
                   round(a.pob_65_mas::numeric / NULLIF(a.pob_0_14, 0) * 100)::int AS indice
            FROM dim_municipio d
            LEFT JOIN agg a ON a.cod_municipio = d.cod_municipio
            ORDER BY d.cod_municipio
        """


@dataclass(frozen=True)
class CapaLisa(Capa):
    """LISA filtra por variable. Era un parámetro de ruta; aquí son dos capas."""

    variable: str = "crecimiento"

    def sql_valores(self) -> str:
        return f"""
            SELECT d.cod_municipio, l.valor, l.categoria, l.p
            FROM dim_municipio d
            LEFT JOIN lisa_municipio l
                   ON l.cod_municipio = d.cod_municipio AND l.variable = '{self.variable}'
            ORDER BY d.cod_municipio
        """  # noqa: S608 — `variable` sale del registro, no de entrada de usuario


CAPAS = (
    *CAPAS,
    CapaEnvejecimiento(
        nombre="envejecimiento",
        resumen="Índice de envejecimiento (65+ / 0-14 × 100).",
        campos=(("a.indice", "indice"),),
        anio=Anio("fact_piramide", parametro=True),
    ),
    *(
        CapaLisa(
            nombre=f"lisa-{v}",
            resumen=f"Hot spots LISA (Moran local) de {v}.",
            campos=(("l.valor", "valor"), ("l.categoria", "categoria"), ("l.p", "p")),
            variable=v,
        )
        for v in ("crecimiento", "renta")
    ),
)

assert len({c.nombre for c in CAPAS}) == len(CAPAS), "hay nombres duplicados en CAPAS"

CAPAS_POR_NOMBRE: dict[str, Capa] = {c.nombre: c for c in CAPAS}


# ─────────────────────────────────────────────────────────────────────────────
# Ensamblado. Funciones puras: reciben filas, devuelven diccionarios, no tocan la base.
# ─────────────────────────────────────────────────────────────────────────────


def construir_geometria(filas: Iterable[dict]) -> dict[str, dict]:
    """Código de provincia → fichero de geometría, ordenado por `cod_municipio`.

    El orden no es cosmético: es el que el endpoint producía con su `ORDER BY` y el que
    Leaflet usa para apilar los polígonos. Dos ficheros con los mismos municipios en
    distinto orden no son equivalentes.
    """
    por_prov: dict[str, list[dict]] = {}
    for f in sorted(filas, key=lambda r: r["cod_municipio"]):
        por_prov.setdefault(f["cod_provincia"], []).append(
            {"cod": f["cod_municipio"], "nombre": f["nombre"], "geometry": f["geom"]}
        )
    return {prov: {"prov": prov, "municipios": ms} for prov, ms in por_prov.items()}


def construir_valores(capa: Capa, por_anio: dict[int | None, list[dict]]) -> dict[str, dict]:
    """Código de provincia → fichero de valores de esta capa.

    `por_anio` trae una sola clave `None` para las capas sin año. El discriminante en el
    fichero es `anios: null`, no una clave mágica.

    Los valores van como listas y no como objetos porque `props` ya da el orden una vez:
    con objetos, el nombre de cada campo se repetiría por municipio y año, y en `coropleta`
    de una provincia grande son 272 × 11 repeticiones.
    """
    props = [prop for _, prop in capa.campos]
    con_anio = capa.anio is not None
    por_prov: dict[str, dict] = {}
    for anio, filas in por_anio.items():
        for f in filas:
            prov = f["cod_municipio"][:2]
            fichero = por_prov.setdefault(
                prov,
                {
                    "capa": capa.nombre,
                    "prov": prov,
                    "props": props,
                    # `anios` no basta para decidir si hay selector: tres capas tienen un
                    # año que elegía el servidor, y una lista de uno no es una elección.
                    "elige_anio": con_anio and capa.anio is not None and capa.anio.parametro,
                    "anios": [] if con_anio else None,
                    "valores": {},
                },
            )
            destino = (
                fichero["valores"].setdefault(str(anio), {}) if con_anio else fichero["valores"]
            )
            destino[f["cod_municipio"]] = [f[p] for p in props]
    if con_anio:
        for fichero in por_prov.values():
            fichero["anios"] = sorted((int(a) for a in fichero["valores"]), reverse=True)
    return por_prov


def reconstruir(geom: dict, valores: dict, anio: int | None) -> dict:
    """El `FeatureCollection` tal como lo devolvía el endpoint. Espejo de `_coleccion`.

    Tiene dos consumidores: el test de equivalencia, que la compara contra el endpoint en
    vivo, y `frontend/src/capas.ts`, que hace lo mismo en TypeScript. **Si las dos versiones
    divergen, el mapa enseñará algo que ningún test vio.**
    """
    props = valores["props"]
    if valores["anios"] is not None:
        if str(anio) not in valores["valores"]:
            raise KeyError(f"{valores['capa']}/{valores['prov']}: no hay datos del año {anio}")
        tabla = valores["valores"][str(anio)]
    else:
        tabla = valores["valores"]
    fc: dict = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "properties": {
                    "cod_municipio": m["cod"],
                    "nombre": m["nombre"],
                    **dict(zip(props, tabla.get(m["cod"], [None] * len(props)), strict=True)),
                },
                "geometry": m["geometry"],
            }
            for m in geom["municipios"]
        ],
    }
    if valores["anios"] is not None:
        fc["properties"] = {"anio": anio}
    elif valores["capa"].startswith("lisa-"):
        fc["properties"] = {"variable": valores["capa"].removeprefix("lisa-")}
    return fc


def reconstruir_municipios(geom: dict) -> dict:
    """La capa base: solo geometría y nombre. Espejo de `municipios_geojson`.

    No pasa por `reconstruir` porque no tiene fichero de valores: `municipios.geojson` ya
    era exactamente el contenido del fichero de geometría.
    """
    return {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "properties": {"cod_municipio": m["cod"], "nombre": m["nombre"]},
                "geometry": m["geometry"],
            }
            for m in geom["municipios"]
        ],
    }
