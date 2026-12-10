# /// script
# requires-python = ">=3.10"
# dependencies = ["duckdb", "pyyaml", "psycopg[binary]>=3.1"]
# ///
"""Carga en Postgres el parquet limpio que genera build_clean.py. Idempotente: se puede repetir sin duplicar.

  1. all_regions: crea las de regions.yml que falten (se buscan por name->>'en').
  2. all_markets: crea los de markets.yml que falten (se buscan por name).
  3. all_market_regions: un supermercado opera en los paises donde tiene >= --min-pair-products productos
     (y siempre en su pais con mas productos). Solo anade; no borra.
  4. all_brands: crea las marcas con brand_key que falten (se buscan por key).
  5. products: upsert por barcode (solo toca las filas que cambian, para no mover updated_at en vano), y sus
     product_regions / product_markets: borra las relaciones que sobran e inserta las que faltan.

No borra productos: los que dejan de cumplir el criterio se quedan. --prune los borra (solo con cargas COMPLETAS,
nunca con deltas diarios) y lo que dependa de ellos (ingredient_options) se borra en cascada.

Conexion: public_open_food_facts y public_recipes no estan en api.schemas, asi que la API REST (SUPABASE_URL +
SUPABASE_SERVICE_ROLE_KEY) no llega a ellos: se conecta directo a Postgres con SUPABASE_DB_URL (o --db-url), p. ej.
postgresql://postgres:postgres@127.0.0.1:54322/postgres en local. Hace falta un rol que escriba en public_recipes
(service_role no tiene permisos sobre all_regions/all_markets/all_market_regions).

Uso:  uv run load.py --input /tmp/clean.parquet [--dry-run] [--prune]
"""
import argparse
import os
import sys
from pathlib import Path

import duckdb
import psycopg
import yaml

HERE = Path(__file__).resolve().parent
BATCH = 20_000
COLUMNS = (
    "barcode, name, language, brand, brand_id, quantity, serving_size, kcal, protein, carbs, fat, sugars, "
    "fat_saturated, fiber, salt, nutriscore, nova, popularity, "
    "image_front_url"
)
UPDATE_COLUMNS = [c.strip() for c in COLUMNS.split(",")][1:]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--input", required=True, help="parquet de build_clean.py")
    ap.add_argument("--db-url", default=os.environ.get("SUPABASE_DB_URL"))
    ap.add_argument("--markets", default=str(HERE / "markets.yml"))
    ap.add_argument("--brands", default=str(HERE / "brands.yml"))
    ap.add_argument("--regions", default=str(HERE / "regions.yml"))
    ap.add_argument("--min-pair-products", type=int, default=5)
    ap.add_argument("--prune", action="store_true", help="borra los productos que no estan en --input (solo cargas completas)")
    ap.add_argument("--dry-run", action="store_true", help="hace todo y deshace la transaccion")
    args = ap.parse_args()

    if not args.db_url:
        raise SystemExit("Falta SUPABASE_DB_URL (o --db-url). Ver la ayuda: la API REST no llega a estos esquemas.")
    if not Path(args.input).exists():
        raise SystemExit(f"No existe {args.input}")
    regions = yaml.safe_load((Path(args.regions)).read_text(encoding="utf-8"))["regions"]
    markets = yaml.safe_load(Path(args.markets).read_text(encoding="utf-8"))["markets"]
    brands = yaml.safe_load(Path(args.brands).read_text(encoding="utf-8"))["brands"]

    duck = duckdb.connect()
    duck.execute("CREATE VIEW clean AS SELECT * FROM read_parquet('" + args.input.replace("'", "''") + "')")
    total, = duck.execute("SELECT count(*) FROM clean").fetchone()
    used_markets = {k for (k,) in duck.execute("SELECT DISTINCT unnest(market_keys) FROM clean").fetchall()}
    used_brands = {k for (k,) in duck.execute("SELECT DISTINCT brand_key FROM clean WHERE brand_key IS NOT NULL").fetchall()}
    missing = (used_markets - set(markets)) | (used_brands - set(brands))
    if missing:
        raise SystemExit(f"markets.yml o brands.yml no tienen estas claves del parquet (¿otros ficheros?): {sorted(missing)[:10]}")

    with psycopg.connect(args.db_url) as conn:
        cur = conn.cursor()
        # --- regiones
        region_id = {}
        created = 0
        for r in regions:
            cur.execute("SELECT id FROM public_recipes.all_regions WHERE name->>'en' = %s ORDER BY id LIMIT 1", (r["name"]["en"],))
            row = cur.fetchone()
            if row is None:
                cur.execute(
                    "INSERT INTO public_recipes.all_regions (name, latitude, longitude, span) VALUES (%s::jsonb, %s, %s, %s) RETURNING id",
                    (yaml_json(r["name"]), r["lat"], r["lon"], r["span"]),
                )
                row = cur.fetchone()
                created += 1
            region_id[r["tag"]] = row[0]
        print(f"all_regions: {len(region_id)} ({created} creadas)")

        # --- supermercados
        market_id = {}
        created = 0
        for key in sorted(used_markets):
            name = markets[key]["name"]
            cur.execute("SELECT id FROM public_recipes.all_markets WHERE name = %s ORDER BY id LIMIT 1", (name,))
            row = cur.fetchone()
            if row is None:
                cur.execute("INSERT INTO public_recipes.all_markets (name) VALUES (%s) RETURNING id", (name,))
                row = cur.fetchone()
                created += 1
            market_id[key] = row[0]
        print(f"all_markets: {len(market_id)} usados ({created} creados)")

        # --- marcas
        brand_id = {}
        created = 0
        for (key,) in duck.execute("SELECT DISTINCT brand_key FROM clean WHERE brand_key IS NOT NULL ORDER BY 1").fetchall():
            cur.execute("SELECT id FROM public_recipes.all_brands WHERE key = %s", (key,))
            row = cur.fetchone()
            if row is None:
                cur.execute("INSERT INTO public_recipes.all_brands (key, name) VALUES (%s, %s) RETURNING id",
                            (key, brands[key]["name"]))
                row = cur.fetchone()
                created += 1
            brand_id[key] = row[0]
        print(f"all_brands: {len(brand_id)} usadas ({created} creadas)")

        # --- supermercado <-> region
        pairs = duck.execute(
            """
            WITH x AS (SELECT barcode, unnest(market_keys) AS market_key FROM clean),
                 y AS (SELECT barcode, unnest(region_tags) AS region_tag FROM clean),
                 c AS (SELECT market_key, region_tag, count(*) AS n FROM x JOIN y USING (barcode) GROUP BY 1, 2)
            SELECT market_key, region_tag FROM c
            WHERE n >= ? OR n = (SELECT max(n) FROM c c2 WHERE c2.market_key = c.market_key)
            """,
            [args.min_pair_products],
        ).fetchall()
        inserted = 0
        for market_key, region_tag in pairs:
            cur.execute(
                "INSERT INTO public_recipes.all_market_regions (market_id, region_id) VALUES (%s, %s) ON CONFLICT DO NOTHING",
                (market_id[market_key], region_id[region_tag]),
            )
            inserted += cur.rowcount
        print(f"all_market_regions: {len(pairs)} pares ({inserted} nuevos)")

        # --- productos: staging por COPY y un upsert que solo toca lo que cambia
        cur.execute(
            """
            CREATE TEMP TABLE stg (LIKE public_open_food_facts.products INCLUDING DEFAULTS) ON COMMIT DROP
            """
        )
        cur.execute("ALTER TABLE stg DROP COLUMN created_at, DROP COLUMN updated_at")
        cur.execute("CREATE TEMP TABLE stg_regions (barcode text, region_id smallint) ON COMMIT DROP")
        cur.execute("CREATE TEMP TABLE stg_markets (barcode text, market_id smallint) ON COMMIT DROP")
        res = duck.execute(
            """
            SELECT barcode, name, language, brand, brand_key, quantity, serving_size, kcal, protein, carbs, fat, sugars,
                   fat_saturated, fiber, salt, nutriscore, nova, popularity, image_url, region_tags, market_keys
            FROM clean ORDER BY barcode
            """
        )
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
                with cur.copy(f"COPY {target} FROM STDIN") as copy:
                    for r in data:
                        copy.write_row(r)
            loaded += len(rows)
        cur.execute(
            f"""
            INSERT INTO public_open_food_facts.products ({COLUMNS})
            SELECT {COLUMNS} FROM stg
            ON CONFLICT (barcode) DO UPDATE SET
                {", ".join(f"{c} = EXCLUDED.{c}" for c in UPDATE_COLUMNS)}
            WHERE ({", ".join("products." + c for c in UPDATE_COLUMNS)})
                  IS DISTINCT FROM ({", ".join("EXCLUDED." + c for c in UPDATE_COLUMNS)})
            """
        )
        print(f"products: {loaded} en el parquet, {cur.rowcount} insertados o actualizados (el resto, sin cambios)")

        # Relaciones de cada producto del parquet: se borran las que sobran y se insertan las que faltan
        for table, col in (("product_regions", "region_id"), ("product_markets", "market_id")):
            stg = "stg_regions" if col == "region_id" else "stg_markets"
            cur.execute(
                f"""
                DELETE FROM public_open_food_facts.{table} t
                WHERE t.barcode IN (SELECT barcode FROM stg)
                  AND NOT EXISTS (SELECT 1 FROM {stg} s WHERE s.barcode = t.barcode AND s.{col} = t.{col})
                """
            )
            removed = cur.rowcount
            cur.execute(
                f"""
                INSERT INTO public_open_food_facts.{table} (barcode, {col})
                SELECT barcode, {col} FROM {stg} ON CONFLICT DO NOTHING
                """
            )
            print(f"{table}: {cur.rowcount} nuevas, {removed} borradas")

        if args.prune:
            cur.execute(
                "DELETE FROM public_open_food_facts.products p WHERE NOT EXISTS (SELECT 1 FROM stg s WHERE s.barcode = p.barcode)"
            )
            print(f"products: {cur.rowcount} borrados (--prune)")
        else:
            cur.execute(
                "SELECT count(*) FROM public_open_food_facts.products p WHERE NOT EXISTS (SELECT 1 FROM stg s WHERE s.barcode = p.barcode)"
            )
            print(f"products: {cur.fetchone()[0]} en la base que no estan en este parquet (no se borra nada)")

        if args.dry_run:
            conn.rollback()
            print("--dry-run: transaccion deshecha")
        else:
            conn.commit()
    return 0


def yaml_json(value: dict) -> str:
    import json

    return json.dumps(value, ensure_ascii=False)


if __name__ == "__main__":
    sys.exit(main())
