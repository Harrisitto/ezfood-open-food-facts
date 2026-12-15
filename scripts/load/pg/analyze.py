"""ANALYZE de las tablas de staging."""


def analyze_stg(cur) -> None:
    """Estadisticas de stg, stg_regions y stg_markets para que el planificador no use las de por defecto."""
    for table in ("stg", "stg_regions", "stg_markets"):
        cur.execute(f"ANALYZE {table}")
