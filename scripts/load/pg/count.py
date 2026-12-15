"""Conteos en Postgres."""


def count_products_not_in_stg(cur) -> int:
    """Productos de la base que no estan en `stg` (no se borra nada)."""
    cur.execute(
        "SELECT count(*) FROM public_open_food_facts.products p WHERE NOT EXISTS (SELECT 1 FROM stg s WHERE s.barcode = p.barcode)"
    )
    return cur.fetchone()[0]
