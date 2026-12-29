# /// script
# requires-python = ">=3.10"
# dependencies = ["duckdb", "pyyaml"]
# ///
"""Convierte las tiendas de los productos limpios de Open Food Facts en claves normalizadas.

Lee el parquet que deja scripts/02_filter_products/index.py (--input) y escribe otro (--output) con las mismas filas y una
columna mas, market_keys (lista de claves, sin repetir); quita stores_tags. Solo lee ficheros: no toca la base de datos.

Las tiendas son OBLIGATORIAS, pero las exige scripts/02_filter_products (regla 12): este script nunca descarta un
producto, y si llegara uno sin tienda, market_keys quedaria vacio. No hay
mappings: cada tienda distinta es su propia clave (minusculas, sin tildes, sin https://www., sin .com/.fr, sin espacios,
guiones ni signos) y no se agrupan tiendas parecidas. El informe (--report) lista las claves con mas productos.
Las reglas estan en rules/ (una por fichero).

Ejemplo (desde la raiz del repo):
  uv run scripts/03_map_stores/index.py --input /tmp/clean.parquet --output /tmp/stores.parquet --report /tmp/stores.txt
"""
import argparse
import sys
from pathlib import Path

import duckdb

sys.path.append(str(Path(__file__).resolve().parents[2]))  # raiz del repo: common/
from db import (count_products, count_products_with_market, count_products_with_store, create_clean,  # noqa: E402
                create_product_markets, create_product_stores, export_mapped, fetch_top_stores)
from report import report_lines, write_report  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--input", required=True, help="parquet de scripts/02_filter_products/index.py")
    ap.add_argument("--output", required=True, help="parquet con market_keys")
    ap.add_argument("--report", required=True, help="informe de las tiendas mas frecuentes")
    args = ap.parse_args()

    if not Path(args.input).exists():
        raise SystemExit(f"No existe {args.input}")

    conn = duckdb.connect()

    # 1. El parquet limpio, y una fila por (producto, tienda) con su clave normalizada
    create_clean(conn, args.input)
    create_product_stores(conn)

    # 2. Las claves de cada producto, sin duplicados
    create_product_markets(conn)

    # 3. Escritura
    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    total = export_mapped(conn, out)

    # 4. Informe: las tiendas con mas productos
    summary, details = report_lines(args.input, count_products(conn), count_products_with_store(conn),
                                    count_products_with_market(conn), fetch_top_stores(conn))
    write_report(args.report, summary + details)

    print("\n".join(summary))
    print(f"Informe: {args.report}\nSalida: {out} ({total} filas)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
