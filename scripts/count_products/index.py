# /// script
# requires-python = ">=3.10"
# dependencies = ["duckdb", "pyyaml"]
# ///
"""Cuenta cuantos productos de Open Food Facts estan "bien creados" para importarlos.

Solo lee .open_food_facts/food.parquet: no escribe nada ni toca la base de datos.
Ejecutar desde la raiz del repo:  uv run scripts/count_products/index.py

Un producto cuenta si cumple el criterio de calidad de common/quality.py (el mismo que build_clean):
  - no obsoleto; codigo de barras numerico (8 a 14 digitos)
  - nombre
  - macros por 100 g completos y plausibles (kcal 0-900; proteinas, hidratos y grasa 0-100, suma <= 105)
  - al menos una tienda (stores_tags)
  - al menos un pais de mappings/regions.yml (zonas España, Latinoamerica o Europa)
"""
import sys
from pathlib import Path

import duckdb

sys.path.append(str(Path(__file__).resolve().parents[2]))  # raiz del repo: common/, objects/
from common import FOOD_PARQUET, REGIONS_YML, load_regions, n  # noqa: E402
from db import (count_any_zone, count_good, create_good, create_products, create_zones, fetch_country_counts,
                fetch_spain_store_counts, fetch_zone_counts)


def main() -> None:
    if not FOOD_PARQUET.exists():
        raise SystemExit(f"No existe {FOOD_PARQUET}. Descargalo con hf download (ver README).")

    conn = duckdb.connect()
    create_zones(conn, load_regions(REGIONS_YML))
    create_products(conn, FOOD_PARQUET)  # una fila por producto con lo que hace falta para decidir si esta bien creado
    create_good(conn)

    print(f"Fichero: {FOOD_PARQUET}\n")
    total = count_good(conn)
    steps = [
        ("Productos en el fichero", "true"),
        ("... no obsoletos, con barcode y nombre", "NOT obsolete AND has_barcode AND has_name"),
        ("... y con macros completos y plausibles", "NOT obsolete AND has_barcode AND has_name AND has_macros"),
        ("... y con tienda", "NOT obsolete AND has_barcode AND has_name AND has_macros AND has_store"),
    ]
    for label, where in steps:
        count = count_good(conn, where)
        print(f"{label:<46}{n(count):>12}  ({count / total:6.1%})")

    base = "NOT obsolete AND has_barcode AND has_name AND has_macros AND has_store"
    print("\nBien creados (barcode, nombre, macros y tienda) por zona; un producto puede estar en varias:")
    for zone, count in fetch_zone_counts(conn, base):
        print(f"  {zone:<16}{n(count):>10}")
    print(f"  {'Total (sin repetir)':<16}{n(count_any_zone(conn, base)):>10}")

    print("\nPor pais (los 25 con mas productos):")
    for country, count in fetch_country_counts(conn, base):
        print(f"  {country:<26}{n(count):>10}")

    # OFF guarda las tiendas como texto libre: se agrupan por nombre en minusculas
    print("\nTiendas en España (las 20 con mas productos, agrupadas por minusculas):")
    for store, count in fetch_spain_store_counts(conn, base):
        print(f"  {store:<26}{n(count):>10}")


if __name__ == "__main__":
    main()
