"""Consultas de lectura sobre las tablas temporales."""


def fetch_candidate_rows(conn, kind: str) -> list[tuple]:
    """(main, other, n_main, n_other, sim, contained, shared, shared_base, countries) por cada par de cand."""
    if kind == "markets":
        shared_sql = ("coalesce((SELECT n FROM shared s WHERE (s.main = c.main AND s.other = c.other) "
                      "OR (s.main = c.other AND s.other = c.main)), 0)")
        base_sql = "c.n_other"
    else:
        shared_sql = ("len(list_intersect((SELECT prefixes FROM kp WHERE key = c.main), "
                      "(SELECT prefixes FROM kp WHERE key = c.other)))")
        base_sql = "(SELECT len(prefixes) FROM kp WHERE key = c.other)"
    return conn.execute(
        f"""
        SELECT c.main, c.other, c.n_main, c.n_other, c.sim, c.contained,
               {shared_sql} AS shared,
               {base_sql} AS shared_base,
               coalesce(len(list_intersect(ma.regions, mb.regions)) * 1.0 / nullif(len(list_distinct(list_concat(ma.regions, mb.regions))), 0), 0) AS countries
        FROM cand c LEFT JOIN kc ma ON ma.key = c.main LEFT JOIN kc mb ON mb.key = c.other
        """
    ).fetchall()


def fetch_examples(conn, key: str, k: int = 3) -> list[str]:
    """Nombres de los primeros k productos de la clave."""
    return [r[0] for r in conn.execute("SELECT name FROM pk WHERE key = ? ORDER BY barcode LIMIT ?", [key, k]).fetchall()]


def fetch_key_regions(conn) -> dict:
    """{clave: paises}."""
    return dict(conn.execute("SELECT key, regions FROM kc").fetchall())
