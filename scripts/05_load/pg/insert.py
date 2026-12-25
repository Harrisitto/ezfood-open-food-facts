"""Inserciones en Postgres: catalogo de public_recipes y relaciones de productos."""


def insert_region(cur, name_json: str, latitude, longitude, span) -> int:
    """Crea una region (name en JSON) y devuelve su id."""
    cur.execute(
        "INSERT INTO public_recipes.all_regions (name, latitude, longitude, span, origin) VALUES (%s::jsonb, %s, %s, %s, 'off') RETURNING id",
        (name_json, latitude, longitude, span),
    )
    return cur.fetchone()[0]


def insert_markets(cur, names: list[str]) -> dict[str, int]:
    """Crea los supermercados (name) en una sola sentencia y devuelve {name: id}."""
    cur.execute("INSERT INTO public_recipes.all_markets (name, origin) SELECT n, 'off' FROM unnest(%s::text[]) AS n "
                "RETURNING name, id", (names,))
    return dict(cur.fetchall())


def insert_brands(cur, keys: list[str]) -> dict[str, int]:
    """Crea las marcas (name = key) en una sola sentencia y devuelve {key: id}."""
    cur.execute("INSERT INTO public_open_food_facts.all_brands (key, name, origin) SELECT k, k, 'off' FROM unnest(%s::text[]) AS k "
                "RETURNING key, id", (keys,))
    return dict(cur.fetchall())


def insert_market_regions(cur, pairs: list[tuple[int, int]]) -> int:
    """Anade los pares (supermercado, region) que no existan, en una sola sentencia; devuelve cuantos eran nuevos."""
    cur.execute(
        "INSERT INTO public_recipes.all_market_regions (market_id, region_id) "
        "SELECT * FROM unnest(%s::int[], %s::int[]) ON CONFLICT DO NOTHING",
        ([m for m, _ in pairs], [r for _, r in pairs]),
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
