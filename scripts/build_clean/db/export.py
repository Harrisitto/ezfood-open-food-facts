"""Escritura del parquet limpio."""
from pathlib import Path


def export_clean(conn, out: Path) -> None:
    """Escribe el parquet limpio (un producto por fila) en `out`."""
    conn.execute(
        """
        COPY (
            SELECT p.barcode, p.name, p.language, p.brand, pbm.brand_key, p.quantity, p.serving_size, p.kcal, p.protein, p.carbs,
                   p.fat, p.sugars, p.fat_saturated, p.fiber, p.salt, p.nutriscore, p.nova, p.popularity, p.image_url,
                   list_sort(list_distinct(p.region_tags)) AS region_tags, pm.market_keys
            FROM p JOIN pm USING (barcode) LEFT JOIN pbm USING (barcode)
            WHERE len(p.region_tags) > 0
            ORDER BY p.barcode
        ) TO ? (FORMAT parquet, COMPRESSION zstd)
        """.replace("TO ?", "TO '" + str(out).replace("'", "''") + "'")
    )
