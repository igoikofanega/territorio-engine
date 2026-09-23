# ADR 0006 — La ficha del municipio se materializa

- **Estado:** aceptado
- **Fecha:** 2026-09-23

## Por qué este ADR sí hace falta

No añade una fuente ni cambia el grano, así que la regla del
[ADR 0004](0004-alcance-y-arquitectura-reales.md) no lo pediría. Hace falta por otra razón:
**cambia de dónde lee la API**, que es una decisión de topología, y por tanto revisa el
[ADR 0003](0003-architecture-topology.md). Y fija un criterio de aceptación que hay que
escribir antes de ejecutarlo, no después.

## Contexto

`/municipio/{cod}` ejecuta hoy **19 consultas contra 17 tablas** para devolver **4.631
bytes** en 13 ms. Funciona y no es lento. El problema no es el rendimiento: es que una
lectura por clave está escrita como una consulta relacional, y eso ata la API a Postgres.

La valoración de despliegue ([despliegue-aws.md](../despliegue-aws.md)) concluye que la
arquitectura viable cuesta ~4 $/mes porque **no hay base de datos relacional en runtime**:
Postgres+PostGIS pasa a ser un artefacto de build que vive dentro de la tarea diaria del
pipeline, y lo que se sirve son ficheros estáticos en S3 y lecturas por clave en DynamoDB.
Con 19 consultas relacionales en el camino, eso no es posible.

Hay un segundo efecto, menos evidente y más importante: la ficha usa PostGIS
(`ST_Y(ST_Centroid(geom_4326))` para el centroide). Mientras la API calcule geometría en
tiempo de petición, no puede ser una función sin estado. Materializar el centroide dentro
del documento es lo que desata esa dependencia.

## Decisiones

### 1. Tabla `ficha_municipio`, un documento JSONB por municipio

```sql
CREATE TABLE ficha_municipio (
    cod_municipio TEXT PRIMARY KEY REFERENCES dim_municipio(cod_municipio),
    doc           JSONB       NOT NULL,
    generado_en   TIMESTAMPTZ NOT NULL DEFAULT now()
);
```

Migración `0034`. Sin índice GIN: solo hay búsquedas por clave primaria. Esa forma —clave
más documento— es deliberada: es la que después se traduce a un ítem de DynamoDB sin
rediseñar nada.

**La tabla nunca se vacía.** El asset construye las 8.217 fichas en memoria y después una
única transacción hace *upsert* y borra huérfanos. Con la decisión 2, una tabla vacía es la
aplicación caída, y un `TRUNCATE` seguido de `INSERT` deja una ventana en la que lo está.

### 2. Corte limpio: la API no tiene ruta de respaldo

`/municipio/{cod}` lee **solo** de `ficha_municipio`. Si no hay documento, responde 404.
Las 407 líneas de la ruta actual se borran.

La alternativa —mantener las 19 consultas como respaldo— se descarta por una razón
concreta, no por gusto: en AWS **no habrá Postgres al que caer**. Un respaldo que no se
puede usar en el destino es código que hay que escribir, probar y mantener para borrarlo
después.

El precio está asumido y dicho: hasta que el asset corra por primera vez la ficha no
funciona, y un fallo del pipeline se nota en la aplicación. Lo que hace aceptable ese
precio es la decisión 5.

### 3. El documento se construye en Python, no en SQL

Un módulo `ficha.py` con `construir_fichas(fuentes) -> dict[str, dict]`: función pura, sin
base de datos. El asset hace **19 consultas masivas** —una por tabla, todos los municipios
de golpe, no 19 × 8.217— y le pasa los resultados.

Se rechaza construirlo con `jsonb_build_object` en SQL, y se rechaza una vista
materializada. Los dos motivos:

- **No se pueden probar sin base de datos**, y todos los tests de este repositorio corren
  sin ella.
- **No sirven para el destino.** DynamoDB necesita un diccionario de Python. Construirlo en
  SQL obliga a leer el JSONB de vuelta para escribirlo, así que la función de ensamblado
  acaba haciendo falta igualmente.

La vista materializada tiene además un antecedente: el
[ADR 0004](0004-alcance-y-arquitectura-reales.md) ya dio marcha atrás con ellas una vez,
porque la regla original las exigía y nunca llegaron a crearse. Reintroducirlas necesitaría
mejor razón que esta.

### 4. Alcance: solo `/municipio/{cod}`

`/municipio/{cod}/noticias` y `/municipio/{cod}/narrativa` **se quedan como están**. Son 2 y
1 consultas: no tienen el problema que resuelve este ADR. Además tienen cadencias de
refresco propias (los schedules de las 9:00 y las 10:00) y `noticias` acepta un `limit`, que
no es una lectura por clave. Cuando toque moverlas a DynamoDB serán sus propias tablas, ya
con forma de clave-valor.

### 5. Criterio de aceptación del corte, fijado antes de ejecutarlo

Esto se escribe **antes** de haber comparado nada, y es la parte de este ADR que importa.

> **El corte (borrar la ruta antigua) no se hace hasta que el documento materializado sea
> idéntico al que devuelve la ruta actual para los 8.217 municipios.**

**Comparación exhaustiva, no muestreada.** Se consideró una muestra estratificada por
tamaño de población, como la del golden set de noticias. Se descarta porque aquí no hace
falta: comparar los 8.217 son ~156.000 consultas, estimadas en media hora contra la base
local, y es una prueba de una sola vez. Con cobertura total no hay pregunta de sesgo
muestral que responder.

Reglas de la comparación:

1. **Igualdad exacta** del diccionario. Se normaliza únicamente el **orden de las claves**.
   No se redondean floats, no se normalizan fechas, no se ignoran claves ausentes frente a
   claves a `null`.
2. Toda diferencia se clasifica en una de dos categorías, y solo dos:
   - **Fallo del código nuevo** → se arregla.
   - **Rareza del código actual** → se anota en el informe y el código nuevo **la
     reproduce**. Ver decisión 6.
3. El informe se versiona en `docs/evaluacion/`, como el del modelo. Un criterio cuyo
   resultado no queda escrito no es un criterio.

El test va marcado (`@pytest.mark.integracion`) y **no corre en CI**: necesita la base
cargada. CI sigue validando lo que puede validar sin ella.

### 6. Las rarezas que aparezcan se anotan, no se arreglan

La comparación va a sacar a la luz comportamientos raros del código actual. Ninguno se
arregla en este trabajo: arreglar algo rompe la igualdad exacta, que es lo único que hace
seguro el corte.

Se anotan en el informe de `docs/evaluacion/` con su municipio de ejemplo, y se tratan
después, cada uno con su commit y su justificación. Mezclar "muevo esto de sitio" con
"además corrijo esto otro" es lo que hace imposible saber cuál de los dos rompió algo.

## Predicción registrada

Se deja constancia antes de ejecutar la comparación, para que no se pueda reescribir
después. **Espero que la igualdad no salga a la primera**, y que las diferencias se
concentren en cuatro sitios, por este orden de probabilidad:

1. **Serialización de floats.** `Decimal` de Postgres frente a `float` de Python; el mismo
   problema que ya mordió al regenerar las narrativas, cuando `18949` llegaba como
   `18949.0` y cambiaba todos los hashes.
2. **Fechas.** `date`/`datetime` frente a su `isoformat()`, que es lo que hoy hace la API a
   mano en algunos sitios y no en otros.
3. **`None` frente a clave ausente.** La ruta actual construye el dict con literales, así
   que siempre están todas las claves; un ensamblado desde dataframes tiende a omitirlas.
4. **Orden dentro de listas con empate.** `similares` y `gemelo` salen de un `ORDER BY`
   sobre una distancia: dos municipios con la misma distancia pueden salir en cualquier
   orden, y eso haría la comparación inestable entre ejecuciones sin que nada esté mal.

Si el punto 4 se materializa, la corrección correcta es **añadir un desempate determinista
al `ORDER BY`** (por `cod_municipio`), no relajar la comparación. Relajar el criterio para
que pase es exactamente lo que este ADR existe para impedir.

## Consecuencias

- Tabla nueva `ficha_municipio` (migración 0034). No entra en `fact_municipio_anual`: no es
  un hecho, es una proyección de lectura.
- Módulo nuevo `ficha.py` en el orchestrator y asset `ficha` en el grupo `modelo`, con
  dependencia de los ~20 assets que alimentan las 17 tablas. En el DAG queda como el nodo
  terminal al que converge todo, que es lo que es.
- Comprobación nueva `ficha_completa`: los 8.217 municipios tienen ficha, y el último año
  de la matriz aparece en alguna ficha. Lo segundo es el detector de rancidez: si se recarga
  el padrón con un año nuevo y se olvida `make ficha`, contar fichas no lo vería. No cubre
  toda forma de rancidez —una corrección sobre un año ya presente no mueve el máximo— pero
  sí la que ocurre en la práctica.
- `main.py` pasa de 980 a ~590 líneas; la ruta se mueve a `routers/ficha.py`, junto a
  `routers/capas.py`.
- **La API deja de depender de PostGIS.** El centroide se calcula una vez en el asset. Es
  requisito para que pueda ser una función sin estado en AWS.
- La materialización es una pasada extra sobre las 17 tablas, al final del grafo (~2 s
  medidos). **Hay que dispararla a mano con `make ficha`:** los dos únicos schedules del
  repositorio son `etiquetado_noticias` y `narrativa_diaria`, y ninguno materializa el
  grafo. Mientras eso siga así, la frescura de la ficha depende de que el operador se
  acuerde, y lo único que lo vigila es la comprobación `ficha_completa`. Si algún día hay
  un pipeline diario, `ficha` va en él.
- Informe de equivalencia versionado en `docs/evaluacion/`.

## Lo que este ADR no decide

- **No** decide que la ficha se sirva desde DynamoDB. Decide que el documento exista y que
  la API lo lea por clave. El segundo sumidero es trabajo del bloque de despliegue.
- **No** toca `/noticias` ni `/narrativa` (decisión 4).
- **No** arregla nada de la ficha actual (decisión 6).
