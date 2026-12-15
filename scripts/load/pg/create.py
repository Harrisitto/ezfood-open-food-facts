"""Tablas temporales de staging (ON COMMIT DROP: desaparecen al acabar la transaccion)."""


def create_stg_products(cur) -> None:
    """Tabla `stg` con las columnas de public_open_food_facts.products, sin created_at ni updated_at."""
    cur.execute(
        """
            CREATE TEMP TABLE stg (LIKE public_open_food_facts.products INCLUDING DEFAULTS) ON COMMIT DROP
            """
    )
    cur.execute("ALTER TABLE stg DROP COLUMN created_at, DROP COLUMN updated_at")


def create_stg_regions(cur) -> None:
    """Tabla `stg_regions`: (barcode, region_id) de los productos del parquet."""
    cur.execute("CREATE TEMP TABLE stg_regions (barcode text, region_id smallint) ON COMMIT DROP")


def create_stg_markets(cur) -> None:
    """Tabla `stg_markets`: (barcode, market_id) de los productos del parquet."""
    cur.execute("CREATE TEMP TABLE stg_markets (barcode text, market_id smallint) ON COMMIT DROP")
