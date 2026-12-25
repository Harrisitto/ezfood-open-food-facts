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
    """Borra los productos de OFF que no estan en `stg` (--prune); devuelve rowcount. Los anadidos por la app
    (origin 'ezfood') no se borran: puede que aun no salgan en el volcado de OFF."""
    cur.execute(
        """
        DELETE FROM public_open_food_facts.products p
        WHERE p.origin = 'off' AND NOT EXISTS (SELECT 1 FROM stg s WHERE s.barcode = p.barcode)
        """
    )
    return cur.rowcount
