# Despliegue en AWS — servicios y coste

- **Estado:** fase A **desplegada** el 2026-12-01 en <https://d2tsiksydy5vgz.cloudfront.net>
  (pila `territorio-web`, `eu-west-1`); fase B **desplegada** el mismo día (pila
  `territorio-pipeline`, tarea diaria a las 9:00) — ver sección 8
- **Fecha:** 2026-09-23 · **revisada** 2026-11-30 tras el [ADR 0008](adr/0008-sin-api.md)
- **Región de referencia:** `eu-west-1` (Irlanda)
- **Recomendación:** escenario **B-cero**, ≈ 3,37 $/mes

> **Revisión del 2026-11-30.** Desde el ADR 0008 la aplicación no tiene API: todo lo que
> lee son ficheros que escribe el pipeline. B-cero pierde la Lambda y DynamoDB y queda en
> S3 + CloudFront + una tarea Fargate diaria. Las secciones 4, 5 y 8 están reescritas; la 3
> se conserva como el diagnóstico que llevó hasta aquí.

Esta nota responde a dos preguntas: qué servicios de AWS haría falta para subir la
plataforma, y cuánto costaría. Revisa lo que [architecture.md](architecture.md) dejaba
apuntado como «Fase deploy: Traefik/Nginx como gateway + paso a AWS ECS»: la conclusión es
que **ECS + ALB no es el destino**, y que el coste no lo decide el tamaño de los datos sino
cuántas piezas se quedan encendidas sin hacer nada.

Todas las tarifas unitarias salen del *Price List API* de AWS (versiones del 11 al 22 de
septiembre de 2026), en dólares, on-demand, sin IVA, a 730 h/mes. Las cifras del proyecto
están medidas sobre la plataforma en marcha el 23-09-2026.

---

## 1. Objetivo y restricciones

El despliegue tiene dos propósitos, y ambos apuntan en la misma dirección:

1. **Que el proyecto sea visitable** con una URL propia.
2. **Que sirva de muestra de trabajo con AWS.**

Lo paga una cuenta personal, así que el coste mensual es una restricción dura, no una
preferencia. Esto descarta de entrada cualquier arquitectura con cómputo encendido 24/7, y
—afortunadamente— eso coincide con lo que mejor demuestra criterio: una plataforma que
escala a cero es lo primero que mira cualquiera que haya pagado una factura de AWS.

## 2. Lo que hay que subir, medido

| Servicio | Qué es | RAM | Perfil |
|---|---|---:|---|
| `db` | PostGIS 16 · 180 MB de datos (`dim_municipio` = 80 MB de geometrías) | 143 MB | 24/7 en local, un solo escritor |
| `api` | ~~FastAPI async, solo lectura~~ — **retirada** (ADR 0008) | 75 MB | — |
| `orchestrator` | Dagster, 2 schedules diarios (9:00 y 10:00) | 893 MB | ráfagas: clima ~20 min, GDELT ~4 h |
| `mlflow` | Tracking + registro, SQLite sobre volumen | 801 MB | consulta ocasional |
| `frontend` | React + Leaflet, hoy con `npm run dev` | 84 MB | estático en realidad (`dist` = 396 KB) |

Datos en disco: `raw/` = **659 MB** (375 MB son los cinco GeoTIFF de la EEA), volumen de
Postgres = 313 MB, `dagster_home` = 10 MB. El volumen de datos no es un factor de coste en
ningún escenario: en S3 son cuatro céntimos al mes.

## 3. Lo que de verdad decide el coste

### 3.1 Las capas pesan 12 MB y van sin comprimir

Medido contra la API en marcha:

| Endpoint | Tamaño | Tiempo |
|---|---:|---:|
| `/municipios.geojson` | 12.013.933 B | 2,06 s |
| `/envejecimiento.geojson` | 12.128.332 B | 2,49 s |
| `/municipio/31201` | 4.631 B | 0,013 s |

Con `Accept-Encoding: gzip` la API devuelve exactamente lo mismo: no comprime. Gzip deja la
capa en **4,1 MB**, y las coordenadas llevan nueve decimales (precisión de 0,1 mm), así que
redondear a cinco (~1 m) la vuelve a partir por la mitad.

Son 24 capas y son **estáticas entre ejecuciones del pipeline**. Sacarlas a S3 es lo que
mueve el grueso del tráfico fuera de todo lo que se tarifica por tiempo.

### 3.2 `/municipio/{cod}` hace 19 consultas contra 17 tablas

Para devolver 4.631 bytes. Es una lectura por clave disfrazada de consulta relacional.

### 3.3 El frontend corre el servidor de desarrollo

La imagen ejecuta `npm run dev` y habla con `/api` por el proxy de `vite.config.ts`
(`const API = "/api"` está fijo en `App.tsx` y en los cuatro componentes). En AWS eso se
convierte en `npm run build`, un origen estático y una regla de enrutado para `/api/*`.

### 3.4 El free tier cambió en julio de 2025

Las cuentas creadas después del 15-07-2025 **ya no tienen los 12 meses gratis por
servicio**. El modelo actual son 100 $ de crédito al registrarse, hasta 100 $ más por uso, y
un plan gratuito que expira **a los 6 meses o al agotar el crédito**, lo que ocurra antes.

Lo que sigue siendo gratis de forma permanente, con renovación mensual y sin importar la
edad de la cuenta:

| Servicio | Cuota permanente |
|---|---|
| CloudFront | 1 TB de salida + 10 M peticiones/mes |
| Lambda | 1 M peticiones + 400.000 GB-segundo/mes |
| DynamoDB | 25 GB de almacenamiento |

**El proyecto cabe entero dentro de la primera línea** (desde el ADR 0008 ya no usa
Lambda ni DynamoDB). Diseñar contra la cuota permanente —y no contra el crédito de
bienvenida— es lo que hace que la factura siga siendo la misma al séptimo mes.

## 4. Escenario recomendado: B-cero

**La idea que lo desbloquea: la base de datos deja de ser una dependencia de runtime y pasa
a ser un artefacto de build.** Y desde el ADR 0008, la aplicación entera también: no hay
nada que atienda peticiones, solo ficheros.

Postgres + PostGIS corre como contenedor *dentro* de la tarea Fargate del pipeline: carga un
dump desde S3 al arrancar, calcula, sube a S3 lo que la aplicación lee —las capas del mapa
(`make capas`) y las fichas, resúmenes e índices (`make datos`), unos 63 MB— más el dump
actualizado, y muere con la tarea. Las 23 horas restantes no hay ninguna base de datos ni
ningún proceso encendido.

Esto no es un atajo, y la justificación ya está escrita en el
[ADR 0003](adr/0003-architecture-topology.md): **el crudo es inmutable y aterriza en `raw/`
antes de transformar.** La matriz entera se reconstruye desde cero. Precisamente por eso la
base de datos puede no ser persistente: perderla no pierde información, solo tiempo de
cómputo.

### Coste

| Concepto | Cálculo | $/mes |
|---|---|---:|
| Fargate ARM 2 vCPU / 4 GB · pipeline ~1 h/día | (2×0,03238 + 4×0,00356) × 30 | 2,37 |
| Route 53 · zona alojada | — | 0,50 |
| CloudWatch Logs · retención 7 días | — | ~0,30 |
| ECR · imagen del pipeline | ~1,5 GB × 0,10 | 0,15 |
| S3 · front + capas + datos + `raw/` + dump ≈ 2 GB | 2 × 0,023 | 0,05 |
| S3 · subida diaria, solo lo que cambió | ver nota | ~0,00 |
| CloudFront | dentro de 1 TB + 10 M peticiones/mes | 0,00 |
| **Total** | | **≈ 3,37** |

Más el dominio: 12–15 $ al año si se quiere nombre propio.

> **La trampa de los PUT.** Son ~10.000 ficheros (8.818 de datos y 1.188 de capas). Subirlos
> todos cada día son ~300.000 PUT al mes, unos **1,50 $** a 0,005 $ por millar: casi la mitad
> de la factura, por reescribir ficheros idénticos. Con 24 capas era despreciable; con un
> fichero por municipio no lo es. El remedio es subir solo los ficheros cuyo MD5 no coincide
> con el ETag que ya tiene S3: comparar fechas no sirve, porque la tarea arranca con el disco
> vacío. Está en la fase B de la sección 8.
> *(Tarifa de PUT no verificada contra el Price List API.)*

### Topología

```
   CloudFront ─── S3   /           → frontend compilado (npm run build)
                       /capas/*    → capas del mapa, gzip
                       /datos/*    → fichas, resúmenes, índices de búsqueda y recomendación

   EventBridge Scheduler ──► Fargate (1 h/día)
                                 ├── Dagster + Postgres/PostGIS efímero
                                 ├── lee  s3://…/dump.sql  y  s3://…/raw/
                                 └── escribe capas/, datos/ y el dump
```

### Lo que se gana además del precio

- **Lo que corre en local es lo que se despliega.** No hay una capa que solo exista en AWS
  ni una que solo exista en local: el navegador lee los mismos ficheros en los dos sitios.
- Ninguna superficie de ataque en runtime: no hay servidor, ni base de datos expuesta, ni
  credenciales en el camino de una petición.
- No hay VPC que mantener, ni NAT Gateway, ni grupos de seguridad que revisar.
- El coste no crece con las visitas hasta 10 millones de peticiones al mes.

El precio, dicho en el ADR 0008: el proyecto deja de tener una API que enseñar.

## 5. Mapeo de servicios

| Hoy | En AWS | Notas |
|---|---|---|
| `frontend` | S3 + CloudFront | `npm run build`; hoy la imagen corre `npm run dev` |
| `public/capas/`, `public/datos/` | S3 + CloudFront | Escritos por el pipeline, `Content-Encoding: gzip` |
| `db` | Contenedor efímero en la tarea del pipeline | Dump en S3 entre ejecuciones |
| `orchestrator` | ECS Fargate + EventBridge Scheduler | Tarea efímera, una al día |
| `raw/` | S3 | 659 MB de landing zone inmutable |
| `mlflow` | Suprimido del runtime | Tracking a fichero en S3 durante el entrenamiento |
| imágenes Docker | ECR | Una imagen: la del pipeline |
| `AEMET_API_KEY`, `LLM_API_KEY` | Secrets Manager o SSM Parameter Store | Parameter Store estándar es gratis |
| logs | CloudWatch Logs | Retención a 7 días, o la factura crece sola |
| — | Route 53 + ACM | Dominio y certificado TLS |
| — | AWS Budgets | Alerta a 5 $. Gratis, y evita el susto de la cuenta personal |

> **No hace falta NAT Gateway.** Ronda los 35 $/mes solo por existir, más coste por GB
> procesado. En B-cero ni siquiera hay VPC propia que lo justifique.
> *(Tarifa no verificada contra el Price List API.)*

## 6. Otros escenarios, como referencia

| | Escenario | $/mes | Por qué no |
|---|---|---:|---|
| **A** | Una caja (Lightsail 8 GB + compose) | 46 | Cero rediseño, pero 24/7 y sin nada que enseñar |
| **B** | Gestionado con RDS encendida | 23–35 | Paga una base de datos que se usa una hora al día |
| **C** | Gestionado completo (UIs 24/7) | 106 | Mitad del coste son dos interfaces web y su balanceador |
| **D** | C + alta disponibilidad (Multi-AZ) | 148 | Innecesario para datos públicos reconstruibles |

### A — Una caja · ≈ 46 $/mes

| Concepto | Cálculo | $/mes |
|---|---|---:|
| Lightsail 8 GB · 2 vCPU · 160 GB SSD · 5 TB transferencia | 0,05913 × 730 | 43,16 |
| Snapshots (~40 GB) | 40 × 0,05 | 2,00 |
| Route 53 · zona alojada | — | 0,50 |
| **Total** | | **45,66** |

`git clone`, `make up`, y ya. Útil si hiciera falta algo arriba en una tarde; no es un
destino.

### B — Gestionado con RDS encendida · ≈ 23–35 $/mes

| Concepto | Cálculo | $/mes |
|---|---|---:|
| RDS PostgreSQL `db.t4g.micro` Single-AZ | 0,017 × 730 | 12,41 |
| RDS · almacenamiento gp3 20 GB | 20 × 0,127 | 2,54 |
| App Runner API · 0,25 vCPU / 0,5 GB | memoria 2,56 + vCPU activa | 2,56–14,24 |
| Dagster · tarea Fargate ARM 2 vCPU/4 GB, ~1 h/día | (2×0,03238 + 4×0,00356) × 30 | 2,37 |
| CloudWatch, Secrets, Route 53, ECR, S3 | — | 2,94 |
| CloudFront | free tier | 0,00 |
| **Total** | | **22,82–34,50** |

Es B-cero con una base de datos gestionada encendida todo el día. Los 18 $ de diferencia
compran backups automáticos y no tener que orquestar el dump. Razonable si el proyecto
pasara a producción real; caro para lo que es.

### C — Gestionado completo · ≈ 106 $/mes

| Concepto | Cálculo | $/mes |
|---|---|---:|
| Dagster webserver + daemon · 1 vCPU / 2 GB 24/7 | (0,03238 + 2×0,00356) × 730 | 28,84 |
| RDS `db.t4g.small` + 20 GB gp3 | 25,55 + 2,54 | 28,09 |
| Application Load Balancer | 0,0252 × 730 + 1 LCU | 24,24 |
| API · Fargate ARM 0,5 vCPU / 1 GB | (0,5×0,03238 + 0,00356) × 730 | 14,42 |
| MLflow · Fargate ARM 0,25 vCPU / 0,5 GB | (0,25×0,03238 + 0,5×0,00356) × 730 | 7,21 |
| S3 + CloudFront + ECR + Secrets + CloudWatch + Route 53 | — | 2,94 |
| **Total** | | **105,74** |

### D — C + alta disponibilidad · ≈ 148 $/mes

| Concepto | Cálculo | $/mes |
|---|---|---:|
| Escenario C | — | 105,74 |
| RDS `db.t4g.small` Multi-AZ + disco replicado | 50,37 + 5,08 − 28,09 | +27,36 |
| Segunda tarea de API | 14,42 × 1 | +14,42 |
| **Total** | | **147,52** |

## 7. Alternativas descartadas, y por qué

**DynamoDB *junto a* RDS.** Primera versión de esta nota. Ahorra ~11 $/mes pero obliga a
mantener dos modelos de datos para lo mismo, y no tiene respuesta a «¿por qué dos motores?».
Un servicio sin justificación en el diagrama resta más de lo que suma.

**Lambda + DynamoDB para la ficha** (la versión de B-cero del 23-09-2026). Se sostenía
porque quedaban endpoints que leían por clave. El ADR 0008 midió que todo lo que servían
cabía en ficheros estáticos —incluido `/recomendar`, que es una media ponderada sobre
8.114 filas— y que el navegador lo hace en milisegundos. Una Lambda que solo devuelve un
documento que podría estar en S3 es una pieza que mantener sin nada a cambio.

**API Gateway delante de Lambda.** 1,11 $ por millón de peticiones. Descartada ya cuando
había Lambda; sin Lambda, no hay nada delante de lo que ponerla.

**Aurora Serverless v2.** 0,14 $/ACU-hora. Una hora diaria a 2 ACU son 8,40 $/mes, más caro
que la RDS parada del escenario B y mucho más que el Postgres efímero de B-cero.

**ECS + ALB como punto de entrada** (lo que apuntaba `architecture.md`). El balanceador solo
ya cuesta 24,24 $/mes, cinco veces el total de B-cero, y publica un servicio que la mayor
parte del tiempo no recibe tráfico.

**Región `eu-south-2` (España).** Un 15 % más cara en cómputo y con menos servicios:

| Concepto | `eu-west-1` Irlanda | `eu-south-2` España | Dif. |
|---|---:|---:|---:|
| Fargate x86 · vCPU-hora | 0,040480 $ | 0,046552 $ | +15,0 % |
| Fargate x86 · GB-hora | 0,004445 $ | 0,005112 $ | +15,0 % |
| Fargate ARM · vCPU-hora | 0,032380 $ | 0,037242 $ | +15,0 % |
| Fargate ARM · GB-hora | 0,003560 $ | 0,004089 $ | +14,9 % |

La latencia extra desde España son unos 30 ms, y CloudFront la absorbe para todo lo
estático — que aquí, con las capas fuera de la API, es casi todo.

## 8. El despliegue, en dos fases

Las capas son ficheros (ADR 0007), la ficha está materializada (ADR 0006) y `/recomendar`
corre en el navegador (ADR 0008), así que B-cero se parte en dos fases independientes:

- **Fase A — la web.** S3 + CloudFront, publicada a mano desde local. Es lo que hace el
  proyecto visitable, y cuesta prácticamente cero.
- **Fase B — el pipeline en AWS.** La tarea Fargate diaria. Solo añade frescura automática
  de los datos; sin ella, los datos se actualizan cuando se vuelve a publicar.

### Fase A (desplegada)

Comprobado sobre la URL pública: el mapa pinta los 272 polígonos de Navarra y el buscador
responde, sin errores en consola y sin ninguna respuesta 4xx. Los JSON llegan comprimidos
con Brotli (`indice.json`, de 682 KB), y el bucket, pedido directamente, contesta 403.
Al desplegar salió una petición a `/favicon.ico` que S3 contestaba con un 403 (Vite, en
local, la tapaba); `index.html` declara ahora un icono vacío.

```bash
AWS_PROFILE=… make web        # crea o actualiza la pila: infra/web.yml
AWS_PROFILE=… make publicar   # compila el frontend y sube código, capas y datos
```

- **Plantilla:** [`infra/web.yml`](../infra/web.yml), CloudFormation. Un bucket privado
  (todo el acceso público bloqueado), CloudFront con *Origin Access Control* como único
  lector, HTTPS obligatorio y la política gestionada de cabeceras de seguridad. Pasa
  `cfn-lint`.
- **Por qué CloudFormation y no Terraform o CDK.** Es la propia plataforma: no hay que
  instalar nada, ni guardar un fichero de estado, ni hacer el *bootstrap* de CDK (que crea
  su propio bucket y repositorio). Para cuatro recursos, cualquier otra herramienta es una
  dependencia más sin nada que la compense.
- **Compresión: en el borde, no al subir.** La versión anterior de esta lista proponía
  subir los JSON ya comprimidos con gzip. No hace falta: CloudFront comprime con gzip o
  Brotli cualquier respuesta de entre 1 KB y 10 MB si el navegador lo acepta, y aquí ningún
  fichero pasa de 1 MB. Basta con `Compress: true`.
- **Caché.** `assets/` lleva hash en el nombre y se sirve como inmutable durante un año; todo
  lo demás (`index.html`, capas y datos) con `max-age=300`. Una publicación nueva está
  visible en cinco minutos, sin invalidaciones.
- **Coste:** ~93 MB en S3 (0,002 $/mes) y CloudFront dentro de la cuota permanente. Cada
  publicación sube los ~10.000 ficheros (la compilación les pone fecha nueva), unos 0,05 $
  en PUT. Sin dominio propio la URL es la de `*.cloudfront.net`, y no hace falta Route 53.
- **Salvaguarda:** `make publicar` se niega a subir si faltan los datos o las capas,
  porque el `--delete` de la sincronización vaciaría la web publicada.

### Fase B (desplegada)

```bash
make pipeline        # pila infra/pipeline.yml: tarea, programación, rol de GitHub
make secreto-llm     # LLM_API_KEY del .env → SSM (SecureString, gratis; Secrets Manager no)
make volcado-subir   # la base local como punto de partida
make tarea           # lanzarla ya, sin esperar a las 9:00
make tarea-logs      # y seguirla
```

**La tarea.** [`infra/pipeline.yml`](../infra/pipeline.yml): una definición Fargate ARM de
2 vCPU y 4 GB con dos contenedores. `db` es la misma imagen PostGIS que en local, vacía.
`pipeline` es la imagen del orchestrator que el CI ya publica en GHCR, así que no hace falta
ECR. Arranca cuando `db` está sano y ejecuta
[`tarea_diaria.py`](../services/orchestrator/src/territorio_pipelines/tarea_diaria.py):

1. Restaura el volcado desde un bucket de estado privado, con versionado de una semana.
2. Materializa `noticias_etiquetadas`, `narrativa` y `datos` (lo mismo que los schedules
   locales, más los ficheros de la web) y comprueba `datos_completos`.
3. Vuelca la base y la sube.
4. Publica `datos/` en la web, subiendo solo los ficheros cuyo MD5 no coincide con el ETag
   de S3 y borrando los huérfanos.

Si falla algo antes del volcado, no se vuelca ni se publica: el volcado y la web de ayer
siguen intactos. EventBridge Scheduler la lanza cada día a las 9:00 de Madrid.

**Cuatro decisiones con su porqué:**

- **El volcado vive en otro bucket.** En el de la web, CloudFront lo serviría a cualquiera.
- **IP pública en vez de NAT Gateway**, con un grupo de seguridad sin ninguna regla de
  entrada. El NAT costaría ~35 $/mes, diez veces todo lo demás.
- **`datos_completos` se comprueba a mano** tras materializar. Una comprobación bloqueante
  que falla impide los assets de después, pero el CLI de Dagster sale con 0, y aquí lo de
  después es la publicación, que Dagster no ve.
- **`pg_dump` 16 en la imagen.** El cliente de Debian bookworm es el 15 y se niega a volcar
  un servidor 16; sale del repositorio de PGDG.

**Ensayada en local** contra un PostGIS desechable y el volcado de la base real (79 MB):
restaurar, materializar, volcar y escribir los 8.818 ficheros lleva **47 segundos**. Las
dos tandas del LLM no hicieron nada, porque no queda nada pendiente: los 34.126 titulares
están etiquetados y las 272 narrativas al día. Es decir, **hoy la tarea diaria no tiene
trabajo nuevo**. Lo que llega a diario son noticias nuevas, y la ingesta de GDELT no está
programada (un año de Navarra son ~4,5 h de consultas). Programarla es una decisión
aparte, no de infraestructura.

**Primera ejecución real (2026-12-01): 2 min 11 s, salida 0.** Bajar las imágenes y
arrancar la base, 44 s; restaurar, materializar, volcar y publicar, 87 s. La publicación
comparó los 8.818 ficheros con S3 y **subió 0**: nada había cambiado desde la publicación
manual, así que tampoco hubo ningún PUT.

**Coste revisado.** La sección 4 suponía una hora diaria de Fargate (2,37 $). Con 2,2
minutos al día son **~0,09 $/mes**, más céntimos de IP pública, logs y S3. Con la web, el
total queda **por debajo de 0,50 $/mes**.

**Dos cosas que solo aparecieron al desplegar:**

- **El rol enlazado de ECS.** En una cuenta en la que nunca se ha usado ECS no existe, y
  `RunTask` falla. ECS lo crea solo, pero solo si quien llama puede crear roles enlazados;
  la política de despliegue ya incluye ese permiso, limitado a ese rol.
- **El sub del token de GitHub.** GitHub usa ahora un *sujeto inmutable* con los ids
  numéricos del dueño y del repositorio (`repo:dueño@id/repo@id:ref:…`). Con el formato
  antiguo, AWS rechaza el token.

**GitHub Actions por OIDC.** La pila crea el proveedor OIDC de GitHub y un rol que solo
puede asumir un push a `main` de este repositorio, y que solo puede escribir `assets/` e
`index.html` en la web. El job `desplegar-web` de `ci.yml` corre después de todos los demás
y despliega el frontend sin ninguna clave guardada. Necesita dos variables del repositorio
(no secretos): `AWS_ROLE_ARN` (la salida `RolGithub`) y `WEB_BUCKET`. Sin ellas el job no
corre, así que un fork no falla.

**Credenciales para desplegar.** [`infra/politica-despliegue.json`](../infra/politica-despliegue.json)
es la política para un usuario dedicado a esto, limitada a recursos llamados `territorio-*`.
No es una política débil: quien puede crear roles para CloudFormation puede darles permisos.
Por eso es para desplegar la infraestructura, no para el día a día: lo recurrente (la tarea,
el CI) va con roles de credenciales temporales.

**Fuera de alcance, a propósito.** `raw/` no se sube: la tarea diaria no lo lee, y
reconstruir la matriz desde cero sigue siendo cosa de local. Tampoco hay alerta si la tarea
falla; el código de salida queda en ECS y los logs, en CloudWatch, una semana.

**Ojo: desde la primera ejecución, la base de AWS es la buena.** Lo que etiquete o redacte
la tarea solo está en el volcado de S3. `make volcado-subir` lo pisa con la base local.

### La cuenta y las alertas

- **La cuenta está en el plan gratuito de AWS** (consultado el 2026-12-01: 128,34 $ de
  crédito). En ese plan AWS no cobra nada, pero **la cuenta se suspende el 2026-12-24**, o
  antes si se agota el crédito, y con ella la web y la tarea. Pasados 90 días sin pasar al
  plan de pago, AWS lo borra todo. Para que la web siga, hay que pasar al plan de pago
  antes de esa fecha; el crédito que quede se sigue aplicando a las facturas hasta que
  caduque, a los 12 meses de abrir la cuenta.
- **Presupuesto `territorio-mensual`:** 5 $/mes de coste bruto, sin descontar créditos (si
  los descontara, no saltaría nunca mientras quede crédito). Avisa por correo al pasar de
  1 $ real, de 5 $ real y de 5 $ previsto. Lo esperado son menos de 0,50 $.
- **Contra una avalancha de peticiones**, CloudFront es lo único expuesto: el bucket
  contesta 403 (AWS no cobra esas peticiones) y la tarea no admite entradas. En el plan
  gratuito, el peor caso es gastar el crédito y que se cierre la cuenta, no una factura.
  En el de pago, el tope lo pondría el plan gratuito de tarifa plana de CloudFront (0 $,
  con WAF y protección DDoS incluidos y sin cargos por exceso). Está pendiente.

## 9. Fuera de esta cuenta

- **El LLM.** El etiquetado de titulares llama a un proveedor externo (`LLM_BASE_URL`, ver
  [ADR 0005](adr/0005-capa-de-noticias-y-llm.md)), con tanda diaria de 2.000. Depende del
  proveedor y no está en ninguna cifra de esta nota.
- **El dominio.** 12–15 $/año según extensión, más 0,50 $/mes de zona alojada en Route 53
  (contada en la sección 4; sin dominio no hace falta).

---

## Procedencia de las cifras

- **Tarifas:** *Price List API* de AWS — `AmazonECS`, `AmazonRDS`, `AmazonDynamoDB`,
  `AWSLambda`, `AmazonApiGateway`, `AWSELB`, `AWSAppRunner`, `AmazonS3`, `AmazonCloudFront`,
  `AmazonLightsail`, `AmazonECR`, `AWSSecretsManager`, `AmazonCloudWatch`; regiones
  `eu-west-1` y `eu-south-2`; versiones del 11 al 22-09-2026.
- **Free tier:** anuncio de AWS del 15-07-2025 (créditos y plan de 6 meses) y cuotas
  permanentes de CloudFront, Lambda y DynamoDB, verificadas en septiembre de 2026.
- **Revisión del 2026-11-30:** tamaños de `public/datos/` y `public/capas/` medidos sobre lo
  que genera el pipeline; ver [equivalencia-datos.md](evaluacion/equivalencia-datos.md).
- **Medidas del proyecto:** `docker stats`, `docker system df -v`, `pg_database_size`,
  `pg_total_relation_size` y `curl` contra la API, el 23-09-2026.
- **Sin verificar:** la tarifa de NAT Gateway (§5) y la de PUT de S3 (§4).
