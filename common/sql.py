"""Fragmentos SQL (DuckDB) para leer productos de OFF, compartidos por los conversores de formato."""
from .quality import NAME_LANGS


def clean_sql(expr: str) -> str:
    """Texto sin espacios ni NUL; vacio -> NULL."""
    return f"nullif(replace(trim({expr}), chr(0), ''), '')"


def nutrient_sql(name: str) -> str:
    """Valor por 100 g de un nutriente en un delta diario. OFF lo mueve de `nutriments` (energy-kcal_100g...) a
    `nutrition.aggregated_set.nutrients.<nombre>.value`: se lee del nuevo y, si falta, del antiguo."""
    return (f"coalesce(try_cast(json_extract_string(nutrition, '$.aggregated_set.nutrients.\"{name}\".value') AS FLOAT), "
            f"try_cast(json_extract_string(nutriments, '$.\"{name}_100g\"') AS FLOAT))")


def names_json_sql(entry, main: str) -> str:
    """Nombres por idioma como texto JSON ({"es": "...", "en": "..."}), sin vacios: el de cada idioma del catalogo
    (NAME_LANGS) que OFF tenga y, si el idioma principal del producto (`lang`) es otro, el nombre principal bajo su
    codigo. Si `lang` es un idioma del catalogo y no tiene nombre propio, el principal ocupa su sitio.
    entry(l) = expresion SQL del nombre en el idioma l; main = la del nombre principal."""
    langs = ", ".join(f"'{l}'" for l in NAME_LANGS)
    items = [f"{{'k': '{l}', 'v': CASE WHEN lang = '{l}' THEN coalesce({entry(l)}, {main}) ELSE {entry(l)} END}}"
             for l in NAME_LANGS]
    items.append(f"{{'k': lang, 'v': CASE WHEN lang ~ '^[a-z]{{2,3}}$' AND lang NOT IN ({langs}) THEN {main} END}}")
    return ("to_json(map_from_entries(list_filter([" + ", ".join(items) + "], lambda e: e.v IS NOT NULL)))::VARCHAR")


_KEY = """
    -- texto libre (tienda o marca) -> clave normalizada
    regexp_replace(
        regexp_replace(
            regexp_replace(lower(strip_accents(trim({s}))), '^(https?:)?/*(www[.-])?', ''),
            '[.-](com|net|org|eu|fr|es|de|it|pt|nl|be|ch|at|pl|uk|co[.-]uk)$', ''),
        '[^a-z0-9]', '', 'g')
"""


def key_sql(column: str) -> str:
    """Fragmento SQL que normaliza una columna de texto libre (tienda o marca) a su clave: minusculas, sin tildes, sin
    "https://www.", sin sufijos .com/.fr/..., y solo a-z y 0-9 ("https://www.Carrefour.es" -> "carrefour")."""
    return _KEY.format(s=column)
