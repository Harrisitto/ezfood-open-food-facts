"""Regla 04 - marca: solo la primera de la lista separada por comas, sin espacios ni caracteres NUL.

"Pascual, Otra marca" -> "Pascual". Vacia pasa a NULL; el producto no se descarta. La clave brand_key la
calcula scripts/04_map_brands/.
"""


def columns(zone_tags: list[str]) -> list[str]:
    return ["nullif(replace(trim(split_part(brands, ',', 1)), chr(0), ''), '') AS brand"]
