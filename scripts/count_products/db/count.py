"""Conteos sobre la tabla temporal good."""


def count_good(conn, where: str = "true") -> int:
    """Productos de `good` que cumplen la condicion SQL `where`."""
    count, = conn.execute(f"SELECT count(*) FROM good WHERE {where}").fetchone()
    return count


def count_any_zone(conn, base: str) -> int:
    """Productos que cumplen `base` y estan en algun pais de las zonas (sin repetir)."""
    count, = conn.execute(
        f"SELECT count(DISTINCT g.code) FROM good g JOIN zones z ON list_contains(g.countries_tags, z.country) WHERE {base}"
    ).fetchone()
    return count
