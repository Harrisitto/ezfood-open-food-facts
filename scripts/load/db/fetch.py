"""Consultas de lectura sobre la vista `clean`."""


def fetch_used_markets(conn) -> set[str]:
    """Claves de tienda que aparecen en el parquet."""
    return {k for (k,) in conn.execute("SELECT DISTINCT unnest(market_keys) FROM clean").fetchall()}


def fetch_used_brands(conn) -> set[str]:
    """Claves de marca que aparecen en el parquet."""
    return {k for (k,) in conn.execute("SELECT DISTINCT brand_key FROM clean WHERE brand_key IS NOT NULL").fetchall()}


def fetch_market_region_pairs(conn, min_pair_products: int) -> list[tuple[str, str]]:
    """(market_key, region_tag): una tienda opera donde tiene >= min_pair_products productos y siempre en su pais
    con mas productos."""
    return conn.execute(
        """
        WITH x AS (SELECT barcode, unnest(market_keys) AS market_key FROM clean),
             y AS (SELECT barcode, unnest(region_tags) AS region_tag FROM clean),
             c AS (SELECT market_key, region_tag, count(*) AS n FROM x JOIN y USING (barcode) GROUP BY 1, 2)
        SELECT market_key, region_tag FROM c
        WHERE n >= ? OR n = (SELECT max(n) FROM c c2 WHERE c2.market_key = c.market_key)
        """,
        [min_pair_products],
    ).fetchall()


def fetch_clean_rows(conn):
    """Cursor con todos los productos, ordenados por barcode; se lee por lotes con fetchmany."""
    return conn.execute(
        """
        SELECT barcode, name, language, brand, brand_key, quantity, serving_size, kcal, protein, carbs, fat, sugars,
               fat_saturated, fiber, salt, nutriscore, nova, popularity, image_url, region_tags, market_keys
        FROM clean ORDER BY barcode
        """
    )
