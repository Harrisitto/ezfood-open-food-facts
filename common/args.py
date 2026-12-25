"""Argumentos de linea de comandos compartidos entre scripts."""
import argparse

from .paths import REGIONS_YML


def add_mapping_args(ap: argparse.ArgumentParser) -> None:
    """Anade --regions con la ruta por defecto de mappings/regions.yml."""
    ap.add_argument("--regions", default=str(REGIONS_YML), help="mappings/regions.yml")
