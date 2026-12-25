"""Regla 02 - macros completos y plausibles: kcal, proteinas, hidratos y grasa (por 100 g).

Se descarta el producto si falta alguno de los cuatro o si no cumple: kcal entre 0 y 900; proteinas, hidratos y grasa
entre 0 y 100 g; y proteinas + hidratos + grasa <= 105 g. Los limites estan en common/quality.py. Los valores se guardan
como REAL.
"""
from common import macros_sql


def where() -> str:
    return macros_sql("kcal", "protein", "carbs", "fat")


def columns(zone_tags: list[str]) -> list[str]:
    return [f"{c}::REAL AS {c}" for c in ("kcal", "protein", "carbs", "fat")]
