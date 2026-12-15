"""Codigo compartido entre scripts/: rutas, lectura de mappings, argumentos comunes y criterio de calidad."""
from .args import add_mapping_args
from .duck import create_clean_view
from .format import n
from .mappings import load_brands, load_markets, load_regions, load_yaml
from .paths import BRANDS_YML, FOOD_PARQUET, MAPPINGS, MARKETS_YML, REGIONS_YML, ROOT
from .quality import (BARCODE_REGEX, KCAL_MAX, KCAL_MIN, MACRO_MAX, MACRO_MIN, MACRO_SUM_MAX, barcode_sql,
                      macros_sql, name_sql)
