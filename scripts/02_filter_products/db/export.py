"""Escritura del parquet limpio."""
from pathlib import Path


def export_clean(conn, out: Path) -> int:
    """Escribe el parquet limpio (un producto por fila) en `out` y devuelve cuantas filas ha escrito. brand y stores_tags
    van en crudo: 03_map_stores y 04_map_brands los mapean (tiendas y marcas son obligatorias, las exige el filtro)."""
    sql = """
        COPY (
            SELECT barcode, name, language, brand, quantity, serving_size, kcal, protein, carbs, fat, sugars,
                   fat_saturated, fiber, salt, nutriscore, nova, popularity, image_url,
                   list_sort(list_distinct(region_tags)) AS region_tags, stores_tags
            FROM p
            ORDER BY barcode
        ) TO '__OUT__' (FORMAT parquet, COMPRESSION zstd)
        """
    return conn.execute(sql.replace("__OUT__", str(out).replace("'", "''"))).fetchone()[0]
