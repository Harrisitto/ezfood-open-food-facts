import re
import unicodedata

from .options import resolve

DEFAULTS = {"lower": True, "strip_accents": True, "strip_punctuation": True}


def normalize(s: str, options: dict | None = None) -> str:
    """Minusculas, sin tildes ni signos, espacios colapsados.

    options: lower, strip_accents, strip_punctuation (todas True por defecto). Sin strip_punctuation solo se
    colapsan los espacios.
    """
    o = resolve(options, DEFAULTS, "normalize")
    if o["lower"]:
        s = s.lower()
    if o["strip_accents"]:
        s = "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))
    if o["strip_punctuation"]:
        s = re.sub(r"[^a-zA-Z0-9]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()
