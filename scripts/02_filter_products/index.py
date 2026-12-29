# /// script
# requires-python = ">=3.10"
# dependencies = ["duckdb", "pyyaml"]
# ///
"""Aplica el criterio de calidad a los productos de Open Food Facts (OFF) y limpia sus campos.

Lee la base de DuckDB (tabla src) que dejan parquet_to_duckdb (carga mensual) o jsongz_to_duckdb (deltas diarios de OFF)
y escribe un parquet limpio. Solo lee y escribe ficheros: no toca la base de datos. Las reglas estan en rules/ (una por
fichero, numeradas, con su explicacion):

  - un producto solo se descarta por nombre (01), macros (02), marca (04), foto frontal (10) o tienda (12): sin nombre,
    sin kcal, proteinas, hidratos y grasa completos y plausibles (kcal 0-900; proteinas, hidratos y grasa entre 0 y 100
    y su suma <= 105 g por 100 g), sin marca, sin foto o sin ninguna tienda;
  - el resto de reglas (03, 05-09, 11) limpian un campo: si no cumple pasa a NULL y el producto se queda;
  - la tabla src ya trae solo productos no obsoletos, con barcode de 8 a 14 digitos y de un pais de mappings/regions.yml.

Salida (--output), una fila por producto: barcode, name, language, brand, quantity, serving_size, kcal, protein, carbs,
fat, sugars, fat_saturated, fiber, salt, nutriscore, nova, popularity, image_url (miniatura frontal de
images.openfoodfacts.org), region_tags (etiquetas OFF, p. ej. en:spain) y stores_tags (tiendas de OFF en crudo).
Las tiendas y las marcas NO se mapean aqui: son los pasos siguientes, scripts/03_map_stores/index.py y scripts/04_map_brands/index.py.

Ejemplos (desde la raiz del repo):
  uv run scripts/01_parquet_to_duckdb/index.py --input .open_food_facts/food.parquet --output /tmp/src.duckdb
  uv run scripts/01_jsongz_to_duckdb/index.py --input d1.json.gz --input d2.json.gz --output /tmp/src.duckdb
  uv run scripts/02_filter_products/index.py --input /tmp/src.duckdb --output /tmp/clean.parquet --report /tmp/report.txt
"""
import argparse
import sys
from pathlib import Path

import duckdb

sys.path.append(str(Path(__file__).resolve().parents[2]))  # raiz del repo: common/
from common import add_mapping_args, load_regions  # noqa: E402
from db import count_src, create_products, create_src, export_clean, fetch_region_counts  # noqa: E402
from report import report_lines, write_report  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--input", required=True,
                    help="base de DuckDB con la tabla src, de parquet_to_duckdb o jsongz_to_duckdb")
    ap.add_argument("--output", required=True, help="parquet limpio")
    ap.add_argument("--report", required=True, help="informe del embudo y los paises")
    add_mapping_args(ap)
    args = ap.parse_args()

    if not Path(args.input).exists():
        raise SystemExit(f"No existe {args.input}")
    regions = load_regions(args.regions)
    zone_tags = [r["tag"] for r in regions]

    conn = duckdb.connect()

    # 1. Filas comunes (tabla src) de la base que dejaron parquet_to_duckdb o jsongz_to_duckdb
    create_src(conn, args.input)
    in_zone = count_src(conn)

    # 2. Calidad y limpieza de campos (rules/): una sola consulta
    create_products(conn, zone_tags)

    # 3. Escritura
    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    kept = export_clean(conn, out)

    # 4. Informe: el embudo y los paises de los cargados
    zone_of = {r["tag"]: r.get("zone", "") for r in regions}
    region_counts = [(tag, zone_of.get(tag, ""), n) for tag, n in fetch_region_counts(conn, out)]
    summary, details = report_lines(args.input, in_zone, kept, region_counts)
    write_report(args.report, summary + details)

    print("\n".join(summary))
    print(f"Informe: {args.report}\nSalida: {out}")
    if kept == 0:
        print("No queda ningun producto que cargar (no es un error)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
