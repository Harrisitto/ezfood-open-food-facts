"""Tablas temporales de 03_map_stores: cada funcion crea una (o un par) a partir de las anteriores."""
from pathlib import Path

from common import load_rules

RULES = load_rules(Path(__file__).resolve().parents[1] / "rules", "map_stores_rule")
norm_sql = RULES["01_stores"].normalize  # tienda (texto libre) -> clave normalizada


def create_clean(conn, parquet_path: str) -> None:
    """Vista temporal clean sobre el parquet de 02_filter_products: una fila por producto, con stores_tags en crudo."""
    conn.execute("CREATE TEMP VIEW clean AS SELECT * FROM read_parquet('" + str(parquet_path).replace("'", "''") + "')")


def create_product_stores(conn) -> None:
    """Tabla temporal ps: una fila por (producto, tienda) con la clave normalizada y el texto original."""
    conn.execute(
        f"""
        CREATE TEMP TABLE ps AS
        SELECT DISTINCT barcode, {norm_sql('s')} AS key, trim(s) AS raw
        FROM clean, unnest(clean.stores_tags) AS t(s)
        WHERE trim(s) <> ''
        """
    )
    conn.execute("DELETE FROM ps WHERE key = ''")


def create_product_markets(conn) -> None:
    """Tabla temporal pm: claves de tienda por producto."""
    conn.execute(
        """
        CREATE TEMP TABLE pm AS
        SELECT barcode, list_sort(list(DISTINCT key)) AS market_keys FROM ps GROUP BY barcode
        """
    )
