"""El README tiene que llevar a una instalación que funcione.

Desde el ADR 0006 la ficha no tiene ruta de respaldo: si `ficha_municipio` está vacía,
`/municipio/{cod}` devuelve 404 para los 8.217 municipios y la pantalla principal del
frontend no funciona. Nada en el arranque lo avisa, porque la comprobación `ficha_completa`
solo corre si materializas `ficha`, que es justo el paso que faltaría.

Por eso el paso está aquí protegido y no solo escrito: alguien que reordene la sección de
carga y se lo lleve por delante rompería las instalaciones limpias en silencio.
"""

from __future__ import annotations

from pathlib import Path

_README = Path(__file__).resolve().parents[3] / "README.md"


def _seccion_de_carga() -> str:
    texto = _README.read_text(encoding="utf-8")
    ini = texto.index("### Loading data")
    return texto[ini : ini + 3000]


def test_el_readme_existe():
    assert _README.is_file(), f"no está {_README}"


def test_la_carga_documenta_make_capas():
    """Sin `make capas` el mapa no pinta nada: no hay ficheros que servir (ADR 0007).

    Mismo motivo que `make ficha`, y con la misma consecuencia silenciosa: la comprobación
    `capas_completas` solo corre si materializas `capas`, que es justo el paso que faltaría.
    """
    assert "make capas" in _seccion_de_carga(), (
        "sin `make capas` el mapa abre sin capas y nada lo avisa"
    )


def test_la_carga_documenta_make_ficha():
    assert "make ficha" in _seccion_de_carga(), (
        "sin `make ficha` una instalación limpia deja /municipio/{cod} en 404"
    )


def test_el_recuento_de_revisiones_esta_al_dia():
    """La cifra del README se queda vieja cada vez que alguien añade una migración."""
    versiones = _README.parent / "services" / "orchestrator" / "migrations" / "versions"
    reales = len(list(versiones.glob("[0-9]*.py")))
    assert f"{reales} Alembic revisions" in _README.read_text(encoding="utf-8"), (
        f"el README no dice '{reales} Alembic revisions'"
    )


def _compose() -> str:
    return (_README.parent / "docker-compose.yml").read_text(encoding="utf-8")


def test_el_frontend_monta_las_capas_en_vez_de_hornearlas():
    """Sin el montaje, `make capas` no cambia lo que el navegador ve.

    El servicio `frontend` es `build:` sin volúmenes, y su Dockerfile hace `COPY . .`. Si
    `public/capas` entra en la imagen, queda congelado en el instante del build: ejecutar
    `make capas` después no actualiza nada, y la imagen que publica el CI —que se construye
    desde un checkout limpio, donde `public/capas` está en .gitignore— sale **sin capas**,
    con el mapa en blanco.
    """
    assert "./frontend/public/capas:/app/public/capas" in _compose(), (
        "el servicio frontend tiene que montar las capas, no hornearlas"
    )


def test_las_capas_no_entran_en_el_contexto_de_build_del_frontend():
    """26 MB generados no tienen por qué viajar al demonio de Docker en cada build."""
    ignorados = (_README.parent / "frontend" / ".dockerignore").read_text(encoding="utf-8")
    assert "public/capas" in ignorados
