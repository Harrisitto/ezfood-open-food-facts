"""Consultas de lectura sobre las tablas temporales good y zones."""


def fetch_zone_counts(conn, base: str) -> list[tuple[str, int]]:
    """(zona, productos) que cumplen `base`; un producto puede estar en varias zonas."""
    return conn.execute(
        f"""
        SELECT z.zone, count(DISTINCT g.code) AS products
        FROM good g JOIN zones z ON list_contains(g.countries_tags, z.country)
        WHERE {base}
        GROUP BY z.zone ORDER BY products DESC
        """
    ).fetchall()


def fetch_country_counts(conn, base: str, limit: int = 25) -> list[tuple[str, int]]:
    """(pais, productos) que cumplen `base`, los `limit` con mas productos."""
    return conn.execute(
        f"""
        SELECT z.country, count(DISTINCT g.code) AS products
        FROM good g JOIN zones z ON list_contains(g.countries_tags, z.country)
        WHERE {base}
        GROUP BY z.country ORDER BY products DESC LIMIT {int(limit)}
        """
    ).fetchall()


def fetch_spain_store_counts(conn, base: str, limit: int = 20) -> list[tuple[str, int]]:
    """(tienda en minusculas, productos) en España que cumplen `base`, las `limit` con mas productos."""
    return conn.execute(
        f"""
        SELECT lower(trim(s)) AS store, count(DISTINCT g.code) AS products
        FROM good g, unnest(g.stores_tags) AS t(s)
        WHERE {base} AND list_contains(g.countries_tags, 'en:spain')
        GROUP BY store ORDER BY products DESC LIMIT {int(limit)}
        """
    ).fetchall()
