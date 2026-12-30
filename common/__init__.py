"""Codigo compartido entre scripts/: rutas, lectura de mappings, argumentos comunes y criterio de calidad."""
from .args import add_mapping_args
from .duck import create_clean_view
from .format import n
from .mappings import load_regions, load_yaml
from .pg import name_session
from .paths import MAPPINGS, REGIONS_YML, ROOT
from .rules import load_rules
from .sql import clean_sql, key_sql, names_json_sql, nutrient_sql
from .quality import (BARCODE_REGEX, KCAL_MAX, KCAL_MIN, MACRO_MAX, MACRO_MIN, MACRO_SUM_MAX, NAME_LANGS,
                      barcode_sql, macros_sql, name_sql, names_sql)
