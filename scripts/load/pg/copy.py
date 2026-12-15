"""COPY a las tablas temporales de staging."""


def copy_rows(cur, target: str, rows) -> None:
    """COPY de las filas a `target` (tabla, con lista de columnas opcional). Una conexion solo admite un COPY a la
    vez: hay que llamarla una vez por tabla, una tras otra."""
    with cur.copy(f"COPY {target} FROM STDIN") as copy:
        for r in rows:
            copy.write_row(r)
