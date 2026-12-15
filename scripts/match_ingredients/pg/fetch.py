"""Consultas de lectura sobre Postgres."""


def fetch_ingredients(cur) -> list[tuple]:
    """Filas (id, name, kcal, protein, carbs, fat) de public_recipes.all_ingredients por id; name: {idioma: nombre}."""
    cur.execute("SELECT id, name, kcal, protein, carbs, fat FROM public_recipes.all_ingredients ORDER BY id")
    return cur.fetchall()


def fetch_products(cur) -> list[tuple]:
    """Filas (barcode, name, brand, kcal, protein, carbs, fat) de public_open_food_facts.products por barcode."""
    cur.execute("SELECT barcode, name, brand, kcal, protein, carbs, fat FROM public_open_food_facts.products ORDER BY barcode")
    return cur.fetchall()
