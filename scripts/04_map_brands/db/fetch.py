"""Consultas de lectura que devuelven filas."""


def fetch_top_brands(conn) -> list[tuple[str, int, str]]:
    """(clave, productos, ejemplo) de las marcas, de mas a menos productos."""
    return conn.execute(
        """
        SELECT key, count(DISTINCT barcode) AS products, min(raw) AS example
        FROM pb GROUP BY key ORDER BY products DESC, key
        """
    ).fetchall()
