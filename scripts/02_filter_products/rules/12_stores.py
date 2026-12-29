"""Regla 12 - tienda: el producto tiene que tener al menos una tienda.

Se descarta el producto sin tiendas, o cuyas tiendas quedan todas vacias al normalizarlas (solo simbolos), para que
scripts/03_map_stores/ siempre deje alguna clave en market_keys. Las tiendas se normalizan con la misma clave que alli
(common.key_sql). No limpia ninguna columna: stores_tags sigue en crudo hasta ese paso.
"""
from common import key_sql


def where() -> str:
    return f"len(list_filter(stores_tags, lambda s: length({key_sql('s')}) > 0)) > 0"
