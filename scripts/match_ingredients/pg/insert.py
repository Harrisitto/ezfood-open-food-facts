"""Escrituras en Postgres (solo inserciones; nunca borra ni modifica)."""


def insert_ingredient_options(cur, pairs: list[tuple]) -> None:
    """Inserta pares (ingredient_id, barcode) en ingredient_options; los que ya existen se ignoran."""
    cur.executemany(
        "INSERT INTO public_open_food_facts.ingredient_options (ingredient_id, barcode) VALUES (%s, %s) ON CONFLICT DO NOTHING",
        pairs,
    )
