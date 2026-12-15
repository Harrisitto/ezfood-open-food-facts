from .normalize import normalize
from .options import resolve

DEFAULTS = {"normalize": None, "directional": False}


def contains(a: str, b: str, options: dict | None = None) -> float:
    """1.0 si uno contiene al otro (normalizados y no vacios), si no 0.0.

    options: normalize (dict de opciones de normalize); directional=True solo mira si `a` contiene a `b`.
    """
    o = resolve(options, DEFAULTS, "contains")
    a, b = normalize(a, o["normalize"]), normalize(b, o["normalize"])
    if not (a and b):
        return 0.0
    return float(b in a if o["directional"] else (a in b or b in a))
