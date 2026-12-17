"""Inserciones en Postgres: catalogo de public_recipes y relaciones de productos."""


def insert_region(cur, name_json: str, latitude, longitude, span) -> int:
    """Crea una region (name en JSON) y devuelve su id."""
    cur.execute(
        "INSERT INTO public_recipes.all_regions (name, latitude, longitude, span, origin) VALUES (%s::jsonb, %s, %s, %s, 'off') RETURNING id",
        (name_json, latitude, longitude, span),
    )
    return cur.fetchone()[0]


def insert_market(cur, name: str) -> int:
    """Crea un supermercado y devuelve su id."""
    cur.execute("INSERT INTO public_recipes.all_markets (name, origin) VALUES (%s, 'off') RETURNING id", (name,))
    return cur.fetchone()[0]


def insert_brand(cur, key: str, name: str) -> int:
    """Crea una marca y devuelve su id."""
    cur.execute("INSERT INTO public_open_food_facts.all_brands (key, name, origin) VALUES (%s, %s, 'off') RETURNING id",
                (key, name))
    return cur.fetchone()[0]


def insert_market_region(cur, market_id: int, region_id: int) -> int:
    """Anade el par (supermercado, region) si no existe; devuelve rowcount (1 si es nuevo, 0 si ya estaba)."""
    cur.execute(
        "INSERT INTO public_recipes.all_market_regions (market_id, region_id) VALUES (%s, %s) ON CONFLICT DO NOTHING",
        (market_id, region_id),
    )
    return cur.rowcount


def insert_product_relations(cur, table: str, col: str, stg: str) -> int:
    """Inserta en public_open_food_facts.<table> las relaciones de la tabla temporal <stg> que faltan; devuelve
    rowcount."""
    cur.execute(
        f"""
                INSERT INTO public_open_food_facts.{table} (barcode, {col})
                SELECT barcode, {col} FROM {stg} ON CONFLICT DO NOTHING
                """
    )
    return cur.rowcount
