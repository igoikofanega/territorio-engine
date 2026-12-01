FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim

# libexpat1: dependencia de runtime de la GDAL que trae la rueda de rasterio (calidad
# del aire: muestreo de rasters GeoTIFF de la EEA). Sin ella, `import rasterio` falla.
#
# postgresql-client-16: pg_dump/pg_restore para la tarea diaria en AWS (tarea_diaria.py),
# que vuelca y restaura la base efímera. Tiene que ser el 16 del servidor: el pg_dump de
# bookworm (15) se niega a volcar un servidor más nuevo. Sale del repositorio de PGDG, cuya
# clave ya trae postgresql-common.
RUN apt-get update && apt-get install -y --no-install-recommends libexpat1 postgresql-common \
    && /usr/share/postgresql-common/pgdg/apt.postgresql.org.sh -y \
    && apt-get install -y --no-install-recommends postgresql-client-16 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
# uv.lock se copia para que el build use las versiones exactas del repo (--frozen falla
# si el lock no está sincronizado con pyproject.toml). Sin él, uv resolvería de nuevo en
# cada build y la imagen no sería reproducible.
COPY pyproject.toml uv.lock ./
COPY src ./src
COPY alembic.ini ./
COPY migrations ./migrations
RUN uv sync --frozen

EXPOSE 3000
# Dagster UI (dev). DAGSTER_HOME en /tmp para desarrollo.
ENV DAGSTER_HOME=/tmp/dagster_home
RUN mkdir -p $DAGSTER_HOME
CMD ["uv", "run", "dagster", "dev", "-h", "0.0.0.0", "-p", "3000", "-m", "territorio_pipelines.definitions"]
