"""La tarea diaria en AWS (fase B de docs/despliegue-aws.md).

En AWS no hay ninguna base de datos encendida. Una tarea Fargate arranca una vez al día con
dos contenedores, PostGIS vacío y este, y hace en orden:

1. Restaura el volcado de ayer desde el bucket de estado.
2. Materializa lo que en local disparan los schedules (etiquetado de titulares, narrativa)
   y los ficheros que lee la web (`datos`).
3. Vuelca la base y la sube. Es el único estado que sobrevive a la tarea; el bucket tiene
   versionado, así que un volcado malo se deshace.
4. Publica `datos/` en el bucket de la web, **subiendo solo lo que cambió**.

Si algo falla antes del paso 3, la tarea muere sin volcar ni publicar: el volcado de ayer
sigue siendo bueno, la web sigue sirviendo lo de ayer, y mañana se reintenta.

Lo de subir solo lo que cambió no es un detalle: son ~8.800 ficheros y la tarea arranca con
el disco vacío, así que `aws s3 sync` los daría todos por nuevos (compara fechas) y la
factura de PUT sería casi la mitad del total. Aquí se compara el MD5 de cada fichero con el
ETag que S3 ya tiene, que para objetos de una sola parte cifrados con SSE-S3 es ese MD5.
"""

from __future__ import annotations

import hashlib
import logging
import os
import subprocess
import sys
import tempfile
from collections.abc import Mapping
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import boto3
from dagster import AssetCheckResult
from sqlalchemy.engine import URL, make_url

from territorio_pipelines.config import sync_database_url
from territorio_pipelines.datos import DESTINO

log = logging.getLogger("tarea_diaria")

#: Lo que se materializa cada día. Lo mismo que los dos schedules de `schedules.py`, más
#: `datos`, que es lo que de verdad llega a la web. Sobrescribible con `SELECCION`.
SELECCION = "noticias_etiquetadas,narrativa,datos"
VOLCADO = "volcado/territorio.pgc"
#: Igual que `make publicar`: una publicación nueva se ve en cinco minutos.
CACHE = "public,max-age=300"


def diferencias(
    locales: Mapping[str, str], remotos: Mapping[str, str]
) -> tuple[list[str], list[str]]:
    """Qué claves subir (nuevas o con otro MD5) y cuáles borrar (ya no existen en local)."""
    subir = sorted(k for k, h in locales.items() if remotos.get(k) != h)
    borrar = sorted(remotos.keys() - locales.keys())
    return subir, borrar


def publicar(s3: Any, directorio: Path, bucket: str, prefijo: str) -> dict[str, int]:
    """Deja `s3://bucket/prefijo/` igual que `directorio`, tocando solo lo distinto."""
    locales = {
        f"{prefijo}/{p.relative_to(directorio).as_posix()}": hashlib.md5(
            p.read_bytes(), usedforsecurity=False
        ).hexdigest()
        for p in sorted(directorio.rglob("*"))
        if p.is_file()
    }
    if not locales:
        # Sin esta guarda, un directorio vacío borraría la web publicada entera.
        raise RuntimeError(f"{directorio} está vacío: publicarlo borraría {prefijo}/ entero")
    remotos = {
        o["Key"]: o["ETag"].strip('"')
        for pagina in s3.get_paginator("list_objects_v2").paginate(
            Bucket=bucket, Prefix=f"{prefijo}/"
        )
        for o in pagina.get("Contents", [])
    }
    subir, borrar = diferencias(locales, remotos)

    def _sube(clave: str) -> None:
        s3.upload_file(
            str(directorio / clave.removeprefix(f"{prefijo}/")),
            bucket,
            clave,
            ExtraArgs={"ContentType": "application/json", "CacheControl": CACHE},
        )

    with ThreadPoolExecutor(16) as ex:
        list(ex.map(_sube, subir))
    for i in range(0, len(borrar), 1000):
        lote = [{"Key": k} for k in borrar[i : i + 1000]]
        s3.delete_objects(Bucket=bucket, Delete={"Objects": lote, "Quiet": True})
    return {"ficheros": len(locales), "subidos": len(subir), "borrados": len(borrar)}


def _pg(programa: str, url: URL, *args: str) -> None:
    # La URL lleva la contraseña: se pasa como argumento pero no se escribe en el log.
    log.info("%s %s", programa, " ".join(args))
    dsn = url.render_as_string(hide_password=False)
    subprocess.run([programa, "-d", dsn, *args], check=True)


def restaurar(url: URL, volcado: Path) -> None:
    """Base recién creada y el volcado dentro.

    Se rehace la base en vez de restaurar sobre la que trae la imagen porque esa ya tiene
    PostGIS instalado, y el volcado también lo crea: chocarían.
    """
    nombre = url.database
    mantenimiento = url.set(database="postgres")
    borra, crea = f'DROP DATABASE IF EXISTS "{nombre}"', f'CREATE DATABASE "{nombre}"'
    _pg("psql", mantenimiento, "-v", "ON_ERROR_STOP=1", "-c", borra, "-c", crea)
    _pg("pg_restore", url, "--no-owner", "--no-privileges", "--exit-on-error", str(volcado))


def materializar(seleccion: str) -> None:
    subprocess.run(
        [sys.executable, "-m", "dagster", "asset", "materialize",
         "--select", seleccion, "-m", "territorio_pipelines.definitions"],
        check=True,
    )  # fmt: skip
    # Una comprobación bloqueante que falla impide los assets de después, pero no hace
    # fallar la ejecución: el CLI sale con 0. Aquí no hay asset después, sino la
    # publicación, así que se comprueba a mano antes de seguir.
    from territorio_pipelines.comprobaciones import datos_completos

    resultado = datos_completos()
    assert isinstance(resultado, AssetCheckResult)
    if not resultado.passed:
        raise RuntimeError(f"datos incompletos, no se publica: {resultado.metadata}")


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    estado, web = os.environ["BUCKET_ESTADO"], os.environ["BUCKET_WEB"]
    s3 = boto3.client("s3")
    url = make_url(sync_database_url()).set(drivername="postgresql")
    with tempfile.TemporaryDirectory() as tmp:
        volcado = Path(tmp) / "territorio.pgc"
        log.info("descargando s3://%s/%s", estado, VOLCADO)
        s3.download_file(estado, VOLCADO, str(volcado))
        restaurar(url, volcado)
        materializar(os.environ.get("SELECCION") or SELECCION)
        _pg("pg_dump", url, "--format=custom", "--file", str(volcado))
        log.info("subiendo el volcado (%d MB)", volcado.stat().st_size // 2**20)
        s3.upload_file(str(volcado), estado, VOLCADO)
    log.info("publicado: %s", publicar(s3, DESTINO, web, "datos"))


if __name__ == "__main__":
    main()
