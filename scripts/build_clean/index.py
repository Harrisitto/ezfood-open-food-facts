# /// script
# requires-python = ">=3.10"
# dependencies = ["duckdb", "pyyaml"]
# ///
"""Limpia y mapea productos de Open Food Facts (OFF) ANTES de llegar a Postgres.

Lee .parquet (carga mensual) o .json.gz (deltas diarios de OFF), aplica el criterio de calidad de
common/quality.py, mapea paises (mappings/regions.yml) y tiendas (mappings/markets.yml) y escribe un parquet limpio que carga
scripts/load/index.py. Solo lee los ficheros de entrada: no toca la base de datos.

Criterio (un producto entra si cumple todo):
  - no obsoleto; barcode numerico de 8 a 14 digitos (text: puede empezar por cero)
  - nombre; kcal 0-900; proteinas, hidratos y grasa entre 0 y 100 y su suma <= 105 g por 100 g
  - al menos un pais de mappings/regions.yml y al menos una tienda que mapee a mappings/markets.yml
Lo que no mapea se descarta y sale en el informe (--report), ordenado por numero de productos.

Tiendas: se normaliza el nombre (minusculas, sin tildes, sin https://www., sin .com/.fr, sin espacios, guiones ni
signos). mappings/markets.yml dice que claves normalizadas son un supermercado (y que alias se unen a el). Si no existe, o con
--propose-markets, se propone: una entrada por clave con >= --min-products productos (las ya escritas se respetan).

Marcas: igual con mappings/brands.yml (all_brands), pero con --min-brand-products (por defecto 1: todas las marcas con
clave). Solo las marcas que no estan en brands.yml dejan brand_key en null y el texto queda en brand.

Salida (--output), una fila por producto: barcode, name, language, brand, brand_key, quantity, serving_size, kcal, protein, carbs,
fat, sugars, fat_saturated, fiber, salt, nutriscore, nova, popularity, image_url (miniatura frontal de images.openfoodfacts.org, o null), region_tags (etiquetas OFF, p. ej. en:spain) y
market_keys (claves de mappings/markets.yml); brand_key, en mappings/brands.yml. scripts/load/index.py las convierte en ids.

Ejemplos (desde la raiz del repo):
  uv run scripts/build_clean/index.py --input .open_food_facts/food.parquet --output /tmp/clean.parquet --report /tmp/report.txt
  uv run scripts/build_clean/index.py --input-format jsonl-gz --input d1.json.gz --input d2.json.gz --output ... --report ...
"""
import argparse
import sys
from pathlib import Path

import duckdb

sys.path.append(str(Path(__file__).resolve().parents[2]))  # raiz del repo: common/, objects/
from common import add_mapping_args, load_regions  # noqa: E402
from db import (count_parquet, count_products, count_products_with_store, count_src, count_unmapped_products,
                create_key_map, create_product_brand_keys, create_product_brands, create_product_markets,
                create_product_stores, create_products, create_src, create_zones, export_clean,
                fetch_region_counts, fetch_unmapped_stores)
from catalog import sync_catalog  # noqa: E402
from report import report_lines, write_report  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--input", action="append", required=True, help="fichero de entrada (repetible)")
    ap.add_argument("--input-format", choices=["parquet", "jsonl-gz"], default="parquet")
    ap.add_argument("--output", required=True, help="parquet limpio")
    ap.add_argument("--report", required=True, help="informe de tiendas sin mapear")
    add_mapping_args(ap)
    ap.add_argument("--propose", action="store_true",
                    help="(re)generar mappings/markets.yml y mappings/brands.yml: anade las claves nuevas con >= --min-products, sin tocar las existentes (las marcas, con >= --min-brand-products)")
    ap.add_argument("--propose-markets", action="store_true", help="solo mappings/markets.yml")
    ap.add_argument("--min-products", type=int, default=20, help="minimo de productos por supermercado")
    ap.add_argument("--min-brand-products", type=int, default=1, help="minimo de productos por marca (1 = todas)")
    args = ap.parse_args()

    for f in args.input:
        if not Path(f).exists():
            raise SystemExit(f"No existe {f}")
    regions = load_regions(args.regions)
    zone_tags = [r["tag"] for r in regions]
    markets_path = Path(args.markets)
    brands_path = Path(args.brands)
    propose_markets = args.propose or args.propose_markets or not markets_path.exists()
    propose_brands = args.propose or not brands_path.exists()

    conn = duckdb.connect()
    create_zones(conn, regions)

    # 1. Filas comunes de los dos formatos; un producto por barcode (el ultimo modificado)
    create_src(conn, args.input_format, args.input, zone_tags)
    in_zone = count_src(conn)

    # 2. Calidad: campos como los espera el CHECK de products (lo que no cumple un campo opcional pasa a NULL)
    create_products(conn, zone_tags)
    good = count_products(conn)
    with_store = count_products_with_store(conn)

    # 3. Una fila por (producto, tienda) con la clave normalizada y el texto original
    create_product_stores(conn)

    # 4. mappings/markets.yml y mappings/brands.yml: propuesta (supermercados con >= min_products, marcas con >= min_brand_products) o el que ya hay
    create_product_brands(conn)
    market_existing = sync_catalog(conn, "ps", markets_path, "markets", "Supermercados", "all_markets",
                                   propose_markets, args.min_products)
    brand_existing = sync_catalog(conn, "pb", brands_path, "brands", "Marcas", "all_brands",
                                  propose_brands, args.min_brand_products)
    create_key_map(conn, "market_map", market_existing)
    create_key_map(conn, "brand_map", brand_existing)

    # 5. Mapeo y escritura
    create_product_markets(conn)
    create_product_brand_keys(conn)
    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    export_clean(conn, out)
    kept = count_parquet(conn, out)

    # 6. Informe: lo que no se ha mapeado, ordenado por numero de productos
    unmapped = fetch_unmapped_stores(conn)
    total_unmapped = count_unmapped_products(conn)
    summary, details = report_lines(args.input_format, len(args.input), in_zone, good, with_store, kept, total_unmapped,
                         fetch_region_counts(conn, out), unmapped)
    write_report(args.report, summary + details)

    print("\n".join(summary))
    print(f"Informe: {args.report}\nSalida: {out}")
    if kept == 0:
        print("AVISO: no queda ningun producto", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
