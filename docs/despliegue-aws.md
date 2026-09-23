# Despliegue en AWS — servicios y coste

- **Estado:** valoración, sin decisión tomada
- **Fecha:** 2026-09-23
- **Región de referencia:** `eu-west-1` (Irlanda)
- **Recomendación:** escenario **B-cero**, ≈ 4,25 $/mes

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
| `api` | FastAPI async, solo lectura | 75 MB | 24/7, sin estado |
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

**El proyecto cabe entero dentro de esas tres líneas.** Diseñar contra la cuota permanente
—y no contra el crédito de bienvenida— es lo que hace que la factura siga siendo la misma
al séptimo mes.

## 4. Escenario recomendado: B-cero

**La idea que lo desbloquea: la base de datos deja de ser una dependencia de runtime y pasa
a ser un artefacto de build.**

Postgres + PostGIS corre como contenedor *dentro* de la tarea Fargate del pipeline: carga un
dump desde S3 al arrancar, calcula, y vuelca el resultado a tres destinos —las 24 capas
gzip a S3, los 8.217 documentos municipales a DynamoDB, y el dump actualizado de vuelta a
S3— y muere con la tarea. Las 23 horas restantes no hay ninguna base de datos encendida.

Esto no es un atajo, y la justificación ya está escrita en el
[ADR 0003](adr/0003-architecture-topology.md): **el crudo es inmutable y aterriza en `raw/`
antes de transformar.** La matriz entera se reconstruye desde cero. Precisamente por eso la
base de datos puede no ser persistente: perderla no pierde información, solo tiempo de
cómputo.

### Coste

| Concepto | Cálculo | $/mes |
|---|---|---:|
| Fargate ARM 2 vCPU / 4 GB · pipeline ~1 h/día | (2×0,03238 + 4×0,00356) × 30 | 2,37 |
| DynamoDB · reescritura diaria de 8.217 ítems | 1,23 M WRU × 0,705 $/M | 0,87 |
| Route 53 · zona alojada | — | 0,50 |
| CloudWatch Logs · retención 7 días | — | ~0,30 |
| ECR · imagen del pipeline | ~1,5 GB × 0,10 | 0,15 |
| S3 · front + capas + `raw/` ≈ 2 GB | 2 × 0,023 | 0,05 |
| Lambda API (ARM, tras Function URL) | dentro de 1 M peticiones/mes | 0,00 |
| CloudFront | dentro de 1 TB + 10 M peticiones/mes | 0,00 |
| DynamoDB · almacenamiento (8.217 × ~4,6 KB ≈ 38 MB) | dentro de 25 GB | 0,00 |
| **Total** | | **≈ 4,24** |

Más el dominio: 12–15 $ al año si se quiere nombre propio.

### Topología

```
   CloudFront ──┬── S3           /          → frontend compilado
                │                /capas/*   → 24 GeoJSON gzip, estáticos
                └── Lambda URL   /api/*     → lecturas por clave
                                    │
                                    └── DynamoDB   (8.217 documentos municipales)

   EventBridge Scheduler ──► Fargate (1 h/día)
                                 ├── Dagster + Postgres/PostGIS efímero
                                 ├── lee  s3://…/dump.sql  y  s3://…/raw/
                                 └── escribe capas, DynamoDB y dump
```

### Lo que se gana además del precio

- `/municipio/{cod}` pasa de 19 idas y vueltas a un `GetItem`.
- No hay VPC que mantener, ni NAT Gateway, ni grupos de seguridad que revisar.
- El coste no crece con las visitas hasta el primer millón de peticiones al mes.

## 5. Mapeo de servicios

| Hoy | En AWS | Notas |
|---|---|---|
| `frontend` | S3 + CloudFront | Build estático |
| capas `.geojson` | S3 + CloudFront | Precalculadas por el pipeline, `Content-Encoding: gzip` |
| `api` | Lambda (ARM) + Function URL | Tras CloudFront; sin API Gateway, que cobra 1,11 $/M |
| lecturas por municipio | DynamoDB | Clave de partición `cod_municipio` |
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
> *(Única tarifa de esta nota no verificada contra el Price List API.)*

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
Un servicio sin justificación en el diagrama resta más de lo que suma. En B-cero DynamoDB sí
se sostiene solo, porque no hay una base relacional al lado sirviendo lo mismo.

**API Gateway delante de Lambda.** 1,11 $ por millón de peticiones. Una Function URL detrás
de CloudFront hace el mismo trabajo por cero, y aquí no hace falta nada de lo que API
Gateway añade (autorizadores, planes de uso, cuotas por cliente).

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

## 8. Qué hacer antes de tocar AWS

En este orden. Los cuatro primeros mejoran también el desarrollo en local, así que no son
trabajo tirado si el despliegue se retrasa.

1. **Publicar las 24 capas como ficheros gzip desde el pipeline.** Un asset más de Dagster,
   en la misma línea que la regla de precalcular los JOIN espaciales offline. 12 MB →
   4,1 MB, y hasta ~2 MB recortando coordenadas a cinco decimales.
2. **Materializar el documento por municipio.** Las 19 consultas de `/municipio/{cod}` pasan
   a ser un asset que escribe un documento por municipio. En local puede ser una columna
   `JSONB`; en AWS, un ítem de DynamoDB. Mismo asset, dos destinos.
3. **Resolver `/recomendar`.** Es el único endpoint que escanea las 8.217 filas nacionales y
   filtra en Python. En DynamoDB sería un `Scan` por petición: barato (~0,00004 $) pero
   flojo de defender. Mejor guardar el índice nacional como un objeto comprimido en S3
   (~200 KB) que la Lambda lee y filtra en memoria.
4. **Compilar el frontend y hacer configurable la base de la API.** `npm run build` en lugar
   de `npm run dev`, y `API` desde variable de entorno en lugar del `/api` fijo.
5. **Terraform o CDK para todo lo anterior, y GitHub Actions con OIDC** contra AWS, sin
   claves de acceso guardadas en el repositorio. Es la parte que no se puede improvisar en
   una entrevista, y no cuesta dinero.

## 9. Fuera de esta cuenta

- **El LLM.** El etiquetado de titulares llama a un proveedor externo (`LLM_BASE_URL`, ver
  [ADR 0005](adr/0005-capa-de-noticias-y-llm.md)), con tanda diaria de 2.000. Depende del
  proveedor y no está en ninguna cifra de esta nota.
- **El dominio.** 12–15 $/año según extensión. La zona alojada de Route 53 (0,50 $/mes) sí
  está contada.

---

## Procedencia de las cifras

- **Tarifas:** *Price List API* de AWS — `AmazonECS`, `AmazonRDS`, `AmazonDynamoDB`,
  `AWSLambda`, `AmazonApiGateway`, `AWSELB`, `AWSAppRunner`, `AmazonS3`, `AmazonCloudFront`,
  `AmazonLightsail`, `AmazonECR`, `AWSSecretsManager`, `AmazonCloudWatch`; regiones
  `eu-west-1` y `eu-south-2`; versiones del 11 al 22-09-2026.
- **Free tier:** anuncio de AWS del 15-07-2025 (créditos y plan de 6 meses) y cuotas
  permanentes de CloudFront, Lambda y DynamoDB, verificadas en septiembre de 2026.
- **Medidas del proyecto:** `docker stats`, `docker system df -v`, `pg_database_size`,
  `pg_total_relation_size` y `curl` contra la API, el 23-09-2026.
- **Sin verificar:** la tarifa de NAT Gateway (§5).
