"""Tablas temporales de DuckDB. El criterio de calidad (barcode, macros) viene de common/quality.py."""
from common import barcode_sql, macros_sql


def create_zones(conn, regions: list[dict]) -> None:
    """Tabla temporal zones(zone, country) con la zona y el pais (tag) de cada region de mappings/regions.yml."""
    conn.execute("CREATE TEMP TABLE zones(zone VARCHAR, country VARCHAR)")
    conn.executemany("INSERT INTO zones VALUES (?, ?)", [(r.get("zone", ""), r["tag"]) for r in regions])


def create_products(conn, parquet) -> None:
    """Tabla temporal p: una fila por producto con lo que hace falta para decidir si esta bien creado."""
    conn.execute(
        f"""
        CREATE TEMP TABLE p AS
        SELECT
            code,
            coalesce(obsolete, false) AS obsolete,
            {barcode_sql('code')} AS has_barcode,
            len(list_filter(product_name, lambda x: trim(x.text) <> '')) > 0 AS has_name,
            list_filter(nutriments, lambda x: x.name = 'energy-kcal')[1]."100g" AS kcal,
            list_filter(nutriments, lambda x: x.name = 'proteins')[1]."100g" AS protein,
            list_filter(nutriments, lambda x: x.name = 'carbohydrates')[1]."100g" AS carbs,
            list_filter(nutriments, lambda x: x.name = 'fat')[1]."100g" AS fat,
            coalesce(len(stores_tags), 0) > 0 AS has_store,
            stores_tags,
            countries_tags
        FROM read_parquet('{parquet}')
        """
    )


def create_good(conn) -> None:
    """Tabla temporal good: p mas has_macros (macros completos y plausibles, criterio de common/quality.py)."""
    conn.execute(
        f"""
        CREATE TEMP TABLE good AS
        SELECT *,
               coalesce({macros_sql('kcal', 'protein', 'carbs', 'fat')}, false) AS has_macros
        FROM p
        """
    )
