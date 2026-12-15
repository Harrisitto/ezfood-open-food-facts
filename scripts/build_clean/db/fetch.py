"""Consultas de lectura que devuelven filas."""
from pathlib import Path


def fetch_catalog_candidates(conn, table: str, min_products: int) -> list[tuple[str, str, int]]:
    """(clave, texto original mas frecuente, productos) de `table` (ps o pb) con >= min_products, de mas a menos."""
    return conn.execute(
        f"""
        WITH k AS (SELECT key, count(DISTINCT barcode) AS products FROM {table} GROUP BY key),
             r AS (SELECT key, raw, row_number() OVER (PARTITION BY key ORDER BY count(*) DESC, raw) AS rk
                   FROM {table} GROUP BY key, raw)
        SELECT k.key, r.raw, k.products FROM k JOIN r USING (key)
        WHERE r.rk = 1 AND k.products >= ? ORDER BY k.products DESC
        """,
        [min_products],
    ).fetchall()


def fetch_unmapped_stores(conn) -> list[tuple[str, int, str]]:
    """(clave, productos, ejemplo) de las tiendas sin mapear, de mas a menos productos."""
    return conn.execute(
        """
        SELECT key, count(DISTINCT barcode) AS products, any_value(raw) AS example
        FROM ps WHERE key NOT IN (SELECT key FROM market_map)
        GROUP BY key ORDER BY products DESC, key
        """
    ).fetchall()


def fetch_region_counts(conn, path: Path) -> list[tuple[str, str, int]]:
    """(tag, zona, productos) del parquet limpio; un producto cuenta en cada pais."""
    return conn.execute(
        """
        SELECT z.tag, z.zone, count(*) FROM read_parquet(?) o, unnest(o.region_tags) AS t(tag)
        JOIN zones z ON z.tag = t.tag GROUP BY z.tag, z.zone ORDER BY 3 DESC
        """, [str(path)]).fetchall()
