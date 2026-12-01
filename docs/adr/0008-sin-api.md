# ADR 0008 — La aplicación deja de tener API

- **Estado:** aceptado
- **Fecha:** 2026-10-03

## Por qué este ADR sí hace falta

Retira un servicio entero de la topología, así que revisa el
[ADR 0003](0003-architecture-topology.md) y jubila la mitad del
[ADR 0006](0006-ficha-materializada.md): aquel decidió que la ficha se sirviera desde
`ficha_municipio` por una lectura de clave, y esa lectura deja de existir.

## Contexto

Los [ADR 0006](0006-ficha-materializada.md) y [ADR 0007](0007-capas-como-ficheros.md)
sacaron de Postgres la ficha y las 22 capas. Quedaban nueve endpoints, y al mirarlos de
cerca aparece que **siete siguen leyendo tablas relacionales**:

| Endpoint | Lee de |
|---|---|
| `/provincias`, `/municipios/count`, `/buscar` | `dim_municipio` |
| `/resumen` | 7 tablas |
| `/recomendar` | 6 tablas, barrido nacional |
| `/municipio/{cod}/noticias`, `/narrativa` | sus tablas |

Es decir: la arquitectura de ~4 $/mes que fija [despliegue-aws.md](../despliegue-aws.md)
—sin base relacional en runtime— **no era alcanzable**. Desplegar ahora habría exigido una
RDS encendida, que es justo el gasto que ese diseño evita.

Al medir qué pesarían esos siete si se precalculasen, aparece lo que de verdad decide este
ADR:

| | |
|---|---|
| Las 8.217 fichas enteras | **19 MB** — *mal medido: son 37,6 MB, 12,5 con gzip; ver [informe](../evaluacion/equivalencia-datos.md#tamaños)* |
| Índice nacional de `/recomendar` | 752.381 B → **235.787 B** gzip |
| Índice de búsqueda (8.217 nombres) | 157 KB |
| Narrativas + noticias (Navarra) | 1,3 MB |

**Todo lo que la aplicación necesita cabe en ~21 MB de ficheros estáticos.** Y las dos
operaciones que parecían exigir servidor no lo exigen: `/recomendar` es una media ponderada
y un orden sobre 8.114 filas, y `/buscar` es una coincidencia de subcadena sobre 8.217
nombres. Las dos son milisegundos en el navegador.

## Decisiones

### 1. La API desaparece, y el servicio `api` con ella

Se borran los nueve endpoints, `services/api/` entero y el servicio del
`docker-compose.yml`. La plataforma baja de cinco servicios a cuatro.

**También en local, no solo en AWS.** Mantener la API en local y no desplegarla sería
tener dos arquitecturas y una capa que hay que probar aunque en producción no exista. Es la
misma razón por la que los ADR 0006 y 0007 borraron la ruta vieja en vez de dejarla como
respaldo: un camino que no puede correr en el destino es código muerto desde el día uno.

El precio está dicho: el proyecto deja de poder enseñar `http://localhost:8000/docs`, y
FastAPI sale del diagrama de arquitectura. A cambio, local y producción pasan a ser la
misma cosa, que es lo que hace que lo que se prueba sea lo que se despliega.

### 2. Qué fichero sustituye a qué endpoint

```
public/
  capas/…                    ya existe (ADR 0007)
  datos/
    ficha/31201.json         8.217 · sustituye /municipio/{cod}
    noticias/31201.json      272, solo Navarra
    narrativa/31201.json     272
    resumen/31.json          54 · sustituye /resumen?prov=
    indice.json              236 KB gzip · alimenta /recomendar en el cliente
    buscar.json              157 KB · alimenta /buscar en el cliente
    provincias.json          la lista y el recuento
```

Todo lo nuevo cuelga de un único `datos/` para que baste un volumen más, montado como
`capas/` (ADR 0007): se monta, no se hornea en la imagen.

`ficha_municipio` se queda en la base: es el ensamblado que el pipeline ya hace, y ahora su
destino es un fichero en vez de una consulta. Lo que se retira es la lectura en caliente.

### 3. Dos endpoints mueven lógica, no solo datos

Los demás son volcados. Estos dos no, y conviene decirlo porque son los que pueden
divergir:

- **`/buscar`**: coincidencia de subcadena insensible a mayúsculas y acentos, ordenando
  primero los que empiezan por el término, luego por longitud del nombre, luego alfabético.
  En Postgres lo hace `f_unaccent`; en el navegador,
  `normalize("NFD").replace(/\p{Diacritic}/gu, "")`.
- **`/recomendar`**: media ponderada de los componentes **no nulos**, normalizada por la
  suma de los pesos de esos componentes; se descartan los municipios donde esa suma es
  cero; las dos «razones» son los componentes de mayor `valor × peso` entre los de peso
  positivo.

### 4. El empate de `/recomendar` se rompe por código, y eso cambia el orden de hoy

La consulta nacional de `/recomendar` **no tiene `ORDER BY`**, y `sort` en Python es
estable: el orden entre municipios con la misma puntuación es el que devuelva el plan de
Postgres. Medido: hay empates reales —tres municipios a 98,9 en el top 100— y hoy el
resultado sale igual en ejecuciones seguidas, pero por accidente, no por garantía: un
`VACUUM` o un plan paralelo lo cambiarían.

> **Se añade desempate determinista por `cod_municipio`**, en la implementación nueva y en
> el espejo contra el que se compara.

Es la misma regla que fijó el ADR 0007 ante su predicción de orden: ordenar de forma
determinista, no relajar la comparación. Y hay que decirlo claro, porque **cambia lo que la
aplicación devuelve hoy** para los empates: no es reproducir, es corregir. Se acepta porque
lo que había no era una decisión, era el plan de ejecución asomando por la interfaz.

### 5. Criterio de aceptación, fijado antes de ejecutarlo

> **El corte no se hace hasta que lo que produce el cliente sea idéntico a lo que devuelve
> cada endpoint, para todo el espacio de parámetros que sea enumerable.**

Enumerable y exhaustivo donde se puede:

| Endpoint | Combinaciones |
|---|---|
| `/municipio/{cod}` | 8.217 |
| `/resumen?prov=` | 54 |
| `/noticias`, `/narrativa` | 272 cada uno |
| `/provincias`, `/municipios/count` | 1 |
| `/buscar?q=` | **no enumerable**: ver abajo |
| `/recomendar` | **no enumerable**: ver abajo |

Los dos últimos tienen espacio de parámetros abierto, así que su criterio se fija aquí y
no se decide después de ver el resultado:

- **`/buscar`**: los **8.217 nombres de municipio completos**, más sus prefijos de 2 a 4
  letras (deduplicados), más una lista fija de términos con acento, con `ñ`, y con
  mayúsculas mezcladas. Igualdad exacta de la lista devuelta, orden incluido.
- **`/recomendar`**: los pesos por defecto, más **las 32 combinaciones** de los cinco pesos
  a 0 o 1, más cinco repartos aleatorios con semilla fija, cada uno con y sin cada filtro
  duro. Igualdad exacta de los 20 primeros, orden incluido.

Toda diferencia se clasifica en dos categorías y solo dos: **fallo del código nuevo** → se
arregla; **rareza del código actual** → se reproduce y se anota. Con la excepción nombrada
de la decisión 4, que es un cambio deliberado.

El informe se versiona en `docs/evaluacion/`. El test y su espejo se borran con el corte.

### 6. Las rarezas se reproducen, no se arreglan

Como en los dos ADR anteriores. Siguen en pie las tres del
[ADR 0007](0007-capas-como-ficheros.md) —las 86 pseudo-entidades de las provincias `53` y
`54`, los tres códigos con población sin geometría, y el selector que muestra «53» como
nombre— y se añade: `/buscar` devuelve también esas pseudo-entidades, así que escribir
«facería» encuentra resultados que no son municipios. Se reproduce.

## Predicción registrada

Antes de ejecutar las comparaciones. En el ADR 0006 fallé por ser demasiado específico; en
el 0007 acerté el riesgo pero lo neutralizó el test escrito para él. Esta vez la apuesta va
a lo que distingue este trabajo: **es el primero que traduce lógica, no datos.**

**Espero que falle `/buscar`, y por el orden, no por el conjunto.** El criterio de
ordenación tiene tres niveles —prefijo, longitud, alfabético— y el tercero lo resuelve
Postgres con su colación (`ORDER BY nombre` con la *collation* de la base), mientras que el
navegador usará la suya. «Ávila» frente a «Avilés», o la `ñ`, se ordenan distinto según
quién compare. Si ocurre, la corrección es fijar la comparación en el cliente con
`localeCompare` en español, y verificar contra la colación real de la base, **no** relajar
el criterio a «mismo conjunto».

Predicción secundaria: `/recomendar` saldrá bien a la primera salvo en el redondeo. El
`score` se redondea a un decimal en Python, y `round()` de Python usa redondeo bancario
mientras que el de JavaScript no: `round(2.5)` da 2 en Python y 3 en JavaScript. Con 8.114
municipios, que ninguno caiga justo en un `.X5` sería suerte.

## Consecuencias

- Desaparece `services/api/` y el servicio del compose. Cuatro servicios.
- El frontend deja de tener proxy `/api`: `vite.config.ts` pierde su sección `proxy`.
- Un asset nuevo en el orchestrator que escribe los ficheros que faltan, con su
  comprobación de presencia y frescura, como `ficha_completa` y `capas_completas`.
- `make ficha` deja de materializar a una tabla para servirla y pasa a escribir los 8.217
  ficheros; `ficha_municipio` sigue siendo el paso intermedio.
- El README pierde la fila de `/docs` y gana otra advertencia de «esto hay que ejecutarlo».
- `despliegue-aws.md` se reescribe: el escenario B-cero pierde Lambda y DynamoDB y baja a
  **~3,4 $/mes**, casi todo dentro del free tier permanente de CloudFront.
- El diagrama de arquitectura del README pierde el nodo `api`.
- **El proyecto deja de tener una API que enseñar.** Es el coste real de esta decisión y no
  se disimula.

## Lo que este ADR no decide

- **No** decide subir nada a S3; eso sigue siendo el bloque de despliegue.
- **No** toca el pipeline ni el modelo: las mismas tablas, los mismos assets.
- **No** arregla ninguna de las rarezas de datos (decisión 6).
