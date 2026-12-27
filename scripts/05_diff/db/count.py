"""Conteos del diff."""


def count_rows(conn, table: str) -> int:
    """Filas de una tabla o vista."""
    return conn.execute(f"SELECT count(*) FROM {table}").fetchall()[0][0]


def count_changes(conn) -> tuple[int, int]:
    """(productos a subir, de ellos nuevos)."""
    return conn.execute("SELECT count(*), count(*) FILTER (WHERE is_new) FROM changes").fetchall()[0]


def count_published(conn) -> int:
    """Productos de OFF publicados en la base."""
    return conn.execute("SELECT count(*) FROM db_products WHERE origin = 'off' AND status = 'published'").fetchall()[0][0]

