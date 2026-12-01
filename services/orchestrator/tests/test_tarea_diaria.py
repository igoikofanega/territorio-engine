"""Publicación de la tarea diaria: solo se sube lo que cambió, y nunca se vacía la web."""

import hashlib
from pathlib import Path

import pytest

from territorio_pipelines.tarea_diaria import diferencias, publicar


def _md5(b: bytes) -> str:
    return hashlib.md5(b).hexdigest()


class S3Falso:
    """Lo justo de boto3: listar con paginador, subir, borrar."""

    def __init__(self, objetos: dict[str, str]):
        self.objetos = dict(objetos)  # clave → ETag (con comillas, como S3)
        self.subidos: list[tuple[str, dict]] = []
        self.borrados: list[str] = []

    def get_paginator(self, _op):
        s3 = self

        class _P:
            def paginate(self, Bucket, Prefix):
                claves = [k for k in s3.objetos if k.startswith(Prefix)]
                yield {"Contents": [{"Key": k, "ETag": s3.objetos[k]} for k in claves]}

        return _P()

    def upload_file(self, ruta, bucket, clave, ExtraArgs):
        self.subidos.append((clave, ExtraArgs))

    def delete_objects(self, Bucket, Delete):
        self.borrados += [o["Key"] for o in Delete["Objects"]]


def test_diferencias():
    subir, borrar = diferencias({"a": "1", "b": "2", "c": "3"}, {"a": "1", "b": "X", "z": "9"})
    assert subir == ["b", "c"]
    assert borrar == ["z"]


def test_publicar_sube_solo_lo_distinto_y_borra_lo_huerfano(tmp_path: Path):
    (tmp_path / "ficha").mkdir()
    (tmp_path / "ficha" / "31001.json").write_bytes(b'{"igual":1}')
    (tmp_path / "ficha" / "31002.json").write_bytes(b'{"nuevo":2}')
    (tmp_path / "indice.json").write_bytes(b"[1]")
    s3 = S3Falso(
        {
            "datos/ficha/31001.json": f'"{_md5(b'{"igual":1}')}"',
            "datos/indice.json": '"otro-md5"',
            "datos/ficha/99999.json": '"huerfano"',
            "assets/index-abc.js": '"no-es-de-datos"',
        }
    )
    r = publicar(s3, tmp_path, "web", "datos")
    assert r == {"ficheros": 3, "subidos": 2, "borrados": 1}
    assert sorted(k for k, _ in s3.subidos) == ["datos/ficha/31002.json", "datos/indice.json"]
    assert s3.subidos[0][1] == {
        "ContentType": "application/json",
        "CacheControl": "public,max-age=300",
    }
    # Lo que no cuelga del prefijo (el frontend) no se toca.
    assert s3.borrados == ["datos/ficha/99999.json"]


def test_publicar_un_directorio_vacio_no_borra_la_web(tmp_path: Path):
    s3 = S3Falso({"datos/indice.json": '"x"'})
    with pytest.raises(RuntimeError, match="vacío"):
        publicar(s3, tmp_path, "web", "datos")
    assert s3.borrados == []
