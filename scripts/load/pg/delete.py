"""Borrados en public_open_food_facts respecto a las tablas temporales de staging."""


def delete_stale_product_relations(cur, table: str, col: str, stg: str) -> int:
    """Borra de public_open_food_facts.<table> las relaciones de los productos de `stg` que no estan en <stg>;
    devuelve rowcount."""
    cur.execute(
        f"""
                DELETE FROM public_open_food_facts.{table} t
                WHERE t.barcode IN (SELECT barcode FROM stg)
                  AND NOT EXISTS (SELECT 1 FROM {stg} s WHERE s.barcode = t.barcode AND s.{col} = t.{col})
                """
    )
    return cur.rowcount


def delete_products_not_in_stg(cur) -> int:
    """Borra los productos que no estan en `stg` (--prune); devuelve rowcount."""
    cur.execute(
        "DELETE FROM public_open_food_facts.products p WHERE NOT EXISTS (SELECT 1 FROM stg s WHERE s.barcode = p.barcode)"
    )
    return cur.rowcount
