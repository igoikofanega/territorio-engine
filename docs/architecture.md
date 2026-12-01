# Arquitectura

## Topología (4 servicios, sin API)

```
        ┌──────────────┐   React + Vite (mapa)
        │  frontend    │   :5173 — solo lee ficheros estáticos
        └──────▲───────┘
               │ lee public/capas/ y public/datos/   (en AWS: S3 + CloudFront)
        ┌──────┴───────┐
        │  ficheros    │   ~63 MB de JSON: capas del mapa, fichas, resúmenes,
        │  estáticos   │   índices de búsqueda y de recomendación
        └──────▲───────┘
               │ escribe (make capas · make datos)
        ┌──────┴───────┐   Dagster (assets)
        │ orchestrator │   :3010 — ingesta → matriz → modelos → ficheros
        └──┬───────▲───┘
           │       │ lee y escribe            ┌──────────┐
           │  ┌────┴─────────┐                │  mlflow  │ :5055
           │  │     db       │  PostGIS       └──────────┘
           │  └──────────────┘  matriz + geometrías (Alembic)
           │ aterriza crudo
        ┌──▼───────────┐
        │  raw/ (vol)  │   landing zone inmutable
        └──────────────┘
```

Postgres es una herramienta del pipeline, no del runtime: la aplicación no lo toca. Ver
[ADR 0008](adr/0008-sin-api.md).

## Reglas duras
- **Todo se precalcula offline** en pipelines de Dagster y se escribe como fichero. Nada
  se calcula en tiempo de petición, porque no hay nadie que atienda peticiones. Las dos
  operaciones con lógica —buscar un municipio y recomendar dónde vivir— corren en el
  navegador sobre índices que exporta el pipeline (`frontend/src/datos.ts`), y se
  comprobó que dan exactamente lo que daba la API
  ([informe](evaluacion/equivalencia-datos.md)).
- Toda ingesta **aterriza el crudo en `raw/` antes de transformar** y valida esquema.
- Python con **uv**; cada servicio es una imagen Docker independiente.

## Crece por fases (no implementar antes de tiempo)
- **Fase deploy:** estático en S3 + CloudFront, y el pipeline como tarea Fargate de una
  hora al día que levanta su propio Postgres+PostGIS efímero y sube los ficheros. Sin
  Lambda ni DynamoDB desde el ADR 0008. Ver [despliegue-aws.md](despliegue-aws.md).
  > **Nota (2026-09-23):** la redacción original decía «Traefik/Nginx como gateway + paso a
  > AWS ECS». Al costearlo, ECS + ALB sale a ~106 $/mes —solo el balanceador son 24 $— para
  > publicar un servicio que casi nunca recibe tráfico. La alternativa de arriba cuesta
  > ~4 $/mes porque nada queda encendido: la base de datos pasa a ser un artefacto de
  > build, que es posible precisamente por la regla del crudo inmutable en `raw/`.
- **MLOps:** servidor MLflow dedicado (al principio, tracking en fichero).
- **Async bajo demanda:** Celery + broker SOLO cuando el usuario dispare jobs
  (p. ej. simulaciones "¿qué pasaría si…?").
- **Almacenamiento:** MinIO → S3 cuando el volumen lo pida. En la fase deploy `raw/` pasa
  a S3 desde el primer día: 659 MB son cinco céntimos al mes y es el sitio del que la tarea
  efímera reconstruye la matriz.
- **Mapa:** `react-leaflet` (mapa base actual) → **deck.gl** cuando haga falta el
  coroplético de toda España con rendimiento sobre miles de polígonos.

Decisión registrada en [`adr/0003-architecture-topology.md`](adr/0003-architecture-topology.md).
