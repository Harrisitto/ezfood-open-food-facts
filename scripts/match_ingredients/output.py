"""Salida: links.csv, review.csv y summary.txt en --out, y con --write los enlaces en ingredient_options."""
import csv
from pathlib import Path

import psycopg

from pg import insert_ingredient_options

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
    """Inserta los enlaces (ingredient_id, barcode) de links.csv en una transaccion (ON CONFLICT DO NOTHING)."""
    with psycopg.connect(db_url) as conn, conn.cursor() as cur:
        insert_ingredient_options(cur, [(r[0], r[2]) for r in links])
    print(f"insertados {len(links)} enlaces en ingredient_options")
