"""Llamadas a DuckDB de load: funciones agrupadas por verbo; todas reciben `conn` como primer argumento."""
from .fetch import fetch_clean_rows, fetch_market_region_pairs, fetch_used_brands, fetch_used_markets
