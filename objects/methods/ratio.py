from difflib import SequenceMatcher

from .normalize import normalize
from .options import resolve

DEFAULTS = {"normalize": None, "autojunk": False}


def ratio(a: str, b: str, options: dict | None = None) -> float:
    """Similitud de secuencias (difflib) sobre el texto normalizado.

    options: normalize (dict de opciones de normalize), autojunk (de SequenceMatcher; solo cambia algo en textos de
    mas de 200 caracteres).
    """
    o = resolve(options, DEFAULTS, "ratio")
    return SequenceMatcher(None, normalize(a, o["normalize"]), normalize(b, o["normalize"]), autojunk=o["autojunk"]).ratio()
