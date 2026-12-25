"""Criterio de calidad de un producto, unico para todos los scripts.

Un producto es valido si tiene barcode numerico de 8 a 14 digitos (text: puede empezar por cero), nombre, y
kcal 0-900, proteinas, hidratos y grasa entre 0 y 100 (g por 100 g) con suma <= 105. Las funciones devuelven
fragmentos SQL booleanos (DuckDB) parametrizados por el nombre de la columna; con NULL el resultado es NULL
(en un WHERE equivale a no cumplir).
"""

BARCODE_REGEX = "^[0-9]{8,14}$"
KCAL_MIN, KCAL_MAX = 0, 900
MACRO_MIN, MACRO_MAX = 0, 100
MACRO_SUM_MAX = 105
# Idiomas del catalogo (los mismos que public_users.shared_is_translated). products.name guarda el nombre de cada uno
# que OFF tenga y, ademas, el del idioma principal del producto aunque sea otro
NAME_LANGS = ["es", "en", "fr", "pt", "de"]


def barcode_sql(col: str = "code") -> str:
    """El barcode es numerico de 8 a 14 digitos."""
    return f"{col} ~ '{BARCODE_REGEX}'"


def name_sql(col: str = "name") -> str:
    """El nombre no esta vacio (sin espacios ni NUL)."""
    return f"trim(replace(coalesce({col}, ''), chr(0), '')) <> ''"


def names_sql(col: str = "name") -> str:
    """El objeto JSON de nombres por idioma (products.name) no esta vacio."""
    return f"coalesce({col}, '{{}}') <> '{{}}'"


def macros_sql(kcal: str = "kcal", protein: str = "protein", carbs: str = "carbs", fat: str = "fat") -> str:
    """Macros por 100 g completos y plausibles: rangos por campo y suma de macronutrientes acotada."""
    return (
        f"{kcal} BETWEEN {KCAL_MIN} AND {KCAL_MAX}"
        f" AND {protein} BETWEEN {MACRO_MIN} AND {MACRO_MAX}"
        f" AND {carbs} BETWEEN {MACRO_MIN} AND {MACRO_MAX}"
        f" AND {fat} BETWEEN {MACRO_MIN} AND {MACRO_MAX}"
        f" AND {protein} + {carbs} + {fat} <= {MACRO_SUM_MAX}"
    )
