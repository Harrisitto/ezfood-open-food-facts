"""Regla 06 - nutrientes opcionales: azucares, grasa saturada, fibra y sal, entre 0 y 100 g por 100 g.

Fuera de rango pasan a NULL (REAL); el producto no se descarta. Los obligatorios (kcal, proteinas, hidratos y grasa)
son la regla 02.
"""


def columns(zone_tags: list[str]) -> list[str]:
    return [f"CASE WHEN {c} BETWEEN 0 AND 100 THEN {c}::REAL END AS {c}"
            for c in ("sugars", "fat_saturated", "fiber", "salt")]
