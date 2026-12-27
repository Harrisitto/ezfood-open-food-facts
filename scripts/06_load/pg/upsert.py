"""Upsert de productos desde la tabla temporal `stg`."""


def upsert_products(cur, columns: str, update_columns: list[str]) -> int:
    """Inserta o actualiza public_open_food_facts.products por barcode desde `stg`; solo actualiza las filas que
    cambian (para no mover updated_at en vano). Devuelve rowcount (insertados o actualizados).

    Los datos de OFF mandan: un producto que anadio la app (origin 'ezfood', off-write-product) y que ya sale en la
    carga se sobrescribe y pasa a origin 'off' (stg trae el origin por defecto, 'off'), igual que una marca de la
    app cuando OFF sube un producto con ella. Sus regiones y supermercados los reemplaza la carga como los de
    cualquier otro (index.py).

    stg trae tambien el status por defecto ('published'), asi que un producto retirado que vuelve a salir en
    cualquier carga se publica de nuevo."""
    cols = update_columns + ["origin", "status"]
    cur.execute(
        f"""
            INSERT INTO public_open_food_facts.products ({columns}, origin, status)
            SELECT {columns}, origin, status FROM stg
            ON CONFLICT (barcode) DO UPDATE SET
                {", ".join(f"{c} = EXCLUDED.{c}" for c in cols)}
            WHERE ({", ".join("products." + c for c in cols)})
                  IS DISTINCT FROM ({", ".join("EXCLUDED." + c for c in cols)})
            """
    )
    return cur.rowcount
