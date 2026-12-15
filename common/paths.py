"""Rutas del repo: raiz y ficheros de mappings/ por defecto."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FOOD_PARQUET = ROOT / ".open_food_facts" / "food.parquet"  # OFF completo (HuggingFace)
MAPPINGS = ROOT / "mappings"
MARKETS_YML = MAPPINGS / "markets.yml"
BRANDS_YML = MAPPINGS / "brands.yml"
REGIONS_YML = MAPPINGS / "regions.yml"
