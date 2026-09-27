# Equivalencia de las capas como ficheros

- **Fecha:** 2026-09-27
- **Criterio:** [ADR 0007](../adr/0007-capas-como-ficheros.md), decisión 5
- **Combinaciones comparadas:** 4.050 de 4.050 (exhaustivo, no muestreado)
- **Resultado:** **idénticas — 0 diferencias**
- **Duración:** 5 min 53 s
- **No reproducible:** los endpoints y su espejo se borraron en el commit del corte. El
  test tal como corrió queda en el commit de esta tarea; este informe es la evidencia.

El `FeatureCollection` reconstruido desde los ficheros —geometría de la provincia más
valores de la capa, unidos por `cod_municipio`— es idéntico al que devolvían los 22
endpoints `.geojson`, para todas las combinaciones de capa, provincia y año, más la capa
base `municipios`. Igualdad exacta, normalizando solo el orden de las claves.

**Con esto queda autorizado el corte** (ADR 0007, decisión 3): borrar `capas.py`,
`routers/capas.py` y los seis endpoints `/…/anios`.

## Diferencias encontradas

Ninguna.

## Contraste con la predicción registrada

El ADR 0007 predijo, antes de ejecutar nada, que **la igualdad fallaría por el orden de los
`features`**, y dejó escrito que si ocurría la corrección sería ordenar al escribir el
fichero, no relajar la comparación.

No ocurrió, y el motivo no es que la predicción fuese mala: **el test que la anticipaba la
neutralizó antes de la comparación**. `test_la_geometria_sale_ordenada_por_codigo` se
escribió en la tarea del ensamblado, antes de tocar la base, y forzó el `sorted()` desde el
primer momento. Es la misma dinámica que el punto 3 de la predicción del ADR 0006: el
riesgo era real y el test lo cerró.

La predicción secundaria —los valores `null` frente a claves ausentes— tampoco se
materializó, y por la misma razón: `test_un_municipio_sin_dato_conserva_sus_nulls` y
`test_un_municipio_sin_fila_de_valores_sale_con_las_props_a_null` la cubrían.

## Verificación de que el criterio no está vacío

Una comparación de 4.050 elementos que pasa a la primera merece desconfianza. Dos
mutaciones deliberadas, antes de dar el resultado por bueno:

| Mutación | ¿La detectó? | Lectura |
|---|---|---|
| Quitar el `sorted()` de `construir_geometria` | **No** | **No es un fallo del test.** `GEOM_SQL` ya lleva `ORDER BY cod_municipio`, así que las filas llegan ordenadas de la base y el `sorted()` de Python no cambia nada sobre este camino. |
| Invertir el orden (`reverse=True`) | **Sí** | Falla, y el informe nombra capa, provincia y año. |

La primera es la informativa: dice que **el `sorted()` de Python es defensivo, no el que
garantiza el orden**. Quien de verdad lo garantiza es el `ORDER BY` del SQL. Si alguien lo
quitara de `GEOM_SQL` pensando que el `sorted()` cubre las espaldas, el orden pasaría a
depender del plan de ejecución de Postgres. Las dos capas de protección están, pero conviene
saber cuál sostiene el peso.

## Hallazgo del camino: el año 2026 en el selector de población

No es una diferencia de la comparación —se corrigió antes—, pero pertenece a este informe
porque lo habría provocado.

El `Anio` de `coropleta` no declaraba columna en el registro de la API, así que `max(anio)`
daba **2026**: el año que llega con paro del SEPE y sin Padrón. El endpoint
`/poblacion/anios` sí filtraba `poblacion_total IS NOT NULL` —su docstring cuenta que sin
ese filtro el mapa abría vacío, y que ya les pasó una vez—, pero ese filtro vivía en
`main.py`, no en el registro.

Nunca se notó porque el frontend siempre manda el año explícito. Al pasar a ficheros sí se
habría notado: 2026 habría entrado en la lista del fichero, habría encabezado el selector y
el mapa habría abierto en blanco. El registro pasa a declarar la columna, y lo fija
`test_el_anio_de_cada_capa_filtra_como_su_endpoint_de_anios`.

Verificado sobre lo generado: `coropleta` tiene `[2025 … 2015]` sin 2026, y `paro` sí lo
tiene, que es donde corresponde.

## Procedencia

- Comparación: `services/orchestrator/tests/test_equivalencia_capas.py`, contra
  `services/orchestrator/src/territorio_pipelines/capas_legacy.py`, que es un porte literal
  de `capas.py` y `routers/capas.py` de la API con tres transformaciones mecánicas (la
  corrutina pasa a función, el gestor de contexto asíncrono a síncrono, y desaparecen las
  esperas de `conn.execute`). Verificado con `diff` que `_coleccion` y el constructor de SQL
  son idénticos al original.
- Ambos ficheros se borran en el commit del corte.
