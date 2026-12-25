"""Tablas temporales de filter_products: cada funcion crea una a partir de las anteriores.

El criterio de calidad (barcode, nombre, macros) viene de common/quality.py.
"""
from pathlib import Path

from common import load_rules

RULES = load_rules(Path(__file__).resolve().parents[1] / "rules", "filter_products_rule")


def create_src(conn, duckdb_path: str) -> None:
    """Vista temporal src sobre la base que dejan parquet_to_duckdb o jsongz_to_duckdb (contracts/src.json): un producto
    por barcode, sin obsoletos, con barcode valido y de un pais de la zona. Es una vista: no copia las filas."""
    conn.execute("ATTACH '" + str(duckdb_path).replace("'", "''") + "' AS input_db (READ_ONLY)")
    conn.execute("CREATE TEMP VIEW src AS SELECT * FROM input_db.src")


def create_products(conn, zone_tags: list[str]) -> None:
    """Tabla temporal p: una fila por producto que pasa las reglas de rules/ (las que tienen where()), con las columnas
    que cada regla limpia (lo que no cumple un campo opcional pasa a NULL). name es el texto JSON de nombres por idioma
    (products.name, jsonb). Todas las reglas se juntan en UNA consulta: no hay un paso por regla."""
    columns = ["code AS barcode"] + [c for r in RULES.values() if hasattr(r, "columns") for c in r.columns(zone_tags)] + ["stores_tags"]
    where = [r.where() for r in RULES.values() if hasattr(r, "where")]
    conn.execute(f"CREATE TEMP TABLE p AS SELECT {', '.join(columns)} FROM src WHERE {' AND '.join(where)}")
