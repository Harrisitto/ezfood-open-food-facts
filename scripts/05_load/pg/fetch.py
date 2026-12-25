"""Busquedas de ids en el catalogo de public_recipes."""


def fetch_region_id(cur, name_en: str) -> int | None:
    """Id de la region con ese name->>'en' (la de menor id), o None si no existe."""
    cur.execute("SELECT id FROM public_recipes.all_regions WHERE name->>'en' = %s ORDER BY id LIMIT 1", (name_en,))
    row = cur.fetchone()
    return None if row is None else row[0]


def fetch_market_ids(cur, names: list[str]) -> dict[str, int]:
    """{name: id} de los supermercados que ya existen (el de menor id si el nombre esta repetido), en una sola consulta."""
    cur.execute("SELECT name, min(id) FROM public_recipes.all_markets WHERE name = ANY(%s) GROUP BY name", (names,))
    return dict(cur.fetchall())


def fetch_brand_ids(cur, keys: list[str]) -> dict[str, int]:
    """{key: id} de las marcas que ya existen, en una sola consulta."""
    cur.execute("SELECT key, id FROM public_open_food_facts.all_brands WHERE key = ANY(%s)", (keys,))
    return dict(cur.fetchall())
