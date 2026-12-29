"""Regla 01 - marcas (las exige 02_filter_products); cada marca distinta es una clave normalizada y no hace falta ningun mapping.

La marca (la primera de la lista, ya limpia en 02_filter_products) se normaliza igual que las tiendas (common.key_sql:
minusculas, sin tildes, sin "https://www.", sin .com/.fr y solo a-z y 0-9) y esa es brand_key. El texto original sigue en brand. No se agrupan marcas parecidas.
"""
from common import key_sql


def normalize(column: str) -> str:
    """Fragmento SQL que normaliza una marca (texto libre) a su clave."""
    return key_sql(column)
