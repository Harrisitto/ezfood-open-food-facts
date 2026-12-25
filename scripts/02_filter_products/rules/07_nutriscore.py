"""Regla 07 - Nutri-Score: solo las letras a-e (se pasa a minuscula).

Cualquier otro valor ('unknown', 'not-applicable'...) pasa a NULL; el producto no se descarta.
"""


def columns(zone_tags: list[str]) -> list[str]:
    return ["CASE WHEN lower(nutriscore_grade) IN ('a', 'b', 'c', 'd', 'e') THEN lower(nutriscore_grade) END AS nutriscore"]
