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


def insert_market_regions(cur, market_ids: list[int], min_pair_products: int) -> int:
    """Anade los pares (supermercado, region) que no existan para esos supermercados; devuelve cuantos eran nuevos.
    Un supermercado opera donde tiene >= min_pair_products productos y siempre en su pais con mas productos; se cuenta
    sobre TODOS los productos de la base (product_markets x product_regions), no solo los de esta carga: con 05_diff la
    carga solo trae lo nuevo o cambiado. Se llama despues de insertar las relaciones de los productos."""
    cur.execute(
        """
        INSERT INTO public_recipes.all_market_regions (market_id, region_id)
        SELECT market_id, region_id FROM (
            SELECT pm.market_id, pr.region_id, count(*) AS n, max(count(*)) OVER (PARTITION BY pm.market_id) AS top
            FROM public_open_food_facts.product_markets pm
            JOIN public_open_food_facts.product_regions pr USING (barcode)
            WHERE pm.market_id = ANY(%s) GROUP BY pm.market_id, pr.region_id
        ) c WHERE n >= %s OR n = top
        ON CONFLICT DO NOTHING
        """,
        (market_ids, min_pair_products),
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
