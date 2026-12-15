"""Consultas de lectura sobre el parquet crudo de OFF."""
from pathlib import Path


def fetch_categories(conn, food_parquet: Path) -> dict[str, str]:
    """{barcode: ultimas 3 categorias en ingles separadas por coma} de los productos de la tabla codes."""
    rows = conn.execute(
        """SELECT o.code, any_value(array_to_string(list_transform(
                (CASE WHEN len(list_filter(o.categories_tags, x -> x LIKE 'en:%')) > 0
                      THEN list_filter(o.categories_tags, x -> x LIKE 'en:%')
                      ELSE o.categories_tags END)[-3:],
                x -> replace(regexp_replace(x, '^[a-z]{2,3}:', ''), '-', ' ')), ', '))
           FROM read_parquet(?) o SEMI JOIN codes c ON c.barcode = o.code GROUP BY o.code""",
        [str(food_parquet)],
    ).fetchall()
    return dict(rows)
