"""Conteos sobre la tabla src."""


def count_src(conn) -> int:
    """Productos de la tabla src (un producto por barcode)."""
    count, = conn.execute("SELECT count(*) FROM src").fetchone()
    return count
