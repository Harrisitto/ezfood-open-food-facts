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
"""Propone enlaces ingrediente -> productos de Open Food Facts (solo propuesta: ingredient_options ya sale de los escaneos de clientes).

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
  uv run scripts/match_ingredients/index.py --ingredient 1 --ingredient 2 --ingredient 60       # prueba con 3 ingredientes
  uv run scripts/match_ingredients/index.py --ingredient "Quinoa" --k 200 --no-gpu               # por nombre, solo CPU
  uv run scripts/match_ingredients/index.py                                                      # los ~150 ingredientes
  uv run scripts/match_ingredients/index.py --write                                              # ademas inserta los enlaces

La primera ejecucion descarga los modelos (~2,7 GB) y calcula los embeddings de los productos (unos minutos en GPU,
bastante mas en CPU); las siguientes reutilizan la cache. Base de datos: --db-url o SUPABASE_DB_URL
(por defecto postgresql://postgres:postgres@127.0.0.1:54322/postgres).
"""
import argparse
import os
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[2]))  # raiz del repo: common/, objects/
from common import FOOD_PARQUET, ROOT  # noqa: E402
from data import load_data, product_embeddings, select_ingredients  # noqa: E402
from output import write_files, write_links  # noqa: E402
from score import score_ingredients  # noqa: E402

DEFAULT_DB = "postgresql://postgres:postgres@127.0.0.1:54322/postgres"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--db-url", default=os.environ.get("SUPABASE_DB_URL", DEFAULT_DB))
    ap.add_argument("--food-parquet", default=str(FOOD_PARQUET),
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
    ap.add_argument("--out", default=str(ROOT / "match_out"))
    ap.add_argument("--write", action="store_true", help="obsoleto: ya no hay tabla donde insertar, falla con un mensaje")
    args = ap.parse_args()

    import torch  # import perezoso: solo para elegir el dispositivo

    device = "cpu" if args.no_gpu or not torch.cuda.is_available() else "cuda"
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    ingredients, products = load_data(args.db_url, Path(args.food_parquet))
    ingredients = select_ingredients(ingredients, args.ingredient)
    print(f"{len(ingredients)} ingredientes, {len(products):,} productos, dispositivo: {device}")

    pemb = product_embeddings(products, out / "cache", device)
    links, review, summary = score_ingredients(ingredients, products, pemb, args, device)
    write_files(out, links, review, summary)

    if args.write:
        write_links(args.db_url, links)
    else:
        print("no se ha escrito nada en la base (usa --write para insertar links.csv)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
