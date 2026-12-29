"""Llamadas a DuckDB de load: funciones agrupadas por verbo; todas reciben `conn` como primer argumento."""
from .fetch import count_clean_rows, fetch_clean_rows, fetch_used_brands, fetch_used_markets
