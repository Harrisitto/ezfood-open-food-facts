from .normalize import normalize
from .options import resolve

DEFAULTS = {"p": 0.1, "prefix_len": 4, "normalize": None}


def jaro_winkler(a: str, b: str, options: dict | None = None) -> float:
    """Jaro-Winkler sobre el texto normalizado; premia el prefijo comun.

    options: p (peso del prefijo, 0.1), prefix_len (caracteres de prefijo que cuentan, 4), normalize.
    """
    o = resolve(options, DEFAULTS, "jaro_winkler")
    a, b = normalize(a, o["normalize"]), normalize(b, o["normalize"])
    if a == b:
        return 1.0 if a else 0.0
    if not a or not b:
        return 0.0
    window = max(max(len(a), len(b)) // 2 - 1, 0)
    ma, mb = [False] * len(a), [False] * len(b)
    matches = 0
    for i, ca in enumerate(a):
        for j in range(max(0, i - window), min(len(b), i + window + 1)):
            if not mb[j] and b[j] == ca:
                ma[i] = mb[j] = True
                matches += 1
                break
    if not matches:
        return 0.0
    seq_a = (c for c, m in zip(a, ma) if m)
    seq_b = (c for c, m in zip(b, mb) if m)
    half_transpositions = sum(x != y for x, y in zip(seq_a, seq_b)) / 2
    jaro = (matches / len(a) + matches / len(b) + (matches - half_transpositions) / matches) / 3
    prefix = 0
    for ca, cb in zip(a[: o["prefix_len"]], b[: o["prefix_len"]]):
        if ca != cb:
            break
        prefix += 1
    return jaro + prefix * o["p"] * (1 - jaro)
