from .normalize import normalize
from .options import resolve

DEFAULTS = {"normalize": None}


def exact(a: str, b: str, options: dict | None = None) -> float:
    """1.0 si coinciden tras normalizar, si no 0.0. options: normalize (dict de opciones de normalize)."""
    n = resolve(options, DEFAULTS, "exact")["normalize"]
    return float(normalize(a, n) == normalize(b, n))
