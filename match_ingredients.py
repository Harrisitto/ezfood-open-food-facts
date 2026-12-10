# /// script
# requires-python = ">=3.10"
# dependencies = ["duckdb", "psycopg[binary]>=3.1", "numpy", "torch", "sentence-transformers>=3"]
#
# [tool.uv.sources]
# torch = { index = "pytorch-cu126" }
#
# [[tool.uv.index]]
# name = "pytorch-cu126"
# url = "https://download.pytorch.org/whl/cu126"
# explicit = true
# ///
"""Propone enlaces ingrediente -> productos de Open Food Facts para public_open_food_facts.ingredient_options.

Por defecto NO escribe en la base: solo lee y deja ficheros en --out. Con --write inserta los enlaces "altos"
(ON CONFLICT DO NOTHING; nunca borra ni modifica nada).

Pasos:
  1. Lee de la base los ingredientes (public_recipes.all_ingredients, nombre en 5 idiomas + macros) y los productos
     (public_open_food_facts.products). Si existe el parquet crudo de OFF (--food-parquet), anade a cada producto sus
     3 ultimas categorias en ingles (la base local no guarda categorias).
  2. Embeddings con multilingual-e5-small: un vector por producto (se guardan en --out/cache y se reutilizan) y uno
     por cada nombre del ingrediente; la similitud de un ingrediente con un producto es la maxima entre sus idiomas.
     Se quedan los K mas parecidos (--k).
  3. Descarte por macros: si kcal/proteina/hidratos/grasa del producto se alejan demasiado de los del ingrediente
     (distancia relativa media > --max-macro-dist) el producto sale. Evita "harina de arroz" o refrescos de limon.
  4. Reranker bge-reranker-v2-m3: puntua cada par (ingrediente, producto) de 0 a 1.
  5. Puntuacion final = reranker - --macro-weight * distancia_macros. Con ella:
        >= --link-threshold    -> enlace (links.csv)
        >= --review-threshold  -> para revisar a mano (review.csv)
        menos                  -> descartado
     A lo sumo --max-links por ingrediente van a links.csv; el resto de los altos pasan a review.csv.

Salida en --out: links.csv, review.csv, summary.txt (una linea por ingrediente: cuantos enlaces/revision y los 5
mejores) y cache/ (embeddings).

Ejemplos:
  uv run match_ingredients.py --ingredient 1 --ingredient 2 --ingredient 60       # prueba con 3 ingredientes
  uv run match_ingredients.py --ingredient "Quinoa" --k 200 --no-gpu               # por nombre, solo CPU
  uv run match_ingredients.py                                                      # los ~150 ingredientes
  uv run match_ingredients.py --write                                              # ademas inserta los enlaces

La primera ejecucion descarga los modelos (~2,7 GB) y calcula los embeddings de los productos (unos minutos en GPU,
bastante mas en CPU); las siguientes reutilizan la cache. Base de datos: --db-url o SUPABASE_DB_URL
(por defecto postgresql://postgres:postgres@127.0.0.1:54322/postgres).
"""
import argparse
import csv
import html
import os
import re
import sys
import unicodedata
from pathlib import Path

import duckdb
import numpy as np
import psycopg

HERE = Path(__file__).resolve().parent
LANGS = ["es", "en", "fr", "de", "pt"]
DEFAULT_DB = "postgresql://postgres:postgres@127.0.0.1:54322/postgres"


def strip_parens(s: str) -> str:
    return re.sub(r"\(.*?\)", "", s or "").strip()


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s.lower())
    return "".join(c for c in s if not unicodedata.combining(c))


def load_data(db_url: str, food_parquet: Path | None):
    with psycopg.connect(db_url) as conn, conn.cursor() as cur:
        cur.execute("SELECT id, name, kcal, protein, carbs, fat FROM public_recipes.all_ingredients ORDER BY id")
        ingredients = [
            {"id": r[0], "names": {l: r[1].get(l) for l in LANGS if r[1].get(l)}, "macros": [r[2], r[3], r[4], r[5]]}
            for r in cur.fetchall()
        ]
        cur.execute("SELECT barcode, name, brand, kcal, protein, carbs, fat FROM public_open_food_facts.products ORDER BY barcode")
        products = [
            {"barcode": r[0], "name": html.unescape(r[1]), "brand": html.unescape(r[2] or ""), "macros": [r[3], r[4], r[5], r[6]], "cats": ""}
            for r in cur.fetchall()
        ]
    if food_parquet and food_parquet.exists():
        con = duckdb.connect()
        con.execute("SET lambda_syntax='ENABLE_SINGLE_ARROW'")
        con.execute("CREATE TEMP TABLE codes(barcode VARCHAR)")
        con.executemany("INSERT INTO codes VALUES (?)", [(p["barcode"],) for p in products])
        rows = con.execute(
            """SELECT o.code, any_value(array_to_string(list_transform(
                    (CASE WHEN len(list_filter(o.categories_tags, x -> x LIKE 'en:%')) > 0
                          THEN list_filter(o.categories_tags, x -> x LIKE 'en:%')
                          ELSE o.categories_tags END)[-3:],
                    x -> replace(regexp_replace(x, '^[a-z]{2,3}:', ''), '-', ' ')), ', '))
               FROM read_parquet(?) o SEMI JOIN codes c ON c.barcode = o.code GROUP BY o.code""",
            [str(food_parquet)],
        ).fetchall()
        cats = dict(rows)
        for p in products:
            p["cats"] = html.unescape(cats.get(p["barcode"]) or "")
    else:
        print(f"aviso: sin {food_parquet}: se usan solo los nombres, sin categorias", file=sys.stderr)
    return ingredients, products


def select_ingredients(ingredients, wanted):
    if not wanted:
        return ingredients
    out = []
    for w in wanted:
        if w.isdigit():
            hit = [i for i in ingredients if i["id"] == int(w)]
        else:
            hit = [i for i in ingredients if any(norm(w) in norm(n) for n in i["names"].values())]
        if not hit:
            sys.exit(f"ingrediente no encontrado: {w}")
        out += [h for h in hit if h not in out]
    return out


def macro_dist(ing_macros, prod_macros) -> float:
    """Distancia relativa media (0 = igual). Los macros que el ingrediente no tiene no cuentan."""
    ds = [abs(p - v) / (v + 10) for v, p in zip(ing_macros, prod_macros) if v is not None and p is not None]
    return sum(ds) / len(ds) if ds else 0.0


def product_embeddings(model, products, cache: Path):
    f = cache / "products_e5small.npz"
    codes = np.array([p["barcode"] for p in products])
    texts = [f"passage: {p['name']}" + (f" ({p['cats']})" if p["cats"] else "") for p in products]
    if f.exists():
        z = np.load(f, allow_pickle=False)
        if len(z["codes"]) == len(codes) and (z["codes"] == codes).all() and (z["texts"] == np.array(texts)).all():
            return z["emb"].astype(np.float32)
    print(f"calculando embeddings de {len(texts):,} productos (solo la primera vez)...")
    order = np.argsort([len(t) for t in texts])  # textos de longitud parecida juntos: mucho mas rapido
    emb = model.encode([texts[i] for i in order], batch_size=256, normalize_embeddings=True, show_progress_bar=True)
    out = np.zeros_like(emb)
    out[order] = emb
    cache.mkdir(parents=True, exist_ok=True)
    np.savez(f, codes=codes, texts=np.array(texts), emb=out.astype(np.float16))
    return out.astype(np.float32)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--db-url", default=os.environ.get("SUPABASE_DB_URL", DEFAULT_DB))
    ap.add_argument("--food-parquet", default=str(HERE / ".open_food_facts" / "food.parquet"),
                    help="parquet crudo de OFF, solo para las categorias (opcional)")
    ap.add_argument("--ingredient", action="append", default=[],
                    help="id o parte del nombre; repetible. Sin esta opcion, todos")
    ap.add_argument("--k", type=int, default=150, help="candidatos por ingrediente tras los embeddings")
    ap.add_argument("--max-macro-dist", type=float, default=0.5, help="descarta candidatos con distancia de macros mayor")
    ap.add_argument("--macro-weight", type=float, default=0.5, help="peso de la distancia de macros en la puntuacion")
    ap.add_argument("--link-threshold", type=float, default=0.7)
    ap.add_argument("--review-threshold", type=float, default=0.4)
    ap.add_argument("--keep-internal-barcodes", action="store_true",
                    help="por defecto se ignoran los codigos que empiezan por 2 (peso variable de cada tienda: 'Queso' a granel)")
    ap.add_argument("--max-per-name", type=int, default=2,
                    help="maximo de productos con el mismo nombre y marca por ingrediente (evita 40 'Queso Hacendado')")
    ap.add_argument("--max-links", type=int, default=50, help="maximo de enlaces por ingrediente")
    ap.add_argument("--no-gpu", action="store_true", help="usar solo la CPU (la GPU de 4 GB basta, pero asi no la toca)")
    ap.add_argument("--no-rerank", action="store_true", help="sin reranker: puntuar solo con embeddings + macros")
    ap.add_argument("--out", default=str(HERE / "match_out"))
    ap.add_argument("--write", action="store_true", help="inserta en ingredient_options los enlaces de links.csv")
    args = ap.parse_args()

    import torch
    from sentence_transformers import CrossEncoder, SentenceTransformer

    device = "cpu" if args.no_gpu or not torch.cuda.is_available() else "cuda"
    half = device == "cuda"
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    ingredients, products = load_data(args.db_url, Path(args.food_parquet))
    ingredients = select_ingredients(ingredients, args.ingredient)
    print(f"{len(ingredients)} ingredientes, {len(products):,} productos, dispositivo: {device}")

    e5 = SentenceTransformer("intfloat/multilingual-e5-small", device=device)
    e5.max_seq_length = 64
    if half:
        e5.half()
    pemb = product_embeddings(e5, products, out / "cache")

    internal = np.array([p["barcode"].startswith("2") for p in products])
    reranker = None
    if not args.no_rerank:
        reranker = CrossEncoder("BAAI/bge-reranker-v2-m3", device=device, max_length=128,
                                model_kwargs={"torch_dtype": torch.float16} if half else {})

    links, review, summary = [], [], []
    for n_ing, ing in enumerate(ingredients, 1):
        names = [strip_parens(n) for n in ing["names"].values()]
        q = e5.encode([f"query: {n}" for n in names], normalize_embeddings=True)
        sims = (pemb @ q.T).max(axis=1)
        if not args.keep_internal_barcodes:
            sims = np.where(internal, -1.0, sims)
        top = np.argsort(-sims)[: args.k]
        top = [i for i in top if sims[i] > 0]
        cands = []
        for i in top:
            d = macro_dist(ing["macros"], products[i]["macros"])
            if d <= args.max_macro_dist:
                cands.append((i, d))
        if reranker and cands:
            query = " / ".join(dict.fromkeys(strip_parens(ing["names"].get(l, "")) for l in ("en", "es") if ing["names"].get(l)))
            pairs = [(query, products[i]["name"] + (f" ({products[i]['cats']})" if products[i]["cats"] else "")) for i, _ in cands]
            rr = reranker.predict(pairs, batch_size=32, activation_fn=torch.nn.Sigmoid(), show_progress_bar=False)
        else:
            rr = [float(sims[i]) for i, _ in cands]
        scored = sorted(((float(r) - args.macro_weight * d, float(r), d, i) for r, (i, d) in zip(rr, cands)), reverse=True)
        n_link = n_rev = 0
        seen: dict[str, int] = {}
        for score, r, d, i in scored:
            p = products[i]
            key = norm(p["name"]).strip() + "|" + norm(p["brand"]).strip()
            seen[key] = seen.get(key, 0) + 1
            if seen[key] > args.max_per_name:
                continue
            row = [ing["id"], ing["names"].get("es") or ing["names"].get("en"), p["barcode"], p["name"], p["brand"] or "",
                   p["cats"], f"{score:.3f}", f"{r:.3f}", f"{d:.3f}"]
            if score >= args.link_threshold and n_link < args.max_links:
                links.append(row)
                n_link += 1
            elif score >= args.review_threshold:
                review.append(row)
                n_rev += 1
        best = "; ".join(f"{products[i]['name'][:40]} ({s:.2f})" for s, _, _, i in scored[:5])
        summary.append(f"{ing['id']:>4} {ing['names'].get('es') or ing['names'].get('en')}: {n_link} enlaces, {n_rev} a revisar, "
                       f"{len(cands)}/{args.k} tras macros | {best}")
        print(summary[-1], flush=True)
        print(f"  [{n_ing}/{len(ingredients)}]", file=sys.stderr)

    header = ["ingredient_id", "ingredient", "barcode", "product", "brand", "categories", "score", "reranker", "macro_dist"]
    for name, rows in (("links.csv", links), ("review.csv", review)):
        with open(out / name, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(header)
            w.writerows(rows)
    (out / "summary.txt").write_text("\n".join(summary) + "\n")
    print(f"\n{len(links)} enlaces, {len(review)} a revisar -> {out}")

    if args.write:
        with psycopg.connect(args.db_url) as conn, conn.cursor() as cur:
            cur.executemany(
                "INSERT INTO public_open_food_facts.ingredient_options (ingredient_id, barcode) VALUES (%s, %s) ON CONFLICT DO NOTHING",
                [(r[0], r[2]) for r in links],
            )
        print(f"insertados {len(links)} enlaces en ingredient_options")
    else:
        print("no se ha escrito nada en la base (usa --write para insertar links.csv)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
