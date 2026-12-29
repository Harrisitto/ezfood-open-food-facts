"""Conteos sobre las tablas temporales."""


def _scalar(conn, sql: str, params: list | None = None) -> int:
    count, = conn.execute(sql, params or []).fetchone()
    return count


def count_src(conn) -> int:
    """Productos no obsoletos, con barcode y de un pais de la zona."""
    return _scalar(conn, "SELECT count(*) FROM src")


def count_products(conn) -> int:
    """Productos que cumplen todas las reglas."""
    return _scalar(conn, "SELECT count(*) FROM p")
