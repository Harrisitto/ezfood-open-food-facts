"""Lectura de los yml de mappings/ (las escrituras se quedan en cada script)."""
from pathlib import Path


def load_yaml(path) -> dict:
    """Contenido de un yml como dict ({} si esta vacio)."""
    import yaml

    return yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}


def load_regions(path) -> list[dict]:
    """Lista `regions` de mappings/regions.yml (campos tag, zone, name, lat, lon, span)."""
    return load_yaml(path)["regions"]


def load_markets(path) -> dict:
    """Dict `markets` de mappings/markets.yml: clave normalizada -> entrada."""
    return load_yaml(path)["markets"]


def load_brands(path) -> dict:
    """Dict `brands` de mappings/brands.yml: clave normalizada -> entrada."""
    return load_yaml(path)["brands"]
