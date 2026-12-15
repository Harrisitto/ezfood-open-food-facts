"""Llamadas a DuckDB de count_products: funciones agrupadas por verbo; todas reciben `conn` como primer argumento."""
from .count import count_any_zone, count_good
from .create import create_good, create_products, create_zones
from .fetch import fetch_country_counts, fetch_spain_store_counts, fetch_zone_counts
