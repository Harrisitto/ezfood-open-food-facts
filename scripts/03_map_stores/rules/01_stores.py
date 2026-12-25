"""Regla 01 - tiendas: opcionales; cada tienda distinta es una clave normalizada y no hace falta ningun mapping.

Cada tienda de OFF (texto libre) se normaliza a una clave: minusculas, sin tildes, sin "https://www.", sin sufijos
.com/.net/.es/.fr/.co.uk..., y solo a-z y 0-9 ("https://www.Carrefour.es" -> "carrefour"). Un producto sin tiendas se
carga con market_keys vacio. No se agrupan tiendas parecidas ("intermarchefrance" e "intermarche" son claves
distintas); cuando haya un buen algoritmo de agrupacion, sera una regla nueva.
"""

from common import key_sql  # noqa: E402


def normalize(column: str) -> str:
    """Fragmento SQL que normaliza una tienda (texto libre) a su clave (common.key_sql)."""
    return key_sql(column)
