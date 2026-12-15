from .normalize import normalize
from .options import resolve

DEFAULTS = {"normalize": None}


def token_set(a: str, b: str, options: dict | None = None) -> float:
    """Jaccard sobre palabras: insensible al orden ('leche entera' == 'entera leche'). options: normalize."""
    n = resolve(options, DEFAULTS, "token_set")["normalize"]
    ta, tb = set(normalize(a, n).split()), set(normalize(b, n).split())
    return len(ta & tb) / len(ta | tb) if ta | tb else 0.0
