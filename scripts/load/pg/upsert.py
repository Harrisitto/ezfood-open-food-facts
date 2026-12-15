"""Upsert de productos desde la tabla temporal `stg`."""


def upsert_products(cur, columns: str, update_columns: list[str]) -> int:
    """Inserta o actualiza public_open_food_facts.products por barcode desde `stg`; solo actualiza las filas que
    cambian (para no mover updated_at en vano). Devuelve rowcount (insertados o actualizados)."""
    cur.execute(
        f"""
            INSERT INTO public_open_food_facts.products ({columns})
            SELECT {columns} FROM stg
            ON CONFLICT (barcode) DO UPDATE SET
                {", ".join(f"{c} = EXCLUDED.{c}" for c in update_columns)}
            WHERE ({", ".join("products." + c for c in update_columns)})
                  IS DISTINCT FROM ({", ".join("EXCLUDED." + c for c in update_columns)})
            """
    )
    return cur.rowcount
