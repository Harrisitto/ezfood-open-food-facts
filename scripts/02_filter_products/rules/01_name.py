"""Regla 01 - nombre: el producto tiene que tener nombre en algun idioma.

Se descarta el producto si el JSON de nombres por idioma (name, p. ej. {"es": "Leche", "en": "Milk"}) esta vacio o es
NULL. Los idiomas que se guardan son los de NAME_LANGS (common/quality.py) mas el idioma principal del producto.
"""
from common import names_sql


def where() -> str:
    return names_sql("name")


def columns(zone_tags: list[str]) -> list[str]:
    return ["name"]
