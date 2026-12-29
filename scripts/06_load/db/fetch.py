"""Consultas de lectura sobre la vista `clean`."""


def fetch_used_markets(conn) -> set[str]:
    """Claves de tienda que aparecen en el parquet."""
    return {k for (k,) in conn.execute("SELECT DISTINCT unnest(market_keys) FROM clean").fetchall()}


def fetch_used_brands(conn) -> set[str]:
    """Claves de marca que aparecen en el parquet."""
    return {k for (k,) in conn.execute("SELECT DISTINCT brand_key FROM clean WHERE brand_key IS NOT NULL").fetchall()}


def count_clean_rows(conn) -> int:
    """Productos del parquet."""
    return conn.execute("SELECT count(*) FROM clean").fetchall()[0][0]


def fetch_clean_rows(conn):
    """Cursor con todos los productos, ordenados por barcode; se lee por lotes con fetchmany."""
    return conn.execute(
        """
        SELECT barcode, name, language, brand, brand_key, quantity, serving_size, kcal, protein, carbs, fat, sugars,
               fat_saturated, fiber, salt, nutriscore, nova, popularity, image_url, region_tags, market_keys
        FROM clean ORDER BY barcode
        """
    )
