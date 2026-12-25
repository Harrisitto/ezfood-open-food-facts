"""Conteos sobre las tablas temporales."""


def _scalar(conn, sql: str) -> int:
    count, = conn.execute(sql).fetchone()
    return count


def count_products(conn) -> int:
    """Productos del parquet de entrada."""
    return _scalar(conn, "SELECT count(*) FROM clean")


def count_products_with_brand(conn) -> int:
    return _scalar(conn, "SELECT count(*) FROM pb")


def count_products_with_brand_key(conn) -> int:
    """Productos con clave de marca."""
    return _scalar(conn, "SELECT count(*) FROM pbm")
