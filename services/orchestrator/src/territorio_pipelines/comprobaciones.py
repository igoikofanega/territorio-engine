"""Comprobaciones de calidad sobre la matriz, como `asset_check` de Dagster.

Por qué existe esto: quince fuentes hacen UPSERT sobre la misma tabla, cada una con sus
columnas, y hasta ahora **nada verificaba el resultado**. Un adaptador que perdiera los
ceros a la izquierda del código INE, o que duplicase la clave, o que cargara media España,
se materializaba en verde y el fallo aparecía semanas después en un mapa raro.

Las comprobaciones son deliberadamente tontas y baratas: cuentan filas y comparan con lo
que la propia base de datos ya sabe. No sustituyen a los tests —que corren sin base de
datos— sino que vigilan **los datos**, que es lo que los tests no pueden ver.

Se ejecutan solas tras materializar su asset, y a mano con:

    make comprobar
"""

from __future__ import annotations

from dagster import AssetCheckResult, AssetCheckSeverity, asset_check
from sqlalchemy import text
from sqlalchemy.engine import Engine

from .assets import capas, datos, dim_municipio, ficha, padron

#: Municipios de España según el IGN, que es la fuente de `dim_municipio`. La cifra se
#: mueve poco (fusiones muy ocasionales), así que una desviación grande delata una carga
#: parcial, no un cambio real. Ojo: no coincide con los municipios que tienen población
#: (8.131), porque el Padrón no cubre a todos.
MUNICIPIOS_ESPERADOS = 8217
TOLERANCIA_MUNICIPIOS = 0.02

#: Nadie vive en un municipio de 0 habitantes y ninguno pasa de Madrid.
POBLACION_MAX = 4_000_000


def _uno(engine: Engine, sql: str) -> int:
    with engine.connect() as conn:
        return int(conn.execute(text(sql)).scalar_one())


def _valores(engine: Engine, sql: str) -> list:
    with engine.connect() as conn:
        return [r[0] for r in conn.execute(text(sql))]


def _anio_max_de_capa(raiz, provs, nombre: str) -> int:
    """El año más alto de UNA capa en sus ficheros, sobre todas las provincias.

    Por capa y no el máximo global: el máximo global lo aporta la capa más adelantada
    —hoy `paro`, que llega a 2026— y taparía que el padrón cargase un año nuevo sin
    regenerar, porque el fichero de paro no habría cambiado.
    """
    import json

    mayor = 0
    for p in provs:
        f = raiz / "valores" / p / f"{nombre}.json"
        if not f.is_file():
            continue
        anios = json.loads(f.read_text(encoding="utf-8")).get("anios")
        if anios:
            mayor = max(mayor, max(anios))
    return mayor


@asset_check(asset=dim_municipio, blocking=True)
def codigos_de_municipio_bien_formados() -> AssetCheckResult:
    """`cod_municipio` es texto de 5 dígitos: los ceros a la izquierda importan.

    Es la invariante más fácil de romper de todo el proyecto. Basta con que un adaptador
    lea el código como entero —y media docena de fuentes lo publican así— para que las
    provincias 01 a 09 pierdan el cero: Vitoria-Gasteiz deja de ser "01059" y pasa a
    "1059", que no casa con nada. Los municipios de las otras 43 provincias sobreviven,
    así que el fallo se ve como huecos en el norte y en Andalucía occidental, no como un
    error.
    """
    from .db import engine

    malos = _uno(
        engine,
        "SELECT count(*) FROM dim_municipio WHERE cod_municipio !~ '^[0-9]{5}$'",
    )
    return AssetCheckResult(
        passed=malos == 0,
        severity=AssetCheckSeverity.ERROR,
        metadata={"codigos_mal_formados": malos},
        description=(
            "todos los códigos son 5 dígitos"
            if malos == 0
            else f"{malos} códigos no son texto de 5 dígitos"
        ),
    )


@asset_check(asset=dim_municipio)
def el_censo_de_municipios_esta_completo() -> AssetCheckResult:
    """El número de municipios cargados se parece al de España.

    Aviso y no error: una fusión municipal real mueve la cifra, y en ese caso lo correcto
    es actualizar la constante, no bloquear la carga.
    """
    from .db import engine

    n = _uno(engine, "SELECT count(*) FROM dim_municipio")
    desvio = abs(n - MUNICIPIOS_ESPERADOS) / MUNICIPIOS_ESPERADOS
    return AssetCheckResult(
        passed=desvio <= TOLERANCIA_MUNICIPIOS,
        severity=AssetCheckSeverity.WARN,
        metadata={"municipios": n, "esperados": MUNICIPIOS_ESPERADOS, "desvio": round(desvio, 4)},
        description=f"{n} municipios cargados (esperados ~{MUNICIPIOS_ESPERADOS})",
    )


@asset_check(asset=padron, blocking=True)
def la_clave_de_la_matriz_es_unica() -> AssetCheckResult:
    """`(cod_municipio, anio)` no se repite.

    La matriz se construye por acumulación de UPSERTs, así que un duplicado significa que
    algún loader está insertando en vez de actualizar y que las capas están sumando dos
    veces el mismo municipio.
    """
    from .db import engine

    dups = _uno(
        engine,
        "SELECT count(*) FROM (SELECT cod_municipio, anio FROM fact_municipio_anual "
        "GROUP BY cod_municipio, anio HAVING count(*) > 1) d",
    )
    return AssetCheckResult(
        passed=dups == 0,
        severity=AssetCheckSeverity.ERROR,
        metadata={"claves_duplicadas": dups},
        description="clave única" if dups == 0 else f"{dups} claves duplicadas",
    )


@asset_check(asset=padron, blocking=True)
def la_poblacion_es_plausible() -> AssetCheckResult:
    """Sin poblaciones negativas ni imposibles.

    Un valor negativo o absurdo casi siempre significa que se ha leído la columna
    equivocada de un CSV, no que haya pasado algo en el municipio.
    """
    from .db import engine

    malos = _uno(
        engine,
        "SELECT count(*) FROM fact_municipio_anual WHERE poblacion_total IS NOT NULL "
        f"AND (poblacion_total < 0 OR poblacion_total > {POBLACION_MAX})",
    )
    return AssetCheckResult(
        passed=malos == 0,
        severity=AssetCheckSeverity.ERROR,
        metadata={"valores_implausibles": malos, "maximo_admitido": POBLACION_MAX},
        description="población dentro de rango" if malos == 0 else f"{malos} valores imposibles",
    )


@asset_check(asset=padron)
def ningun_anio_pierde_cobertura() -> AssetCheckResult:
    """Ningún año con población tiene mucha menos que el año mejor cubierto.

    Detecta la carga a medias: si el Padrón de un año entra sólo para media España, la
    serie se rompe en silencio y los modelos entrenan con un año mutilado sin avisar.
    Es la versión "por año" de la trampa que `calendario.py` resuelve por columna.
    """
    from .db import engine

    with engine.connect() as conn:
        filas = conn.execute(
            text(
                "SELECT anio, count(poblacion_total) AS n FROM fact_municipio_anual "
                "GROUP BY anio HAVING count(poblacion_total) > 0 ORDER BY anio"
            )
        ).all()
    if not filas:
        return AssetCheckResult(
            passed=False,
            severity=AssetCheckSeverity.ERROR,
            description="ningún año tiene datos de población",
        )
    mejor = max(r.n for r in filas)
    flojos = {str(r.anio): r.n for r in filas if r.n < mejor * 0.5}
    return AssetCheckResult(
        passed=not flojos,
        severity=AssetCheckSeverity.WARN,
        metadata={"mejor_cobertura": mejor, "anios_a_medias": str(flojos)},
        description=(
            f"{len(filas)} años con cobertura homogénea"
            if not flojos
            else f"años cargados a medias: {flojos}"
        ),
    )


@asset_check(asset=ficha, blocking=True)
def ficha_completa() -> AssetCheckResult:
    """Todos los municipios tienen ficha, y la ficha no se ha quedado atrás de la matriz.

    La ficha no tiene ruta de respaldo (ADR 0006): un municipio sin ficha acaba siendo un
    fichero que falta en la aplicación (ADR 0008), no una consulta más lenta. Esta
    comprobación es lo que convierte ese hueco en un fallo del pipeline, donde se ve.

    La segunda mitad vigila lo contrario, que es más difícil de notar: una ficha que existe
    pero está vieja. Si alguien recarga el padrón con un año nuevo y se olvida de
    `make ficha`, las 8.217 fichas siguen ahí y se sirve indefinidamente la serie del
    año anterior, con el índice y la predicción ya recalculados en la base pero no en el
    documento. Contar fichas no lo vería.

    El detector es el último año: si la matriz tiene un año que ninguna ficha menciona, la
    materialización se quedó atrás. No cubre toda forma de rancidez —una corrección sobre un
    año ya presente no mueve el máximo— pero sí la que ocurre en la práctica, que es
    recargar y olvidarse.
    """
    from .db import engine

    sin_ficha = _uno(
        engine,
        """
        SELECT count(*) FROM dim_municipio d
        WHERE NOT EXISTS (
            SELECT 1 FROM ficha_municipio f WHERE f.cod_municipio = d.cod_municipio
        )
        """,
    )
    anio_matriz = _uno(engine, "SELECT coalesce(max(anio), 0) FROM fact_municipio_anual")
    anio_ficha = _uno(
        engine,
        """
        SELECT coalesce(max((e->>'anio')::int), 0)
        FROM ficha_municipio, jsonb_array_elements(doc->'serie') e
        """,
    )
    rancia = anio_ficha < anio_matriz

    if sin_ficha:
        descripcion = f"{sin_ficha} municipios sin ficha materializada"
    elif rancia:
        descripcion = (
            f"fichas rancias: la matriz llega a {anio_matriz} y la ficha se queda en "
            f"{anio_ficha}. Falta un `make ficha`."
        )
    else:
        descripcion = f"8.217 fichas al día (último año {anio_ficha})"

    return AssetCheckResult(
        passed=sin_ficha == 0 and not rancia,
        severity=AssetCheckSeverity.ERROR,
        description=descripcion,
        metadata={"sin_ficha": sin_ficha, "anio_matriz": anio_matriz, "anio_ficha": anio_ficha},
    )


@asset_check(asset=capas, blocking=True)
def capas_completas() -> AssetCheckResult:
    """Están los ficheros de todas las provincias y no se han quedado atrás de la matriz.

    Misma lógica que `ficha_completa`: contar no basta. Si se recarga el padrón con un año
    nuevo y se olvida `make capas`, los 1.188 ficheros siguen ahí y el mapa serviría
    indefinidamente el año anterior, sin que nada falle.
    """
    from .capas import CAPAS
    from .capas_io import DESTINO
    from .db import engine

    provs = _valores(engine, "SELECT DISTINCT cod_provincia FROM dim_municipio")
    faltan_geom = [p for p in provs if not (DESTINO / "geometria" / f"{p}.json").is_file()]
    faltan_val = [
        f"{p}/{c.nombre}"
        for p in provs
        for c in CAPAS
        if not (DESTINO / "valores" / p / f"{c.nombre}.json").is_file()
    ]
    # Frescura CAPA A CAPA. Comparar el máximo global contra el de la matriz no sirve: hoy
    # el 2026 de la matriz lo aporta `paro`, así que cargar el padrón de 2026 y olvidar
    # `make capas` pasaría la comprobación mientras el mapa de población sirve 2025.
    rancias = []
    for capa in CAPAS:
        if capa.anio is None or not capa.anio.parametro:
            continue
        filtro = f" WHERE {capa.anio.columna} IS NOT NULL" if capa.anio.columna else ""
        sql = f"SELECT coalesce(max(anio), 0) FROM {capa.anio.tabla}{filtro}"  # noqa: S608
        en_bd = _uno(engine, sql)
        en_fichero = _anio_max_de_capa(DESTINO, provs, capa.nombre)
        if en_fichero < en_bd:
            rancias.append(f"{capa.nombre} ({en_fichero} < {en_bd})")

    problemas = []
    if faltan_geom:
        problemas.append(f"{len(faltan_geom)} provincias sin geometría")
    if faltan_val:
        problemas.append(f"{len(faltan_val)} ficheros de valores ausentes")
    if rancias:
        problemas.append(f"capas rancias, falta un `make capas`: {', '.join(rancias)}")

    return AssetCheckResult(
        passed=not problemas,
        severity=AssetCheckSeverity.ERROR,
        description="; ".join(problemas) or f"{len(provs)} provincias al día, {len(CAPAS)} capas",
        metadata={"provincias": len(provs), "capas": len(CAPAS), "rancias": len(rancias)},
    )


@asset_check(asset=datos, blocking=True)
def datos_completos() -> AssetCheckResult:
    """Están todos los ficheros que sustituyen a la API, y no se han quedado atrás.

    Desde el ADR 0008 no hay API a la que caer: una ficha que falta es una pantalla rota.
    La frescura se mira como en `ficha_completa`, pero sobre los ficheros: si se rehace la
    ficha con un año nuevo y se olvida `make datos`, la tabla está al día y lo servido no.
    """
    import json

    from .datos import DESTINO, PROVINCIAS_NOTICIAS
    from .db import engine

    cods = _valores(engine, "SELECT cod_municipio FROM dim_municipio")
    provs = _valores(engine, "SELECT DISTINCT cod_provincia FROM dim_municipio")
    de_noticias = [c for c in cods if c[:2] in PROVINCIAS_NOTICIAS]

    faltan = [
        r
        for r in (
            ["provincias.json", "buscar.json", "indice.json"]
            + [f"ficha/{c}.json" for c in cods]
            + [f"resumen/{p}.json" for p in provs]
            + [f"noticias/{c}.json" for c in de_noticias]
            + [f"narrativa/{c}.json" for c in de_noticias]
        )
        if not (DESTINO / r).is_file()
    ]

    anio_tabla = _uno(
        engine,
        """
        SELECT coalesce(max((e->>'anio')::int), 0)
        FROM ficha_municipio, jsonb_array_elements(doc->'serie') e
        """,
    )
    anio_ficheros = 0
    for c in cods:
        ruta = DESTINO / "ficha" / f"{c}.json"
        if ruta.is_file():
            serie = json.loads(ruta.read_text(encoding="utf-8")).get("serie") or []
            anio_ficheros = max([anio_ficheros, *(e["anio"] for e in serie)])
    rancios = anio_ficheros < anio_tabla

    problemas = []
    if faltan:
        problemas.append(f"{len(faltan)} ficheros ausentes (p. ej. {faltan[0]})")
    if rancios:
        problemas.append(
            f"ficheros rancios: la ficha llega a {anio_tabla} y lo servido a "
            f"{anio_ficheros}. Falta un `make datos`."
        )
    return AssetCheckResult(
        passed=not problemas,
        severity=AssetCheckSeverity.ERROR,
        description="; ".join(problemas) or f"{len(cods)} fichas y {len(provs)} resúmenes al día",
        metadata={
            "ausentes": len(faltan),
            "anio_tabla": anio_tabla,
            "anio_ficheros": anio_ficheros,
        },
    )


COMPROBACIONES = [
    codigos_de_municipio_bien_formados,
    el_censo_de_municipios_esta_completo,
    la_clave_de_la_matriz_es_unica,
    la_poblacion_es_plausible,
    ningun_anio_pierde_cobertura,
    ficha_completa,
    capas_completas,
    datos_completos,
]
