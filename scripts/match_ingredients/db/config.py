"""Ajustes de la conexion de DuckDB."""


def set_lambda_syntax(conn) -> None:
    """Permite las lambdas con flecha simple (x -> ...) en las consultas."""
    conn.execute("SET lambda_syntax='ENABLE_SINGLE_ARROW'")
