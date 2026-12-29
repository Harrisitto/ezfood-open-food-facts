"""ANALYZE de las tablas de staging."""


def analyze_stg(cur) -> None:
    """Estadisticas de stg, stg_regions y stg_markets para que el planificador no use las de por defecto."""
    for table in ("stg", "stg_regions", "stg_markets"):
        cur.execute(f"ANALYZE {table}")


def analyze_targets(cur) -> None:
    """Estadisticas de products y sus relaciones: tras un reinicio de la base se pierden y el planificador adivina."""
    for table in ("products", "product_regions", "product_markets"):
        cur.execute(f"ANALYZE public_open_food_facts.{table}")
