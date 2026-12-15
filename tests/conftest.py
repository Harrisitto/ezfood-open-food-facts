"""Fixtures compartidas. La raiz del repo entra en sys.path por `pythonpath` de pyproject.toml."""
import pytest


@pytest.fixture
def duck():
    """Conexion DuckDB en memoria (skip si duckdb no esta instalado)."""
    duckdb = pytest.importorskip("duckdb")
    conn = duckdb.connect()
    yield conn
    conn.close()
