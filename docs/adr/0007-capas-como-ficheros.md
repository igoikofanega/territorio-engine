# ADR 0007 — Las capas del mapa se publican como ficheros

- **Estado:** aceptado
- **Fecha:** 2026-09-24

## Por qué este ADR sí hace falta

Por lo mismo que el [ADR 0006](0006-ficha-materializada.md): cambia de dónde lee el
frontend, que es una decisión de topología, y revisa el
[ADR 0003](0003-architecture-topology.md). Además fija un criterio de aceptación que hay
que escribir antes de ejecutarlo.

## Contexto

Las 22 capas coropléticas se sirven hoy desde PostGIS en tiempo de petición. Medido sobre
la plataforma en marcha:

| | |
|---|---|
| `/municipios.geojson` sin provincia | 12.013.933 B en 2,06 s, **sin comprimir** |
| Una capa de Navarra (272 municipios) | 339.337 B crudos · **116.668 B gzip** |
| De ese peso, geometría | **93,1 %** (326.689 B de 350.967 B) |
| Geometría de la provincia, sola | 114.516 B gzip |
| Valores de una capa y un año, solos | **1.208 B gzip** |

La consecuencia está en la última fila. **La geometría de una provincia se reenvía 22
veces**, una por capa, y otra vez por cada año. Cambiar de «Población» a «Renta» en la
interfaz descarga 116 KB de los que 114 KB son polígonos que el navegador acaba de recibir.

La valoración de despliegue ([despliegue-aws.md](../despliegue-aws.md)) pedía sacar las
capas a S3 para que dejaran de pasar por cómputo tarifado. Al medirlo aparece que el
problema no es dónde se sirven, sino **cuántas veces se sirve lo mismo**.

## Decisiones

### 1. Dos familias de ficheros, no una

```
capas/
  geometria/31.json         54 ficheros · ~330 KB · cambian cuando cambia el IGN
  valores/31/renta.json     22 × 54 = 1.188 ficheros · 3-40 KB · se regeneran a diario
```

**Se escriben en JSON plano, sin comprimir.** Comprimir es trabajo del que sirve:
CloudFront lo hace al vuelo para `application/json`. Escribir `.json.gz` obligaría a fijar
`Content-Encoding` a mano en S3 a cambio de nada.

> **Corregido el 27-09-2026, tras medirlo:** este apartado decía también que el servidor de
> desarrollo de Vite comprime. **No lo hace** con los ficheros de `public/`: devuelve los
> 318.076 bytes de la geometría sin `Content-Encoding`. Solo afecta al desarrollo en local,
> donde 318 KB por `localhost` no se notan, y añadir un plugin de compresión para eso sería
> justo lo que la regla de código mínimo prohíbe. En producción sí se comprime, porque lo
> hace CloudFront.

Cada fichero de valores lleva **todos los años** de esa capa:

```json
{"capa": "renta", "prov": "31", "anios": [2023, 2022, ...],
 "valores": {"2023": {"31201": 19252.0, ...}, "2022": {...}}}
```

El frontend une por `cod_municipio` al pintar. Lo que se gana:

| | Hoy | Con esto |
|---|---|---|
| Primera carga de una provincia | 116 KB | 116 KB |
| Cambiar de capa | 116 KB | **1,2 KB** |
| Cambiar de año | 116 KB | **0 KB** |

Se rechaza publicar las 4.050 combinaciones `(capa, provincia, año)` tal cual. Habría
resuelto el coste de AWS —lo cubre el free tier— sin tocar el despilfarro, y habría dejado
el cambio de capa en los mismos 116 KB de hoy.

Se rechazan las **teselas vectoriales** (MVT/PMTiles), que son la solución canónica a
escala. Exigen `tippecanoe` en el pipeline y cambiar Leaflet+GeoJSON por un renderizador de
teselas, y a 8.217 polígonos ya simplificados no compran nada sobre lo anterior. Chocan de
frente con la regla de código mínimo del `AGENTS.md`.

### 2. Que los años vayan dentro del fichero hace sobrar seis endpoints

`/poblacion/anios`, `/renta/anios`, `/alquiler/anios`, `/paro/anios`, `/extranjeros/anios`
y `/envejecimiento/anios` existen solo para poblar el selector de año. Con la lista dentro
del fichero de valores, el frontend la lee de ahí.

No es alcance añadido: es **menos** código en los dos lados. Desaparecen seis endpoints y,
en el frontend, el `useEffect` que los pedía y la espera entre «tengo los años» y «pido la
capa».

### 3. Corte limpio: los 22 endpoints `.geojson` se borran

Se borran `services/api/src/territorio_api/capas.py` (~230 líneas), `routers/capas.py`
(~130) y sus 22 rutas. Sin respaldo, por la misma razón del ADR 0006: en AWS no habrá
Postgres al que caer.

> **Con esto la API deja de depender de PostGIS.** Verificado: `ST_AsGeoJSON`,
> `ST_SimplifyPreserveTopology` y `geom_4326` aparecen **solo** en esos dos ficheros. El
> ADR 0006 dio esto por hecho antes de tiempo; es aquí donde se cumple.

Es lo que permite que la API sea una función sin estado sobre DynamoDB.

### 4. Los ficheros se escriben en disco; a S3 los lleva un `sync`

Destino: `frontend/public/capas/`, ignorado por git, montado en el orchestrator como
`/data/capas`.

Vite sirve `public/` en la raíz durante el desarrollo y `vite build` lo copia a `dist/`, así
que **dev y producción usan la misma ruta** `/capas/…`. En AWS, `aws s3 sync` de ese
directorio es todo el despliegue.

**No se añade `boto3`.** Una dependencia para lo que resuelve un `sync` es exactamente lo
que la regla de código mínimo prohíbe. El día que el pipeline escriba directo a S3, se
añade entonces.

El acoplamiento —el orchestrator escribe en un directorio del frontend— se acepta a
sabiendas. La alternativa era un sexto servicio en el compose solo para servir estáticos.

### 5. Criterio de aceptación, fijado antes de ejecutarlo

> **El corte no se hace hasta que el `FeatureCollection` reconstruido desde los ficheros
> sea idéntico al que devuelve el endpoint, para las 4.050 combinaciones
> `(capa, provincia, año)`.**

Exhaustivo, no muestreado, como en el ADR 0006. Reglas:

1. **Igualdad exacta** del diccionario, normalizando solo el orden de las claves.
2. La reconstrucción es la que hará el frontend: geometría del fichero de provincia, más
   valores del fichero de capa, unidos por `cod_municipio`, en el mismo orden.
3. Toda diferencia se clasifica en dos categorías y solo dos: **fallo del código nuevo** →
   se arregla; **rareza del código actual** → el código nuevo la reproduce y se anota.
4. El informe se versiona en `docs/evaluacion/`.

El test se salta solo si no hay base de datos con datos, como `test_esquema.py`. No corre
en CI: el PostGIS del job `integracion` está migrado pero vacío.

### 6. Las rarezas se reproducen, no se arreglan

Igual que en el ADR 0006. Tres ya conocidas antes de empezar, y ninguna se toca aquí:

- **`/provincias` devuelve 54, no 52.** Los códigos `53` y `54` no son provincias: son 81
  entidades supramunicipales (comunidades, facerías, ledanías, parzonerías, montes
  comunales) y las 5 plazas de soberanía (Perejil, Alhucemas, Chafarinas, Vélez de la
  Gomera). El IGN las incluye en su fichero de límites municipales. Se publican sus
  ficheros como cualquier otra provincia, y el selector las seguirá mostrando con el código
  por nombre, que es lo que hace hoy.
- **8.217 − 86 = 8.131.** Esas 86 pseudo-entidades explican la diferencia entre el censo de
  `dim_municipio` y la cifra que el comentario de `comprobaciones.py` atribuye a que «el
  Padrón no cubre a todos». Los municipios con población son en realidad **8.134**.
- **Tres códigos con población y sin geometría:** `36011` y `36012` (Cerdedo y Cotobade,
  fusionados en 2016 en Cerdedo-Cotobade) y `48916` (aparece en 2024). Las capas parten de
  `dim_municipio`, así que no salen en el mapa ni saldrán en los ficheros. Es la deuda de
  `dim_municipio` sin SCD2 que ya reconoce el `AGENTS.md`.

## Predicción registrada

Antes de ejecutar la comparación. En el ADR 0006 la predicción falló en sus cuatro puntos
por ser demasiado específica; esta se hace sobre lo que de verdad distingue este trabajo del
anterior.

**Espero que la igualdad falle a la primera, y que el motivo sea el orden de los
`features`,** no el contenido. Los endpoints ordenan por `ORDER BY d.cod_municipio` dentro
de una consulta que ya filtra por provincia; la reconstrucción itera el fichero de
geometría. Si el fichero se escribe desde un `dict` de Python y en algún punto se reordena,
la lista sale en otro orden y el `FeatureCollection` deja de ser idéntico aunque los 272
municipios estén todos.

Si ocurre, la corrección es **ordenar explícitamente por `cod_municipio` al escribir el
fichero de geometría**, no relajar la comparación a «mismos elementos en cualquier orden».
El orden es observable: es el que Leaflet usa para apilar los polígonos.

Predicción secundaria: los valores `null` de las capas sin dato. El endpoint los emite como
`null` dentro de `properties`; un `dict` de valores que omita las claves sin dato produciría
`properties` sin esa clave. Es el mismo riesgo que el punto 3 del ADR 0006, que allí se
neutralizó con un test antes de la comparación.

## Consecuencias

- Módulo nuevo `capas.py` en el orchestrator (el registro declarativo se mueve desde la API
  casi tal cual) y asset `capas` en el grupo `modelo`.
- Comprobación nueva `capas_completas`: existen los 54 + 1.188 ficheros y su año máximo
  coincide con el de la matriz — la misma lógica de frescura que `ficha_completa`.
- `main.py` pierde los seis endpoints `/…/anios`; la API se queda en 10 rutas
  (medido en `openapi.json`, no estimado).
- El frontend cachea la geometría por provincia y une al pintar. El botón de exportar no se
  toca: sigue serializando el `FeatureCollection` que ya construye en memoria.
- `frontend/public/capas/` entra en `.gitignore`. Medido tras generarlos: **26 MB**, de
  los que 12 MB son las 54 geometrías y 15 MB los 1.188 ficheros de valores. La estimación
  previa de este ADR decía 31 MB y 18 MB de geometría.
- **El servicio `frontend` los MONTA, no los hornea.** Su Dockerfile hace `COPY . .`, así
  que sin el montaje quedarían congelados en el instante del build: `make capas` no
  cambiaría lo que ve el navegador, y la imagen que publica el CI —construida desde un
  checkout limpio, donde el directorio está en `.gitignore`— saldría con el mapa vacío.
- Una pasada más en el pipeline. Barata: **solo una** de las ~76 consultas toca geometría;
  las demás seleccionan `cod_municipio` y un par de columnas.
- Hay que ejecutar `make capas` igual que `make ficha`, y por el mismo motivo: sin él el
  mapa no pinta nada. Va al README con la misma advertencia.

## Lo que este ADR no decide

- **No** decide subir nada a S3. Decide que los ficheros existan y que el frontend los lea.
  El `sync` es trabajo del bloque de despliegue.
- **No** arregla las 86 pseudo-entidades, ni los 3 códigos huérfanos, ni el selector que
  muestra «53» y «54» como nombre de provincia (decisión 6).
- **No** toca `/resumen`, `/buscar`, `/recomendar` ni la ficha.
