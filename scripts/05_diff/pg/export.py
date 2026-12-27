"""Lectura de las tablas de productos a ficheros CSV (COPY ... TO STDOUT, en streaming: no se carga nada en memoria).

barcodes=None lee la tabla entera; con una lista, solo esos productos."""
from pathlib import Path


def _copy_csv(cur, query: str, params: tuple, out: Path) -> None:
    with cur.copy(f"COPY ({query}) TO STDOUT WITH (FORMAT csv, HEADER)", params) as copy, open(out, "wb") as f:
        for chunk in copy:
            f.write(chunk)


def _where(column: str, barcodes) -> tuple[str, tuple]:
    return ("", ()) if barcodes is None else (f"WHERE {column} = ANY(%s)", (barcodes,))


def export_products(cur, out: Path, barcodes, grace_days: int) -> None:
    """Productos con las columnas que escribe la carga; la marca como clave (all_brands.key) y `recent` (se toco hace
    menos de grace_days: no se retira)."""
    where, params = _where("p.barcode", barcodes)
    _copy_csv(cur, f"""
        SELECT p.barcode, p.name::text AS name, p.language, p.brand, b.key AS brand_key, p.quantity, p.serving_size,
               p.kcal, p.protein, p.carbs, p.fat, p.sugars, p.fat_saturated, p.fiber, p.salt, p.nutriscore, p.nova,
               p.popularity, p.image_front_url, p.origin, p.status::text AS status,
               (p.updated_at >= now() - make_interval(days => {int(grace_days)})) AS recent
        FROM public_open_food_facts.products p
        LEFT JOIN public_open_food_facts.all_brands b ON b.id = p.brand_id {where}""", params, out)


def export_regions(cur, out: Path, barcodes) -> None:
    """(barcode, name_en): la region de cada producto por su nombre en ingles (el que busca la carga)."""
    where, params = _where("pr.barcode", barcodes)
    _copy_csv(cur, f"""
        SELECT pr.barcode, r.name->>'en' AS name_en
        FROM public_open_food_facts.product_regions pr JOIN public_recipes.all_regions r ON r.id = pr.region_id
        {where}""", params, out)


def export_markets(cur, out: Path, barcodes) -> None:
    """(barcode, market): la tienda de cada producto por su nombre (= la clave)."""
    where, params = _where("pm.barcode", barcodes)
    _copy_csv(cur, f"""
        SELECT pm.barcode, m.name AS market
        FROM public_open_food_facts.product_markets pm JOIN public_recipes.all_markets m ON m.id = pm.market_id
        {where}""", params, out)
