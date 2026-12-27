"""Cambios de estado en public_open_food_facts."""


def retire_products(cur, barcodes: list[str]) -> int:
    """Retira (status 'retired') los productos de OFF publicados de la lista; devuelve rowcount. Los anadidos por la
    app (origin 'ezfood') no se retiran: puede que aun no salgan en el volcado de OFF."""
    cur.execute(
        """
        UPDATE public_open_food_facts.products SET status = 'retired'
        WHERE barcode = ANY(%s) AND origin = 'off' AND status = 'published'
        """,
        (barcodes,),
    )
    return cur.rowcount
