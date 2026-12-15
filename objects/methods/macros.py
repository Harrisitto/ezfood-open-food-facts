"""Comparacion de macronutrientes (kcal, proteina, hidratos, grasa por 100 g), en ese orden."""
from .options import resolve

DEFAULTS = {"offset": 10, "weights": None}


def macro_dist(a, b, options: dict | None = None) -> float:
    """Distancia relativa media (0 = iguales, sin tope superior). `a` es la referencia (p. ej. el ingrediente) y
    `b` lo que se compara (p. ej. el producto). Los valores None de cualquiera de los dos no cuentan.

    options: offset (10; se suma a la referencia para no dividir por ~0 con valores pequenos) y weights (un peso por
    macro, p. ej. [2, 1, 1, 1]; por defecto todos 1).
    """
    o = resolve(options, DEFAULTS, "macro_dist")
    w = o["weights"] or [1] * len(a)
    pairs = [(abs(y - x) / (x + o["offset"]), wi) for x, y, wi in zip(a, b, w) if x is not None and y is not None]
    total = sum(wi for _, wi in pairs)
    return sum(d * wi for d, wi in pairs) / total if total else 0.0


def macros(a, b, options: dict | None = None) -> float:
    """Similitud en [0, 1] entre dos tuplas de macros: 1 - macro_dist, recortada a 0. options: las de macro_dist."""
    return max(0.0, 1.0 - macro_dist(a, b, options))
