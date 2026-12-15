"""Tablas temporales de DuckDB."""


def create_codes(conn, barcodes: list[str]) -> None:
    """Tabla temporal codes(barcode) con los productos de la base."""
    conn.execute("CREATE TEMP TABLE codes AS SELECT unnest(?::VARCHAR[]) AS barcode", [barcodes])
