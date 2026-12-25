"""Regla 05 - cantidad del envase y tamano de la racion: texto libre sin espacios ni caracteres NUL.

Vacio pasa a NULL; el producto no se descarta.
"""


def columns(zone_tags: list[str]) -> list[str]:
    return [f"nullif(replace(trim({c}), chr(0), ''), '') AS {c}" for c in ("quantity", "serving_size")]
