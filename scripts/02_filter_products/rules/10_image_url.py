"""Regla 10 - imagen: URL de la miniatura frontal de 400 px en images.openfoodfacts.org.

Se descarta el producto sin foto frontal con su revision (front.key y front.rev). La ruta parte el barcode
(rellenado a 13 digitos) en carpetas de 3: 8410000000001 -> 841/000/000/0001; los de 8 digitos o menos van tal cual.
"""


def where() -> str:
    return "front.key IS NOT NULL AND front.rev IS NOT NULL"


def columns(zone_tags: list[str]) -> list[str]:
    return ["""CASE WHEN front.key IS NOT NULL AND front.rev IS NOT NULL THEN
                   'https://images.openfoodfacts.org/images/products/'
                   || CASE WHEN length(code) <= 8 THEN code
                           ELSE regexp_replace(lpad(code, 13, '0'), '^(.{3})(.{3})(.{3})(.*)$', '\\1/\\2/\\3/\\4') END
                   || '/' || front.key || '.' || front.rev || '.400.jpg' END AS image_url"""]
