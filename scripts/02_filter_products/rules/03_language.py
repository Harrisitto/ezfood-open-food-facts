"""Regla 03 - idioma: codigo de 2 o 3 letras minusculas (es, en, fre...).

Si no lo cumple, language pasa a NULL; el producto no se descarta.
"""


def columns(zone_tags: list[str]) -> list[str]:
    return ["CASE WHEN language ~ '^[a-z]{2,3}$' THEN language END AS language"]
