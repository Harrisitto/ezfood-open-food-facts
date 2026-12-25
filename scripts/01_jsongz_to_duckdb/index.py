# /// script
# requires-python = ">=3.10"
# dependencies = ["duckdb", "pyyaml"]
# ///
"""Convierte los deltas diarios de Open Food Facts (.json.gz) en una base de DuckDB.

Lee uno o varios .json.gz de OFF (JSON Lines comprimido con gzip, un producto por linea) y escribe una base de DuckDB (--output, un fichero .duckdb) con la tabla `src`: una fila por producto
(el ultimo modificado), solo los no obsoletos, con barcode numerico de 8 a 14 digitos y de un pais de
mappings/regions.yml. Las columnas son las mismas para parquet y .json.gz (code, name, language, brands, quantity,
serving_size, kcal, protein, carbs, fat, sugars, fat_saturated, fiber, salt, nutriscore_grade, nova_group,
popularity_key, stores_tags, countries_tags, front), de modo que
scripts/02_filter_products/index.py las lee igual venga de donde venga. No aplica el criterio de calidad ni
toca la base de datos de Postgres.

Ejemplo (desde la raiz del repo):
  uv run scripts/01_jsongz_to_duckdb/index.py --input d1.json.gz --input d2.json.gz --output /tmp/src.duckdb
"""
import argparse
import sys
from pathlib import Path

import duckdb

sys.path.append(str(Path(__file__).resolve().parents[2]))  # raiz del repo: common/
from common import add_mapping_args, load_regions  # noqa: E402
from db import count_src, create_src  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--input", action="append", required=True, help="delta diario .json.gz (repetible)")
    ap.add_argument("--output", required=True, help="base de DuckDB que se crea (se sobrescribe si existe)")
    add_mapping_args(ap)
    args = ap.parse_args()

    for f in args.input:
        if not Path(f).exists():
            raise SystemExit(f"No existe {f}")
    zone_tags = [r["tag"] for r in load_regions(args.regions)]

    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.unlink(missing_ok=True)
    conn = duckdb.connect(str(out))

    # 1. Filas comunes de los dos formatos; un producto por barcode (el ultimo modificado)
    create_src(conn, args.input, zone_tags)
    total = count_src(conn)
    conn.close()

    if total == 0:
        print("No hay productos nuevos que procesar")
    return 0


if __name__ == "__main__":
    sys.exit(main())
