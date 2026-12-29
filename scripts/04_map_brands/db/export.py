"""Escritura del parquet con la clave de marca."""
from pathlib import Path


def export_mapped(conn, out: Path) -> int:
    """Escribe en `out` el parquet de entrada con brand_key justo despues de brand y devuelve las filas. La marca la
    exige 02_filter_products; si faltara, brand_key es NULL."""
    sql = """
        COPY (
            SELECT c.barcode, c.name, c.language, c.brand, pbm.brand_key,
                   c.* EXCLUDE (barcode, name, language, brand)
            FROM clean c LEFT JOIN pbm USING (barcode)
            ORDER BY c.barcode
        ) TO '__OUT__' (FORMAT parquet, COMPRESSION zstd)
        """
    return conn.execute(sql.replace("__OUT__", str(out).replace("'", "''"))).fetchone()[0]
