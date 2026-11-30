# Equivalencia de los ficheros que sustituyen a la API

- **Fecha:** 2026-11-30
- **Criterio:** [ADR 0008](../adr/0008-sin-api.md), decisión 5
- **Combinaciones comparadas:** 37.537 (exhaustivo donde el espacio es enumerable)
- **Resultado:** **idénticas — 0 diferencias**, en dos pasadas seguidas
- **Duración:** 3 min 14 s por pasada
- **No reproducible:** la API y el test se borran en el commit del corte. El test tal como
  corrió queda en el commit de esta tarea; este informe es la evidencia.

Lo que el navegador obtiene ahora de `public/datos/` —con las funciones reales de
`frontend/src/datos.ts`, no con un espejo— es idéntico a lo que devolvía cada endpoint.
Igualdad exacta tras un viaje por JSON, normalizando solo el orden de las claves.

| Endpoint | Combinaciones | Diferencias |
|---|---:|---:|
| `/provincias`, `/municipios/count` | 2 | 0 |
| `/municipio/{cod}` | 8.217 | 0 |
| `/resumen?prov=` | 54 | 0 |
| `/municipio/{cod}/noticias` | 8.217 | 0 |
| `/municipio/{cod}/narrativa` | 8.217 | 0 |
| `/buscar?q=` | 12.564 | 0 |
| `/recomendar` | 266 | 0 |

Noticias y narrativa se compararon para los 8.217 municipios, no solo los 272 de Navarra
que pedía el ADR: fuera de Navarra el cliente no pide fichero y compone él la respuesta
«no consultado», y eso también tenía que coincidir.

`/buscar`: los 8.217 nombres completos, sus prefijos de 2 a 4 letras y 34 términos con
trampa (acentos, `ñ`, mayúsculas mezcladas, `l·l`, apóstrofo tipográfico, `%` y `_`, las
pseudo-entidades de las provincias 53 y 54). `/recomendar`: pesos por defecto, las 32
combinaciones 0/1 y cinco repartos con semilla fija, cada uno sin filtros y con cada uno
de los seis filtros duros por separado; los 20 primeros, orden incluido.

**Con esto queda autorizado el corte** (ADR 0008, decisión 1).

## Diferencias encontradas por el camino

Tres pasadas antes de llegar a cero. Ninguna se resolvió relajando la comparación.

### 1. Homónimos en `/buscar` — 45 listas (primera pasada)

Dos Cabanes (Girona y Castellón), dos Sada, dos Rebollar… Mismo nombre, misma longitud:
los tres criterios de orden empatan y **el orden lo decidía el plan de Postgres**. Ni
siquiera la API los daba por código (17030 antes que 12033).

No es reproducible —no es una rareza fija sino un resultado no determinista—, así que se
le aplica la regla de la decisión 4: **desempate por `cod_municipio`**, en la exportación
y en el endpoint contra el que se compara.

### 2. Rankings del resumen — la provincia 35, solo en una de dos pasadas

La primera pasada dio 0 en `/resumen` y la segunda, sobre los mismos datos, 1. Esa es la
firma de un empate resuelto por el plan: `top()` ordena por un valor y corta con `LIMIT 6`,
y dos municipios con el mismo valor en el borde entraban o no según la ejecución. Misma
regla: `ORDER BY {orden}, d.cod_municipio`.

Con el mismo patrón estaba `/municipio/{cod}/noticias` (`ORDER BY fecha DESC LIMIT 20`:
titulares del mismo día en el borde). Pasó las dos veces, pero por suerte; recibe el mismo
desempate, por `url_sha1`.

**Las tres son la misma decisión 4 del ADR, extendida.** Cambian lo que devolvía la API en
los empates; no es reproducir, es corregir, por el mismo motivo: lo que había no era una
decisión, era el plan de ejecución asomando por la interfaz. Que una comparación
exhaustiva los encontrase en tres sitios distintos dice que la regla debería haberse
escrito general en el ADR, no para `/recomendar`.

### 3. `l·l` — un fallo del código nuevo

El navegador quitaba los acentos con `\p{Diacritic}`, y esa propiedad Unicode **incluye el
punto volado del catalán** (U+00B7). «l·l» acababa buscando «ll» y devolvía Lladó, Lledó…
mientras que `unaccent` conserva el punto y la API devolvía la lista vacía.

Corrección: quitar solo las marcas combinantes (`\p{Mn}`) tras NFD. Y al revisar qué más
hace `unaccent` que NFD no hace, aparecen transliteraciones (`æ→ae`, `ß→ss`, `ł→l`…) y las
comillas tipográficas (`’→'`). Esta última no es exótica: el teclado del móvil escribe
«L’Hospitalet». La tabla se sacó **preguntando a la base** (`SELECT f_unaccent(lower(c))`
carácter a carácter), no de memoria, y esos caracteres entraron en la lista de términos.

## Contraste con la predicción registrada

**Predicción principal — «fallará `/buscar`, y por el orden, no por el conjunto».
Acertada en el riesgo, equivocada en el remedio.**

Antes de escribir código se miró la colación de la base: `en_US.utf8` de glibc, que en
primer nivel ignora los espacios («Navaconcejo» antes que «Nava de Arévalo») y trata la ñ
como n acentuada. El remedio que proponía el ADR —`localeCompare` en español— no la
reproduce: en español la ñ es letra propia. Así que no se tradujo la colación, se exportó:
`buscar.json` lleva los nombres en el orden de `ORDER BY nombre` de la base y el cliente
usa la posición como tercer criterio.

La comparación midió el contrafactual sobre las 12.564 búsquedas:

| Tercer criterio de orden | Listas distintas de la API |
|---|---:|
| `<` de JavaScript | 628 |
| `localeCompare(…, "es")`, el remedio del ADR | 146 |
| **posición exportada de la base** | **0** |

El riesgo era real y grande —un 5 % de las búsquedas con el orden ingenuo—, y el remedio
registrado lo habría dejado en un 1,2 %, que el criterio no admite.

Y el fallo que de verdad apareció en `/buscar` no estaba previsto: no fue el orden sino
la normalización (`l·l`, punto 3). Es el mismo tipo de error que la predicción describía
—una función de texto del navegador que no hace lo mismo que la de Postgres—, en la otra
mitad de la consulta.

**Predicción secundaria — «`/recomendar` fallará en el redondeo».** No falló, porque se
escribió `redondeaPy` desde el principio. Si eso estaba probado de verdad o no lo dice la
sección siguiente.

## Verificación de que el criterio no está vacío

Una comparación de 37.537 elementos que acaba en cero merece desconfianza. Una mutación
deliberada y un contrafactual, antes de dar el resultado por bueno:

| Cambio | ¿Lo detecta? | Lectura |
|---|---|---|
| Quitar el empate al par de `redondeaPy` (queda `toFixed`, que empata hacia arriba) | **Sí: 25 de 266 combinaciones de `/recomendar`** | La predicción secundaria del ADR era correcta: sin esa rama habría fallado. |
| Ordenar `/buscar` con `<` o con `localeCompare` en vez de la posición de la base | **Sí: 628 y 146 listas** | Ver la tabla de la predicción principal. |

La primera es la que da información. Los 25 casos son todos combinaciones con **dos pesos
a 1** (`w_renta=1&w_paro=1…`): la puntuación es la media de dos componentes con un
decimal, y esa media cae justo en x,25 o x,75 —el único empate exacto que existe a un
decimal en binario— con una frecuencia que no tiene nada de rara. Con los pesos por
defecto no aparece; con los repartos que un usuario elige moviendo dos deslizadores, sí.

`redondeaPy` está probada también sin la API, en `datos.test.ts`, con los empates
explícitos (98,25 → 98,2; 98,75 → 98,8; −0,25 → −0,2).

## Tamaños

La cifra del ADR para las fichas era errónea: 19 MB. Son **37,6 MB** (8.217 × 4.631 B),
12,5 MB con gzip, que es lo que viaja por CloudFront.

| | Sin comprimir | gzip |
|---|---:|---:|
| `ficha/` (8.217) | 37,6 MB | 12,5 MB |
| `noticias/` + `narrativa/` (272 + 272) | 0,9 MB | 0,3 MB |
| `resumen/` (54) | 0,1 MB | 0,04 MB |
| `indice.json` | 682 KB | 216 KB |
| `buscar.json` | 378 KB | 114 KB |
| `provincias.json` | 3 KB | 0,6 KB |

El usuario nunca descarga el total: cada ficha son 4,6 KB (1,6 KB con gzip) y los dos
índices se piden la primera vez que se usa el buscador o el recomendador.

## Procedencia

- Comparación: `frontend/src/equivalencia.test.ts`, con `make equivalencia-datos`. Usa
  `datos.ts` tal cual; `fetch` sirve `/datos/*` desde el disco y el resto lo manda a la API
  en vivo.
- Generación: `services/orchestrator/src/territorio_pipelines/datos.py`, asset `datos`,
  comprobación `datos_completos`.
- El test y la API se borran en el commit del corte.
