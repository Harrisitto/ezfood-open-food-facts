"""Salida: links.csv, review.csv y summary.txt en --out. --write ya no inserta nada."""
import csv
from pathlib import Path

HEADER = ["ingredient_id", "ingredient", "barcode", "product", "brand", "categories", "score", "reranker", "macro_dist"]


def write_files(out: Path, links, review, summary) -> None:
    """Escribe links.csv, review.csv y summary.txt en `out`."""
    for name, rows in (("links.csv", links), ("review.csv", review)):
        with open(out / name, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(HEADER)
            w.writerows(rows)
    (out / "summary.txt").write_text("\n".join(summary) + "\n")
    print(f"\n{len(links)} enlaces, {len(review)} a revisar -> {out}")


def write_links(db_url: str, links) -> None:
    """Ya no hay donde insertar: ingredient_options es una vista de los escaneos de clientes (client_ingredient_options)."""
    raise SystemExit(
        "--write ya no existe: public.ingredient_options se alimenta de los escaneos de los clientes "
        "(public_recipes.client_ingredient_options). Usa links.csv solo como propuesta."
    )
