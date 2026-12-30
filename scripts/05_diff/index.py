# /// script
# requires-python = ">=3.10"
# dependencies = ["duckdb", "pyyaml", "psycopg[binary]>=3.1"]
# ///
"""Compara el parquet de scripts/04_map_brands/index.py con lo que ya hay en Postgres y deja solo lo que hay que subir.

Escribe en --output los productos NUEVOS o CAMBIADOS (mismas 21 columnas que la entrada, es lo que lee
scripts/06_load/index.py) y, con --full, en --retire-output los barcode que hay que retirar. Solo LEE de Postgres:
nunca escribe, asi que no hace falta --dry-run.

Un producto cambia si no esta en la base, si difiere cualquier columna que escribe la carga (nombre, macros, marca...),
si sus regiones o tiendas son otras, o si esta retirado o no es de OFF (la carga lo dejaria publicado y 'off').

Sin --full (deltas) solo se leen de la base los productos del parquet: no se baja la tabla. Con --full (el parquet es el
catalogo completo) se baja entera y, ademas, se piden retirar los productos de OFF publicados que el parquet ya no trae
(salvo los de la app y los tocados hace menos de --grace-days: el volcado puede ser mas viejo que los deltas). Si
habria que retirar mas de --max-retired-pct de los publicados, falla sin escribir nada (fichero incompleto).

Si se equivoca, lo hace por exceso (sube de mas), nunca por defecto: una diferencia de formato solo cuesta filas extra.

Conexion: SUPABASE_DB_URL o --db-url (ver scripts/06_load/index.py).

Ejemplo (desde la raiz del repo):
  uv run scripts/05_diff/index.py --input /tmp/mapped.parquet --output /tmp/changes.parquet --report /tmp/diff.txt
  uv run scripts/05_diff/index.py --input /tmp/mapped.parquet --output /tmp/changes.parquet --report /tmp/diff.txt \
      --full --retire-output /tmp/retired.parquet
"""
import argparse
import os
import sys
import tempfile
from pathlib import Path

import duckdb
import psycopg

sys.path.append(str(Path(__file__).resolve().parents[2]))  # raiz del repo: common/
from common import add_mapping_args, create_clean_view, load_regions, name_session  # noqa: E402
from db import (count_changes, count_published, count_rows, create_changes, create_db_tables,  # noqa: E402
                create_macros, create_regions, create_retired, export_changes, export_retired)
from pg import export_markets, export_products, export_regions  # noqa: E402
from report import report_lines, write_report  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--input", required=True, help="parquet de scripts/04_map_brands/index.py")
    ap.add_argument("--output", required=True, help="parquet con los productos nuevos o cambiados")
    ap.add_argument("--report", required=True, help="informe del diff")
    ap.add_argument("--db-url", default=os.environ.get("SUPABASE_DB_URL"))
    add_mapping_args(ap)
    ap.add_argument("--full", action="store_true",
                    help="el parquet es el catalogo completo: baja toda la tabla y calcula los productos a retirar; "
                         "nunca con deltas")
    ap.add_argument("--retire-output", help="con --full: parquet (columna barcode) con los productos a retirar")
    ap.add_argument("--max-retired-pct", type=float, default=10,
                    help="con --full, si habria que retirar mas de este %% de los productos publicados, falla")
    ap.add_argument("--grace-days", type=int, default=7, help="con --full, no se retira lo tocado hace menos dias")
    args = ap.parse_args()

    if args.full != bool(args.retire_output):
        ap.error("--full y --retire-output van juntos")
    if not args.db_url:
        raise SystemExit("Falta SUPABASE_DB_URL (o --db-url).")
    if not Path(args.input).exists():
        raise SystemExit(f"No existe {args.input}")

    duck = duckdb.connect()
    create_clean_view(duck, args.input)
    total = count_rows(duck, "clean")
    if args.full and total == 0:
        raise SystemExit("--full con un parquet vacio retiraria todos los productos: no se hace nada")
    create_regions(duck, load_regions(args.regions))
    create_macros(duck)

    # 1. Lo que hay en la base: solo lectura, a ficheros CSV (un COPY de salida por tabla)
    print("Conectando a Postgres...", flush=True)
    with tempfile.TemporaryDirectory() as tmp, psycopg.connect(args.db_url, connect_timeout=30) as conn:
        conn.read_only = True
        cur = conn.cursor()
        name_session(cur)
        cur.execute("SET LOCAL statement_timeout = '30min'")
        barcodes = None if args.full else [b for (b,) in duck.execute("SELECT barcode FROM clean").fetchall()]
        csvs = {"products": Path(tmp) / "products.csv", "regions": Path(tmp) / "regions.csv",
                "markets": Path(tmp) / "markets.csv"}
        export_products(cur, csvs["products"], barcodes, args.grace_days)
        export_regions(cur, csvs["regions"], barcodes)
        export_markets(cur, csvs["markets"], barcodes)
        create_db_tables(duck, csvs)

    # 2. Que es nuevo, que cambia y (con --full) que hay que retirar
    create_changes(duck)
    changes, new = count_changes(duck)
    published = retired = 0
    if args.full:
        create_retired(duck)
        published, retired = count_published(duck), count_rows(duck, "retired")
        if retired > published * args.max_retired_pct / 100:
            raise SystemExit(
                f"Habria que retirar {retired} de {published} productos publicados ({100 * retired / published:.1f} %, "
                f"limite {args.max_retired_pct:g} %): el parquet puede estar incompleto. No se ha escrito nada; si es "
                "correcto, subir --max-retired-pct.")

    # 3. Escritura
    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    export_changes(duck, out)
    if args.full:
        export_retired(duck, Path(args.retire_output))

    # 4. Informe
    summary = report_lines(args.input, total, new, changes - new, args.full, published, retired)
    write_report(args.report, summary)
    print("\n".join(summary))
    print(f"Informe: {args.report}\nSalida: {out} ({changes} filas)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
