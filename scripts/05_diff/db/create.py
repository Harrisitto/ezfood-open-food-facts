"""Tablas del diff: lo que hay en la base (db_*), las regiones del yml y el resultado (changes, retired)."""
from pathlib import Path

# Columnas reales (float4) de la base: la entrada trae doubles, y se comparan como REAL
REAL_COLUMNS = ["kcal", "protein", "carbs", "fat", "sugars", "fat_saturated", "fiber", "salt"]
INT_COLUMNS = ["nova", "popularity"]
TEXT_COLUMNS = ["language", "brand", "brand_key", "quantity", "serving_size", "nutriscore"]


def create_macros(conn) -> None:
    """canon_name(json): el nombre con las claves ordenadas, igual venga de jsonb de Postgres o del parquet (jsonb
    reordena claves y cambia los espacios)."""
    conn.execute("""
        CREATE MACRO canon_name(j) AS (
            array_to_string(list_transform(list_sort(json_keys(j)),
                                           lambda k: k || '=' || json_extract_string(j, '$."' || k || '"')), '|'))""")


def create_regions(conn, regions: list[dict]) -> None:
    """Tabla `regions` (tag, name_en) de mappings/regions.yml: la base guarda la region por su nombre en ingles."""
    conn.execute("CREATE TABLE regions (tag VARCHAR, name_en VARCHAR)")
    conn.executemany("INSERT INTO regions VALUES (?, ?)", [(r["tag"], r["name"]["en"]) for r in regions])


def create_db_tables(conn, csvs: dict[str, Path]) -> None:
    """db_products, db_regions y db_markets desde los CSV de pg/export.py (todo texto; se convierte al comparar)."""
    for name, path in csvs.items():
        conn.execute(f"""CREATE TABLE db_{name} AS SELECT * FROM read_csv('{str(path).replace("'", "''")}',
                         header = true, all_varchar = true, allow_quoted_nulls = false)""")


def create_changes(conn) -> None:
    """Tabla `changes` (barcode, is_new): los productos de `clean` que no estan en la base o que difieren de ella en
    algo que escribe la carga. Se compara por exceso: ante la duda, cambiado."""
    col_diffs = [f"CAST(c.{k} AS REAL) IS DISTINCT FROM CAST(d.{k} AS REAL)" for k in REAL_COLUMNS]
    col_diffs += [f"CAST(c.{k} AS BIGINT) IS DISTINCT FROM CAST(d.{k} AS BIGINT)" for k in INT_COLUMNS]
    col_diffs += [f"c.{k} IS DISTINCT FROM d.{k}" for k in TEXT_COLUMNS]
    col_diffs += ["c.image_url IS DISTINCT FROM d.image_front_url", "canon_name(c.name) IS DISTINCT FROM canon_name(d.name)",
                  # la carga deja origin 'off' y status 'published'
                  "d.origin <> 'off'", "d.status <> 'published'",
                  "list_sort(list_distinct(c.region_tags)) IS DISTINCT FROM coalesce(dr.tags, []::VARCHAR[])",
                  "list_sort(list_distinct(c.market_keys)) IS DISTINCT FROM coalesce(dm.keys, []::VARCHAR[])"]
    conn.execute(f"""
        CREATE TABLE changes AS
        WITH dr AS (SELECT r.barcode, list_sort(list(g.tag)) AS tags
                    FROM db_regions r JOIN regions g ON g.name_en = r.name_en GROUP BY r.barcode),
             dm AS (SELECT barcode, list_sort(list(market)) AS keys FROM db_markets GROUP BY barcode)
        SELECT c.barcode, d.barcode IS NULL AS is_new
        FROM clean c
        LEFT JOIN db_products d ON d.barcode = c.barcode
        LEFT JOIN dr ON dr.barcode = c.barcode
        LEFT JOIN dm ON dm.barcode = c.barcode
        WHERE d.barcode IS NULL OR {" OR ".join(col_diffs)}""")


def create_retired(conn) -> None:
    """Tabla `retired` (barcode): productos de OFF publicados que `clean` ya no trae. Los de la app (origin 'ezfood') y
    los tocados hace poco (recent) no se retiran."""
    conn.execute("""
        CREATE TABLE retired AS
        SELECT barcode FROM db_products
        WHERE origin = 'off' AND status = 'published' AND recent = 'f'
          AND barcode NOT IN (SELECT barcode FROM clean)""")
