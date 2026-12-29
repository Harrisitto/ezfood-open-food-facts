"""Una tanda de la carga de productos: su propia transaccion (staging, upsert y relaciones), que termina con commit."""
from pg import (copy_rows, create_stg_markets, create_stg_products, create_stg_regions, delete_stale_product_relations,
                insert_product_relations, upsert_products, analyze_stg)

COLUMNS = (
    "barcode, name, language, brand, brand_id, quantity, serving_size, kcal, protein, carbs, fat, sugars, "
    "fat_saturated, fiber, salt, nutriscore, nova, popularity, "
    "image_front_url"
)
UPDATE_COLUMNS = [c.strip() for c in COLUMNS.split(",")][1:]
# Supabase corta cada sentencia a los pocos minutos (statement_timeout): una tanda es corta, pero el trigger y el indice
# de busqueda de products corren por fila. SET LOCAL vale solo hasta el commit: se repite en cada tanda.
STATEMENT_TIMEOUT = "30min"


def begin(cur) -> None:
    """Prepara la transaccion que empieza: limite de tiempo por sentencia."""
    cur.execute(f"SET LOCAL statement_timeout = '{STATEMENT_TIMEOUT}'")


def load_batch(cur, rows: list, region_id: dict, market_id: dict, brand_id: dict) -> tuple[int, int, int]:
    """Sube las filas (las de fetch_clean_rows) a products, product_regions y product_markets; no hace commit.
    Devuelve (productos insertados o actualizados, relaciones nuevas, relaciones borradas)."""
    create_stg_products(cur)
    create_stg_regions(cur)
    create_stg_markets(cur)
    prod, reg, mkt = [], [], []
    for row in rows:
        prod.append((*row[:4], brand_id.get(row[4]), *row[5:19]))
        reg.extend((row[0], region_id[t]) for t in sorted(set(row[19])))
        mkt.extend((row[0], market_id[k]) for k in sorted(set(row[20])))
    # una conexion solo admite un COPY a la vez: uno tras otro
    for target, data in ((f"stg ({COLUMNS})", prod), ("stg_regions", reg), ("stg_markets", mkt)):
        copy_rows(cur, target, data)
    analyze_stg(cur)  # sin estadisticas el planificador elige mal en los IN / NOT EXISTS contra stg
    upserted = upsert_products(cur, COLUMNS, UPDATE_COLUMNS)
    added = removed = 0
    # Relaciones de cada producto de la tanda: se borran las que sobran y se insertan las que faltan
    for table, col, stg in (("product_regions", "region_id", "stg_regions"), ("product_markets", "market_id", "stg_markets")):
        removed += delete_stale_product_relations(cur, table, col, stg)
        added += insert_product_relations(cur, table, col, stg)
    return upserted, added, removed
