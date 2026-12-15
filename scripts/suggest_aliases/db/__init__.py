"""Llamadas a DuckDB de suggest_aliases: funciones agrupadas por verbo; todas reciben `conn` como primer argumento."""
from .create import (create_candidates, create_entry_keys, create_key_prefixes, create_key_products,
                     create_key_regions, create_shared_products)
from .fetch import fetch_candidate_rows, fetch_examples, fetch_key_regions
