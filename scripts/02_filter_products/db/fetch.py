"""Consultas de lectura que devuelven filas."""
from pathlib import Path


def fetch_region_counts(conn, path: Path) -> list[tuple[str, int]]:
    """(tag, productos) del parquet limpio, de mas a menos; un producto cuenta en cada pais."""
    return conn.execute(
        "SELECT tag, count(*) AS n FROM read_parquet(?), unnest(region_tags) AS t(tag) GROUP BY tag ORDER BY n DESC, tag",
        [str(path)]).fetchall()
