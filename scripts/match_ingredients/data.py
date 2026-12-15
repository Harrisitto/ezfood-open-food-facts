"""Pasos 1-2: carga de ingredientes y productos, seleccion de ingredientes y embeddings de productos (con cache)."""
import html
import sys
from pathlib import Path

import duckdb
import numpy as np
import psycopg

from objects.index import Compare
from db import create_codes, fetch_categories, set_lambda_syntax
from pg import fetch_ingredients, fetch_products

LANGS = ["es", "en", "fr", "de", "pt"]


def load_data(db_url: str, food_parquet: Path | None):
    """(ingredientes, productos) de la base; a los productos se les anaden las categorias del parquet si existe."""
    with psycopg.connect(db_url) as conn, conn.cursor() as cur:
        ingredients = [
            {"id": r[0], "names": {l: r[1].get(l) for l in LANGS if r[1].get(l)}, "macros": [r[2], r[3], r[4], r[5]]}
            for r in fetch_ingredients(cur)
        ]
        products = [
            {"barcode": r[0], "name": html.unescape(r[1]), "brand": html.unescape(r[2] or ""), "macros": [r[3], r[4], r[5], r[6]], "cats": ""}
            for r in fetch_products(cur)
        ]
    if food_parquet and food_parquet.exists():
        conn = duckdb.connect()
        set_lambda_syntax(conn)
        create_codes(conn, [p["barcode"] for p in products])
        cats = fetch_categories(conn, food_parquet)
        for p in products:
            p["cats"] = html.unescape(cats.get(p["barcode"]) or "")
    else:
        print(f"aviso: sin {food_parquet}: se usan solo los nombres, sin categorias", file=sys.stderr)
    return ingredients, products


def select_ingredients(ingredients, wanted):
    """Los ingredientes pedidos (id o parte del nombre), sin repetir; sin `wanted`, todos. Sale si alguno no existe."""
    if not wanted:
        return ingredients
    out = []
    for w in wanted:
        if w.isdigit():
            hit = [i for i in ingredients if i["id"] == int(w)]
        else:
            hit = [i for i in ingredients if any(Compare.normalize(w) in Compare.normalize(n) for n in i["names"].values())]
        if not hit:
            sys.exit(f"ingrediente no encontrado: {w}")
        out += [h for h in hit if h not in out]
    return out


def product_embeddings(products, cache: Path, device: str):
    """Un embedding por producto (nombre + categorias); se guardan en `cache` y se reutilizan si no cambian."""
    f = cache / "products_e5small.npz"
    codes = np.array([p["barcode"] for p in products])
    raw = [p["name"] + (f" ({p['cats']})" if p["cats"] else "") for p in products]
    texts = [f"passage: {t}" for t in raw]  # clave de la cache (mismo formato que antes, no la invalida)
    if f.exists():
        z = np.load(f, allow_pickle=False)
        if len(z["codes"]) == len(codes) and (z["codes"] == codes).all() and (z["texts"] == np.array(texts)).all():
            return z["emb"].astype(np.float32)
    print(f"calculando embeddings de {len(texts):,} productos (solo la primera vez)...")
    out = Compare.embed(raw, {"kind": "passage", "device": device, "show_progress": True})
    cache.mkdir(parents=True, exist_ok=True)
    np.savez(f, codes=codes, texts=np.array(texts), emb=out.astype(np.float16))
    return out.astype(np.float16).astype(np.float32)  # igual que al leer la cache
