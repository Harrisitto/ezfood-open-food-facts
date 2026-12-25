"""Tablas temporales de 04_map_brands: cada funcion crea una a partir de las anteriores."""
from pathlib import Path

from common import load_rules

RULES = load_rules(Path(__file__).resolve().parents[1] / "rules", "map_brands_rule")
norm_sql = RULES["01_brands"].normalize  # marca (texto libre) -> clave normalizada


def create_clean(conn, parquet_path: str) -> None:
    """Vista temporal clean sobre el parquet de 03_map_stores: una fila por producto, con brand en crudo."""
    conn.execute("CREATE TEMP VIEW clean AS SELECT * FROM read_parquet('" + str(parquet_path).replace("'", "''") + "')")


def create_product_brands(conn) -> None:
    """Tabla temporal pb: una fila por (producto, marca) con la clave normalizada y el texto original."""
    conn.execute(
        f"""
        CREATE TEMP TABLE pb AS
        SELECT DISTINCT barcode, {norm_sql('brand')} AS key, brand AS raw FROM clean WHERE brand IS NOT NULL
        """
    )
    conn.execute("DELETE FROM pb WHERE key = ''")


def create_product_brand_keys(conn) -> None:
    """Tabla temporal pbm: clave de marca por producto."""
    conn.execute(
        """
        CREATE TEMP TABLE pbm AS
        SELECT barcode, min(key) AS brand_key FROM pb GROUP BY barcode
        """
    )
