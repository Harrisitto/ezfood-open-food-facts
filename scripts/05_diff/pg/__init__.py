"""Llamadas a Postgres de 05_diff (solo lectura): todas reciben `cur` (cursor psycopg) como primer argumento."""
from .export import export_markets, export_products, export_regions
