"""Llamadas a Postgres de load: funciones agrupadas por verbo; todas reciben `cur` (cursor psycopg) como primer
argumento."""
from .analyze import analyze_stg
from .copy import copy_rows
from .count import count_products_not_in_stg
from .create import create_stg_markets, create_stg_products, create_stg_regions
from .delete import delete_products_not_in_stg, delete_stale_product_relations
from .fetch import fetch_brand_ids, fetch_market_ids, fetch_region_id
from .insert import insert_brands, insert_market_regions, insert_markets, insert_product_relations, insert_region
from .upsert import upsert_products
