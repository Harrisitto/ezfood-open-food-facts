"""Llamadas a DuckDB de parquet_to_duckdb: funciones agrupadas por verbo; todas reciben `conn` como primer argumento."""
from .count import count_src
from .create import create_src
