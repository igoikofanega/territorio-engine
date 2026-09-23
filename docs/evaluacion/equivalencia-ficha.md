# Equivalencia de la ficha materializada

- **Fecha:** 2026-09-23
- **Criterio:** [ADR 0006](../adr/0006-ficha-materializada.md), decisión 5
- **Municipios comparados:** 8.217 de 8.217 (exhaustivo, no muestreado)
- **Resultado:** **idénticos — 0 diferencias**
- **Duración:** 68 s
- **No reproducible:** la ruta antigua y su test se borraron en el commit del corte. El test tal como corrió está en `77e2dc1`; este informe es la evidencia que queda.

El documento que `construir_fichas` deja en `ficha_municipio` es idéntico, para los 8.217
municipios, a la respuesta que `/municipio/{cod}` devolvía ejecutando 19 consultas contra
17 tablas. Igualdad exacta del diccionario, normalizando solo el orden de las claves.

**Con esto queda autorizado el corte** (ADR 0006, decisión 2): borrar la ruta antigua.

## Diferencias encontradas

Ninguna. La tabla de clasificación queda vacía, y con ella el apartado de rarezas
pendientes que el ADR anticipaba.

## Contraste con la predicción registrada

El ADR 0006 predijo, antes de ejecutar nada, que **la igualdad no saldría a la primera**, y
apuntó cuatro sitios por orden de probabilidad. Salió a la primera. Los cuatro puntos, uno
a uno:

| Predicción | ¿Ocurrió? | Por qué no |
|---|---|---|
| 1 · Serialización de floats (`Decimal` frente a `float`) | **No** | Las columnas son `double precision`, no `numeric`. El driver las entrega como `float` de Python por las dos rutas. El precedente que inspiró la predicción —el `18949.0` de las narrativas— venía de pandas convirtiendo una columna con huecos, y aquí no interviene pandas. |
| 2 · Fechas | **No** | La ficha no tiene ninguna fecha. Las tres columnas temporales del proyecto (`fecha` de noticias, `generado_en`) están en endpoints que el ADR deja fuera de alcance o en metadatos que no entran al documento. |
| 3 · `None` frente a clave ausente | **No** | Se había anticipado al escribir el código: es el primer test unitario de `test_ficha.py`, que exige las 23 claves presentes con `None` donde no hay dato. La predicción acertó el riesgo; el test lo neutralizó antes de la comparación. |
| 4 · Orden en listas con empate | **No, y era imposible** | Se predijo mal por no leer el código con suficiente cuidado. `similar_municipio.similares` es una cadena separada por comas: el orden es el que se escribió, no un `ORDER BY`. Y `gemelo` es una fila única, no una lista. No había ningún empate que pudiera desordenarse. |

**Lo que esto dice de la predicción:** tres de los cuatro puntos eran riesgos reales que no
se materializaron —dos por cómo son los datos, uno porque el test unitario lo cubrió
antes—, y el cuarto estaba mal razonado de origen. Queda escrito porque un criterio que
solo se comenta cuando acierta no es un criterio.

## Verificación de que el criterio no es vacío

Una comparación de 8.217 elementos que pasa a la primera y en 68 segundos merece
desconfianza: podría estar comparando nada. Se comprobó con dos mutaciones deliberadas
sobre el código nuevo, antes de dar el resultado por bueno.

| Mutación | ¿La detectó? | Lectura |
|---|---|---|
| `round(prob * 100, 1)` → `round(prob * 100, 2)` | **No** | **No es un fallo del test.** `riesgo_municipio.prob` se guarda con 3 decimales, así que `prob * 100` tiene exactamente 1 decimal y las dos expresiones dan el mismo número en las 8.217 filas. La mutación era un no-op sobre estos datos. |
| Renombrar `paro_meses` a `paro_mesess` en la serie | **Sí** | Falla, nombra el municipio (`01001`) y la clave (`serie`). |

La primera mutación es más informativa que la segunda: enseña que el redondeo de `riesgo`
no está cubierto por estos datos, y que si algún día `prob` ganase decimales, esta
comparación no lo habría protegido. Queda anotado.

## Procedencia

- Comparación: `services/orchestrator/tests/test_equivalencia_ficha.py`, contra
  `services/orchestrator/src/territorio_pipelines/ficha_legacy.py`, que es la ruta antigua
  portada a síncrono con cuatro transformaciones mecánicas y ninguna otra diferencia
  (verificado con `diff`).
- Ambos ficheros se borran en el commit del corte: sin la ruta antigua no hay contra qué
  comparar, y un test que no puede fallar es peor que ninguno. Este informe es lo que queda
  como evidencia.
