"""Llamadas a DuckDB de match_ingredients: funciones agrupadas por verbo; todas reciben `conn` como primer argumento."""
from .config import set_lambda_syntax
from .create import create_codes
from .fetch import fetch_categories
