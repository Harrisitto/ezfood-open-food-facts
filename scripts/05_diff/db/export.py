"""Escritura de los parquet del diff."""
from pathlib import Path


def _q(path: Path) -> str:
    return str(path).replace("'", "''")


def export_changes(conn, out: Path) -> None:
    """Escribe en `out` las filas de `clean` que estan en `changes`, con las mismas columnas y orden."""
    conn.execute(f"""
        COPY (SELECT * FROM clean WHERE barcode IN (SELECT barcode FROM changes) ORDER BY barcode)
        TO '{_q(out)}' (FORMAT parquet, COMPRESSION zstd)""")


def export_retired(conn, out: Path) -> None:
    """Escribe en `out` los barcode a retirar."""
    conn.execute(f"COPY (SELECT barcode FROM retired ORDER BY barcode) TO '{_q(out)}' (FORMAT parquet, COMPRESSION zstd)")
