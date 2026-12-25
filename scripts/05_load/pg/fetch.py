"""Busquedas de ids en el catalogo de public_recipes."""


def fetch_region_id(cur, name_en: str) -> int | None:
    """Id de la region con ese name->>'en' (la de menor id), o None si no existe."""
    cur.execute("SELECT id FROM public_recipes.all_regions WHERE name->>'en' = %s ORDER BY id LIMIT 1", (name_en,))
    row = cur.fetchone()
    return None if row is None else row[0]


def fetch_market_id(cur, name: str) -> int | None:
    """Id del supermercado con ese name (el de menor id), o None si no existe."""
    cur.execute("SELECT id FROM public_recipes.all_markets WHERE name = %s ORDER BY id LIMIT 1", (name,))
    row = cur.fetchone()
    return None if row is None else row[0]


def fetch_brand_id(cur, key: str) -> int | None:
    """Id de la marca con esa key, o None si no existe."""
    cur.execute("SELECT id FROM public_open_food_facts.all_brands WHERE key = %s", (key,))
    row = cur.fetchone()
    return None if row is None else row[0]
