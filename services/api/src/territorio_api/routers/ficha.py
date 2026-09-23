"""Ficha completa del municipio: una lectura por clave. ADR 0006.

Hasta la migración 0034 este endpoint ejecutaba 19 consultas contra 17 tablas para devolver
4.631 bytes. Ahora el pipeline deja el documento ensamblado en `ficha_municipio` y aquí
solo se sirve.

Sin ruta de respaldo a propósito: en AWS no habrá Postgres al que caer (ver
docs/despliegue-aws.md), y un respaldo que no se puede usar en el destino es código muerto
desde el día uno. Que un municipio no tenga ficha es un fallo del pipeline, y lo detecta
allí la comprobación `ficha_completa`, no aquí.

La API no transforma nada de lo que lee. Si algo de la ficha está mal, se arregla en el
pipeline y se vuelve a materializar.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from sqlalchemy import text

from ..db import engine

router = APIRouter(tags=["municipio"])


@router.get("/municipio/{cod}", summary="Ficha completa del municipio.")
async def municipio_ficha(cod: str) -> dict:
    """Identidad, wiki, serie, índice, ML, arquetipo, gemelo y similares, ya ensamblados."""
    async with engine.connect() as conn:
        fila = (
            await conn.execute(
                text("SELECT doc FROM ficha_municipio WHERE cod_municipio = :cod"),
                {"cod": cod},
            )
        ).one_or_none()
    if fila is None:
        raise HTTPException(status_code=404, detail="municipio no encontrado")
    return fila.doc
