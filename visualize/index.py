# /// script
# requires-python = ">=3.10"
# dependencies = ["duckdb>=1.2"]
# ///
"""Explora .open_food_facts/food.parquet: abre la interfaz web de DuckDB o imprime consultas de alergenos y marcas.

Crea dos vistas (no copian datos):
  off        el parquet tal cual.
  off_clean  una fila por producto con el nombre ya extraido (product_name es una lista de structs lang/text).

Uso:
  uv run visualize/index.py                                   # abre la UI en http://localhost:4213
  uv run visualize/index.py --allergens en:wheat-flour        # alergenos de los productos con ese ingrediente
  uv run visualize/index.py --brands en:wheat-flour           # marcas de los productos con ese ingrediente
  uv run visualize/index.py --allergens en:wheat-flour --country en:spain --limit 10

Los ingredientes son tags de la taxonomia de OFF (en:wheat-flour, en:olive-oil...). Para buscar uno:
  uv run visualize/index.py --find-ingredient flour
"""
import argparse
import sys
from pathlib import Path

import duckdb

sys.path.append(str(Path(__file__).resolve().parents[1]))  # raiz del repo: common/
from common import FOOD_PARQUET  # noqa: E402


def create_views(conn, path: str) -> None:
    """Vistas `off` (parquet crudo) y `off_clean` (nombre extraido; prefiere main, luego en, luego el primero)."""
    conn.execute("CREATE VIEW off AS SELECT * FROM read_parquet('" + path.replace("'", "''") + "')")
    conn.execute(
        """
        CREATE VIEW off_clean AS
        SELECT code,
               coalesce(list_extract([x.text for x in product_name if x.lang = 'main'], 1),
                        list_extract([x.text for x in product_name if x.lang = 'en'], 1),
                        list_extract([x.text for x in product_name], 1)) AS name,
               brands, brands_tags, allergens_tags, traces_tags, ingredients_tags, categories_tags, countries_tags
        FROM off
        """
    )


def country_clause(country: str | None) -> tuple[str, list]:
    """Filtro opcional por pais (tag, p. ej. en:spain)."""
    return ("AND list_contains(countries_tags, ?)", [country]) if country else ("", [])


def fetch_allergens(conn, ingredient: str, country: str | None, limit: int) -> list[tuple]:
    """(alergeno, productos, porcentaje) de los productos que contienen el ingrediente."""
    extra, params = country_clause(country)
    return conn.execute(
        f"""
        WITH p AS (SELECT code, allergens_tags FROM off WHERE list_contains(ingredients_tags, ?) {extra}),
             total AS (SELECT count(*) AS n FROM p)
        SELECT a, count(*) AS products, round(100.0 * count(*) / any_value(total.n), 1) AS pct
        FROM p, total, unnest(p.allergens_tags) AS t(a)
        GROUP BY a ORDER BY products DESC LIMIT ?
        """,
        [ingredient, *params, limit],
    ).fetchall()


def fetch_brands(conn, ingredient: str, country: str | None, limit: int) -> list[tuple]:
    """(marca, productos) de los productos que contienen el ingrediente."""
    extra, params = country_clause(country)
    return conn.execute(
        f"""
        SELECT trim(split_part(brands, ',', 1)) AS brand, count(*) AS products
        FROM off WHERE list_contains(ingredients_tags, ?) AND trim(coalesce(brands, '')) <> '' {extra}
        GROUP BY 1 ORDER BY products DESC LIMIT ?
        """,
        [ingredient, *params, limit],
    ).fetchall()


def fetch_ingredient_tags(conn, text: str, limit: int) -> list[tuple]:
    """(tag, productos) de los tags de ingredientes que contienen `text`."""
    return conn.execute(
        """
        SELECT i, count(*) AS products FROM off, unnest(ingredients_tags) AS t(i)
        WHERE i ILIKE '%' || ? || '%' GROUP BY i ORDER BY products DESC LIMIT ?
        """,
        [text, limit],
    ).fetchall()


def show(title: str, header: tuple, rows: list[tuple]) -> None:
    print(f"\n{title}")
    print("  " + "  ".join(f"{h:<28}" if i == 0 else f"{h:>10}" for i, h in enumerate(header)))
    for r in rows:
        print("  " + "  ".join(f"{str(v):<28}" if i == 0 else f"{str(v):>10}" for i, v in enumerate(r)))
    if not rows:
        print("  (sin resultados: revisa el tag del ingrediente con --find-ingredient)")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--input", default=str(FOOD_PARQUET), help="food.parquet de OFF")
    ap.add_argument("--allergens", metavar="TAG", help="alergenos de los productos con este ingrediente")
    ap.add_argument("--brands", metavar="TAG", help="marcas de los productos con este ingrediente")
    ap.add_argument("--find-ingredient", metavar="TEXTO", help="busca tags de ingredientes que contengan el texto")
    ap.add_argument("--country", help="filtra por pais (tag, p. ej. en:spain)")
    ap.add_argument("--limit", type=int, default=20)
    args = ap.parse_args()

    if not Path(args.input).exists():
        print(f"No existe {args.input}. Descargalo como indica el README.", file=sys.stderr)
        return 1

    conn = duckdb.connect()
    create_views(conn, args.input)

    cli = args.allergens or args.brands or args.find_ingredient
    if args.find_ingredient:
        show(f"Tags de ingredientes con '{args.find_ingredient}'", ("tag", "products"),
             fetch_ingredient_tags(conn, args.find_ingredient, args.limit))
    if args.allergens:
        show(f"Alergenos de productos con {args.allergens}", ("allergen", "products", "pct"),
             fetch_allergens(conn, args.allergens, args.country, args.limit))
    if args.brands:
        show(f"Marcas de productos con {args.brands}", ("brand", "products"),
             fetch_brands(conn, args.brands, args.country, args.limit))
    if cli:
        return 0

    conn.execute("CALL start_ui_server()")
    print("UI en http://localhost:4213  (vistas: off, off_clean; consultas de ejemplo en visualize/queries.sql)")
    print("Ctrl+C para cerrar.")
    try:
        input()
    except (KeyboardInterrupt, EOFError):
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
