"""Ayudas de DuckDB compartidas entre scripts."""


def create_clean_view(conn, input_path: str) -> None:
    """Vista `clean` sobre el parquet limpio de filter_products."""
    conn.execute("CREATE VIEW clean AS SELECT * FROM read_parquet('" + str(input_path).replace("'", "''") + "')")
