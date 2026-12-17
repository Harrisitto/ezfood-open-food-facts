# /// script
# requires-python = ">=3.10"
# dependencies = ["duckdb", "pyyaml", "psycopg[binary]>=3.1"]
# ///
"""Carga en Postgres el parquet limpio que genera scripts/build_clean/index.py. Idempotente: se puede repetir sin duplicar.

  1. all_regions: crea las de mappings/regions.yml que falten (se buscan por name->>'en').
  2. all_markets: crea los de mappings/markets.yml que falten (se buscan por name).
  3. all_market_regions: un supermercado opera en los paises donde tiene >= --min-pair-products productos
     (y siempre en su pais con mas productos). Solo anade; no borra.
  4. all_brands_off: crea las marcas con brand_key que falten (se buscan por key).
  5. products: upsert por barcode (solo toca las filas que cambian, para no mover updated_at en vano), y sus
     product_regions / product_markets: borra las relaciones que sobran e inserta las que faltan.

No borra productos: los que dejan de cumplir el criterio se quedan. --prune los borra (solo con cargas COMPLETAS,
nunca con deltas diarios) y lo que dependa de ellos (ingredient_options) se borra en cascada.

Conexion: public_open_food_facts y public_recipes no estan en api.schemas, asi que la API REST (SUPABASE_URL +
SUPABASE_SERVICE_ROLE_KEY) no llega a ellos: se conecta directo a Postgres con SUPABASE_DB_URL (o --db-url), p. ej.
postgresql://postgres:postgres@127.0.0.1:54322/postgres en local. Hace falta un rol que escriba en public_recipes
(service_role no tiene permisos sobre all_regions/all_markets/all_market_regions).

Uso:  uv run scripts/load/index.py --input /tmp/clean.parquet [--dry-run] [--prune]
"""
import argparse
import json
import os
import sys
from pathlib import Path

import duckdb
import psycopg

sys.path.append(str(Path(__file__).resolve().parents[2]))  # raiz del repo: common/, objects/
from common import add_mapping_args, create_clean_view, load_brands, load_markets, load_regions  # noqa: E402
from db import fetch_clean_rows, fetch_market_region_pairs, fetch_used_brands, fetch_used_markets
from pg import (analyze_stg, copy_rows, count_products_not_in_stg, create_stg_markets, create_stg_products, create_stg_regions,
                delete_products_not_in_stg, delete_stale_product_relations, fetch_brand_id, fetch_market_id,
                fetch_region_id, insert_brand, insert_market, insert_market_region, insert_product_relations,
                insert_region, upsert_products)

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


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--input", required=True, help="parquet de scripts/build_clean/index.py")
    ap.add_argument("--db-url", default=os.environ.get("SUPABASE_DB_URL"))
    add_mapping_args(ap)
    ap.add_argument("--min-pair-products", type=int, default=5)
    ap.add_argument("--prune", action="store_true", help="borra los productos que no estan en --input (solo cargas completas)")
    ap.add_argument("--dry-run", action="store_true", help="hace todo y deshace la transaccion")
    args = ap.parse_args()

    if not args.db_url:
        raise SystemExit("Falta SUPABASE_DB_URL (o --db-url). Ver la ayuda: la API REST no llega a estos esquemas.")
    if not Path(args.input).exists():
        raise SystemExit(f"No existe {args.input}")
    regions = load_regions(args.regions)
    markets = load_markets(args.markets)
    brands = load_brands(args.brands)

    duck = duckdb.connect()
    create_clean_view(duck, args.input)
    used_markets = fetch_used_markets(duck)
    used_brands = fetch_used_brands(duck)
    missing = (used_markets - set(markets)) | (used_brands - set(brands))
    if missing:
        raise SystemExit(f"--markets o --brands (por defecto mappings/markets.yml y mappings/brands.yml) no tienen estas claves del parquet (¿otros ficheros?): {sorted(missing)[:10]}")

    with psycopg.connect(args.db_url) as conn:
        cur = conn.cursor()
        # --- regiones, supermercados y marcas: se busca el id y, si falta, se crea
        region_id, created = get_or_create(
            [(r["tag"], r["name"]["en"], lambda r=r: insert_region(
                cur, json.dumps(r["name"], ensure_ascii=False), r["lat"], r["lon"], r["span"])) for r in regions],
            lambda name: fetch_region_id(cur, name))
        print(f"all_regions: {len(region_id)} ({created} creadas)")

        market_id, created = get_or_create(
            [(k, markets[k]["name"], lambda k=k: insert_market(cur, markets[k]["name"])) for k in sorted(used_markets)],
            lambda name: fetch_market_id(cur, name))
        print(f"all_markets: {len(market_id)} usados ({created} creados)")

        brand_id, created = get_or_create(
            [(k, k, lambda k=k: insert_brand(cur, k, brands[k]["name"])) for k in sorted(used_brands)],
            lambda key: fetch_brand_id(cur, key))
        print(f"all_brands: {len(brand_id)} usadas ({created} creadas)")

        # --- supermercado <-> region
        pairs = fetch_market_region_pairs(duck, args.min_pair_products)
        inserted = 0
        for market_key, region_tag in pairs:
            inserted += insert_market_region(cur, market_id[market_key], region_id[region_tag])
        print(f"all_market_regions: {len(pairs)} pares ({inserted} nuevos)")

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

        # Relaciones de cada producto del parquet: se borran las que sobran y se insertan las que faltan
        for table, col, stg in (("product_regions", "region_id", "stg_regions"), ("product_markets", "market_id", "stg_markets")):
            removed = delete_stale_product_relations(cur, table, col, stg)
            added = insert_product_relations(cur, table, col, stg)
            print(f"{table}: {added} nuevas, {removed} borradas")

        if args.prune:
            print(f"products: {delete_products_not_in_stg(cur)} borrados (--prune)")
        else:
            print(f"products: {count_products_not_in_stg(cur)} en la base que no estan en este parquet (no se borra nada)")

        if args.dry_run:
            conn.rollback()
            print("--dry-run: transaccion deshecha")
        else:
            conn.commit()
    return 0


if __name__ == "__main__":
    sys.exit(main())
