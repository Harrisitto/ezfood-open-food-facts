"""Conteos sobre las tablas temporales y el parquet limpio."""
from pathlib import Path


def _scalar(conn, sql: str, params: list | None = None) -> int:
    count, = conn.execute(sql, params or []).fetchone()
    return count


def count_src(conn) -> int:
    """Productos no obsoletos, con barcode y de un pais de la zona."""
    return _scalar(conn, "SELECT count(*) FROM src")


def count_products(conn) -> int:
    """Productos con nombre y macros completos y plausibles."""
    return _scalar(conn, "SELECT count(*) FROM p")


def count_products_with_store(conn) -> int:
    return _scalar(conn, "SELECT count(*) FROM p WHERE coalesce(len(stores_tags), 0) > 0")


def count_parquet(conn, path: Path) -> int:
    return _scalar(conn, "SELECT count(*) FROM read_parquet(?)", [str(path)])


def count_unmapped_products(conn) -> int:
    """Productos con tienda cuyas tiendas no mapean ninguna."""
    return _scalar(
        conn,
        "SELECT count(*) FROM p WHERE barcode NOT IN (SELECT barcode FROM pm) AND coalesce(len(stores_tags), 0) > 0",
    )
