# /// script
# requires-python = ">=3.10"
# dependencies = ["duckdb", "pyyaml"]
# ///
"""Convierte la marca de los productos de Open Food Facts en una clave normalizada.

Lee el parquet que deja scripts/03_map_stores/index.py (--input) y escribe otro (--output) con las mismas filas y una
columna mas, brand_key, justo despues de brand: es el que lee scripts/05_diff/index.py. Solo lee ficheros: no toca la
base de datos.

La marca es OBLIGATORIA, pero la exige scripts/02_filter_products (regla 04): este script nunca descarta un producto, y
si llegara uno sin marca, brand_key seria NULL. No hay mappings: cada marca
distinta es su propia clave (la misma normalizacion que las tiendas) y no se agrupan marcas parecidas. El informe
(--report) lista las claves con mas productos. Las reglas estan en rules/ (una por fichero).

Ejemplo (desde la raiz del repo):
  uv run scripts/04_map_brands/index.py --input /tmp/stores.parquet --output /tmp/mapped.parquet --report /tmp/brands.txt
"""
import argparse
import sys
from pathlib import Path

import duckdb

sys.path.append(str(Path(__file__).resolve().parents[2]))  # raiz del repo: common/
from db import (count_products, count_products_with_brand, count_products_with_brand_key, create_clean,  # noqa: E402
                create_product_brand_keys, create_product_brands, export_mapped, fetch_top_brands)
from report import report_lines, write_report  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--input", required=True, help="parquet de scripts/03_map_stores/index.py")
    ap.add_argument("--output", required=True, help="parquet con brand_key")
    ap.add_argument("--report", required=True, help="informe de las marcas mas frecuentes")
    args = ap.parse_args()

    if not Path(args.input).exists():
        raise SystemExit(f"No existe {args.input}")

    conn = duckdb.connect()

    # 1. El parquet de entrada, y una fila por (producto, marca) con su clave normalizada
    create_clean(conn, args.input)
    create_product_brands(conn)

    # 2. La clave de cada producto
    create_product_brand_keys(conn)

    # 3. Escritura
    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    total = export_mapped(conn, out)

    # 4. Informe: las marcas con mas productos
    summary, details = report_lines(args.input, count_products(conn), count_products_with_brand(conn),
                                    count_products_with_brand_key(conn), fetch_top_brands(conn))
    write_report(args.report, summary + details)

    print("\n".join(summary))
    print(f"Informe: {args.report}\nSalida: {out} ({total} filas)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
