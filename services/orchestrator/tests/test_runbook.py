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
