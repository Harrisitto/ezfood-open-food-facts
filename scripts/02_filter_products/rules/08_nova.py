"""Regla 08 - grupo NOVA: entero de 1 a 4.

Fuera de rango pasa a NULL; el producto no se descarta.
"""


def columns(zone_tags: list[str]) -> list[str]:
    return ["CASE WHEN nova_group BETWEEN 1 AND 4 THEN nova_group::SMALLINT END AS nova"]
