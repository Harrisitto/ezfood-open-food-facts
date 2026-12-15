"""Argumentos de linea de comandos compartidos entre scripts."""
import argparse

from .paths import BRANDS_YML, MARKETS_YML, REGIONS_YML


def add_mapping_args(ap: argparse.ArgumentParser, markets: bool = True, brands: bool = True,
                     regions: bool = True) -> None:
    """Anade --markets, --brands y/o --regions con la ruta por defecto de mappings/."""
    if markets:
        ap.add_argument("--markets", default=str(MARKETS_YML), help="mappings/markets.yml")
    if brands:
        ap.add_argument("--brands", default=str(BRANDS_YML), help="mappings/brands.yml")
    if regions:
        ap.add_argument("--regions", default=str(REGIONS_YML), help="mappings/regions.yml")
