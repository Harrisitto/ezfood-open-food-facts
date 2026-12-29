"""Escritura del parquet con las claves de tienda."""
from pathlib import Path


def export_mapped(conn, out: Path) -> int:
    """Escribe en `out` el parquet de entrada con market_keys en lugar de stores_tags y devuelve las filas. Las tiendas
    las exige 02_filter_products; si faltara alguna, market_keys va vacio."""
    sql = """
        COPY (
            SELECT c.* EXCLUDE (stores_tags), coalesce(pm.market_keys, []::VARCHAR[]) AS market_keys
            FROM clean c LEFT JOIN pm USING (barcode)
            ORDER BY c.barcode
        ) TO '__OUT__' (FORMAT parquet, COMPRESSION zstd)
        """
    return conn.execute(sql.replace("__OUT__", str(out).replace("'", "''"))).fetchone()[0]
