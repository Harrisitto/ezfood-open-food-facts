# /// script
# requires-python = ">=3.10"
# dependencies = ["duckdb", "pyyaml", "psycopg[binary]>=3.1"]
# ///
"""Carga en Postgres el parquet que genera scripts/05_diff/index.py (solo los productos nuevos o cambiados; con el de
scripts/04_map_brands/index.py tambien vale, pero carga todo). Idempotente: se puede repetir sin duplicar.

  1. all_regions: crea las de mappings/regions.yml que falten (se buscan por name->>'en').
  2. all_markets: crea las tiendas (market_keys) que falten (se buscan por name = la clave).
  3. all_brands: crea las marcas (brand_key) que falten (se buscan por key; name = la clave).
  4. products: upsert por barcode (solo toca las filas que cambian, para no mover updated_at en vano), y sus
     product_regions / product_markets: borra las relaciones que sobran e inserta las que faltan.
  5. all_market_regions (al final, con las relaciones ya en la base): un supermercado opera en los paises donde tiene
     >= --min-pair-products productos de TODO el catalogo (y siempre en su pais con mas productos). Solo anade.

No borra productos. Con --retire (parquet con una columna barcode, el que deja 05_diff con --full) retira los que
alli salen (status 'retired'); las comidas que los usan los conservan. No retira los que anadio la app (origin
'ezfood'). Un retirado que vuelve a salir en cualquier carga se publica de nuevo; y si uno de la app sale en el parquet,
se sobrescribe con los datos de OFF y pasa a origin 'off'. Un parquet vacio es valido (nada que cargar).

Conexion: public_open_food_facts y public_recipes no estan en api.schemas, asi que la API REST (SUPABASE_URL +
SUPABASE_SERVICE_ROLE_KEY) no llega a ellos: se conecta directo a Postgres con SUPABASE_DB_URL (o --db-url), p. ej.
postgresql://postgres:postgres@127.0.0.1:54322/postgres en local. Hace falta un rol que escriba en public_recipes
(service_role no tiene permisos sobre all_regions/all_markets/all_market_regions).

Uso:  uv run scripts/06_load/index.py --input /tmp/changes.parquet [--retire /tmp/retired.parquet] [--dry-run]
"""
import argparse
import json
import os
import sys
from pathlib import Path

import duckdb
import psycopg

sys.path.append(str(Path(__file__).resolve().parents[2]))  # raiz del repo: common/
from common import add_mapping_args, create_clean_view, load_regions  # noqa: E402
from db import fetch_clean_rows, fetch_used_brands, fetch_used_markets
from pg import (analyze_stg, copy_rows, create_stg_markets, create_stg_products, create_stg_regions,
                delete_stale_product_relations, fetch_brand_ids, fetch_market_ids, fetch_region_id, insert_brands,
                insert_market_regions, insert_markets, insert_product_relations, insert_region, retire_products,
                upsert_products)

BATCH = 20_000
COLUMNS = (
    "barcode, name, language, brand, brand_id, quantity, serving_size, kcal, protein, carbs, fat, sugars, "
    "fat_saturated, fiber, salt, nutriscore, nova, popularity, "
    "image_front_url"
)
UPDATE_COLUMNS = [c.strip() for c in COLUMNS.split(",")][1:]


def get_or_create(items: list[tuple], fetch_id) -> tuple[dict, int]:
    """items: (clave, valor de busqueda, funcion que crea y devuelve el id). Devuelve ({clave: id}, creados)."""
    ids, created = {}, 0
    for key, lookup, create in items:
        ids[key] = fetch_id(lookup)
        if ids[key] is None:
            ids[key] = create()
            created += 1
    return ids, created


def get_or_create_bulk(keys: list[str], fetch_ids, insert_missing) -> tuple[dict, int]:
    """Como get_or_create, pero con una consulta para buscar y otra para crear (no una por clave: por red son miles de
    viajes). fetch_ids(keys) y insert_missing(keys) devuelven {clave: id}. Devuelve ({clave: id}, creados)."""
    ids = fetch_ids(keys) if keys else {}
    missing = [k for k in keys if k not in ids]
    if missing:
        ids.update(insert_missing(missing))
    return ids, len(missing)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--input", required=True, help="parquet de scripts/05_diff/index.py")
    ap.add_argument("--retire", help="parquet con los barcode a retirar (--retire-output de 05_diff con --full)")
    ap.add_argument("--db-url", default=os.environ.get("SUPABASE_DB_URL"))
    add_mapping_args(ap)
    ap.add_argument("--min-pair-products", type=int, default=5)
    ap.add_argument("--dry-run", action="store_true", help="hace todo y deshace la transaccion")
    args = ap.parse_args()

    if not args.db_url:
        raise SystemExit("Falta SUPABASE_DB_URL (o --db-url). Ver la ayuda: la API REST no llega a estos esquemas.")
    for f in (args.input, args.retire):
        if f and not Path(f).exists():
            raise SystemExit(f"No existe {f}")
    regions = load_regions(args.regions)

    duck = duckdb.connect()
    create_clean_view(duck, args.input)
    used_markets = fetch_used_markets(duck)
    used_brands = fetch_used_brands(duck)

    print("Conectando a Postgres...", flush=True)
    with psycopg.connect(args.db_url, connect_timeout=30) as conn:
        cur = conn.cursor()
        # Supabase corta cada sentencia a los pocos minutos (statement_timeout) y el upsert de una carga completa tarda
        # mas (el trigger shared_search_text corre por fila): se sube a 3 h, solo dentro de esta transaccion (SET LOCAL
        # vale hasta el commit; si se parte la carga en varios commits, hay que repetirlo).
        cur.execute("SET LOCAL statement_timeout = '3h'")
        # --- regiones, supermercados y marcas: se busca el id y, si falta, se crea
        region_id, created = get_or_create(
            [(r["tag"], r["name"]["en"], lambda r=r: insert_region(
                cur, json.dumps(r["name"], ensure_ascii=False), r["lat"], r["lon"], r["span"])) for r in regions],
            lambda name: fetch_region_id(cur, name))
        print(f"all_regions: {len(region_id)} ({created} creadas)")

        market_id, created = get_or_create_bulk(
            sorted(used_markets), lambda ks: fetch_market_ids(cur, ks), lambda ks: insert_markets(cur, ks))
        print(f"all_markets: {len(market_id)} usados ({created} creados)")

        brand_id, created = get_or_create_bulk(
            sorted(used_brands), lambda ks: fetch_brand_ids(cur, ks), lambda ks: insert_brands(cur, ks))
        print(f"all_brands: {len(brand_id)} usadas ({created} creadas)")

        # --- productos: staging por COPY y un upsert que solo toca lo que cambia
        create_stg_products(cur)
        create_stg_regions(cur)
        create_stg_markets(cur)
        res = fetch_clean_rows(duck)
        loaded = 0
        while True:
            rows = res.fetchmany(BATCH)
            if not rows:
                break
            prod, reg, mkt = [], [], []
            for row in rows:
                prod.append((*row[:4], brand_id.get(row[4]), *row[5:19]))
                reg.extend((row[0], region_id[t]) for t in sorted(set(row[19])))
                mkt.extend((row[0], market_id[k]) for k in sorted(set(row[20])))
            # una conexion solo admite un COPY a la vez: uno tras otro
            for target, data in ((f"stg ({COLUMNS})", prod), ("stg_regions", reg), ("stg_markets", mkt)):
                copy_rows(cur, target, data)
            loaded += len(rows)
        analyze_stg(cur)  # sin estadisticas el planificador elige mal en los IN / NOT EXISTS contra stg
        upserted = upsert_products(cur, COLUMNS, UPDATE_COLUMNS)
        print(f"products: {loaded} en el parquet, {upserted} insertados o actualizados (el resto, sin cambios)")
        if args.retire:
            barcodes = [b for (b,) in duck.execute("SELECT barcode FROM read_parquet(?)", [args.retire]).fetchall()]
            print(f"products: {retire_products(cur, barcodes) if barcodes else 0} retirados de {len(barcodes)} pedidos")

        # Relaciones de cada producto del parquet: se borran las que sobran y se insertan las que faltan
        for table, col, stg in (("product_regions", "region_id", "stg_regions"), ("product_markets", "market_id", "stg_markets")):
            removed = delete_stale_product_relations(cur, table, col, stg)
            added = insert_product_relations(cur, table, col, stg)
            print(f"{table}: {added} nuevas, {removed} borradas")

        # --- supermercado <-> region: con las relaciones ya en la base, sobre todo el catalogo y no solo esta carga
        inserted = insert_market_regions(cur, sorted({market_id[m] for m in used_markets}), args.min_pair_products)
        print(f"all_market_regions: {inserted} pares nuevos")

        if args.dry_run:
            conn.rollback()
            print("--dry-run: transaccion deshecha")
        else:
            conn.commit()
    return 0


if __name__ == "__main__":
    sys.exit(main())
