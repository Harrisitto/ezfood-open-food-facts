"""Regla 09 - popularidad: entero entre 0 y 2.147.483.647 (el maximo de un INTEGER de Postgres).

Si falta vale 0; los valores negativos o enormes se acotan. El producto no se descarta.
"""


def columns(zone_tags: list[str]) -> list[str]:
    return ["least(greatest(coalesce(popularity_key, 0), 0), 2147483647)::INTEGER AS popularity"]
