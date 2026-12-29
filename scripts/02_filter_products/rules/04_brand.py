"""Regla 04 - marca: solo la primera de la lista separada por comas, sin espacios ni caracteres NUL.

"Pascual, Otra marca" -> "Pascual". Se descarta el producto sin marca, o cuya marca queda vacia al normalizarla
(solo simbolos: "!!!"), para que scripts/04_map_brands/ siempre pueda calcular brand_key.
"""
from common import key_sql


def where() -> str:
    first_brand = "split_part(brands, ',', 1)"
    return f"length({key_sql(first_brand)}) > 0"


def columns(zone_tags: list[str]) -> list[str]:
    return ["nullif(replace(trim(split_part(brands, ',', 1)), chr(0), ''), '') AS brand"]
