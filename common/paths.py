"""Rutas del repo: raiz y regions.yml por defecto."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MAPPINGS = ROOT / "mappings"
REGIONS_YML = MAPPINGS / "regions.yml"
