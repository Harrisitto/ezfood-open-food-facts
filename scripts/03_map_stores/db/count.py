"""Conteos sobre las tablas temporales."""


def _scalar(conn, sql: str) -> int:
    count, = conn.execute(sql).fetchone()
    return count


def count_products(conn) -> int:
    """Productos del parquet de entrada."""
    return _scalar(conn, "SELECT count(*) FROM clean")


def count_products_with_store(conn) -> int:
    return _scalar(conn, "SELECT count(*) FROM clean WHERE coalesce(len(stores_tags), 0) > 0")


def count_products_with_market(conn) -> int:
    """Productos con al menos una tienda."""
    return _scalar(conn, "SELECT count(*) FROM pm")
