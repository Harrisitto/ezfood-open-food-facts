"""Tablas temporales de build_clean: cada funcion crea una (o un par) a partir de las anteriores.

El criterio de calidad (barcode, nombre, macros) viene de common/quality.py.
"""
from common import barcode_sql, macros_sql, name_sql


RAW_STORE_CASE = """
    -- tienda de OFF (texto libre) -> clave normalizada
    regexp_replace(
        regexp_replace(
            regexp_replace(lower(strip_accents(trim({s}))), '^(https?:)?/*(www[.-])?', ''),
            '[.-](com|net|org|eu|fr|es|de|it|pt|nl|be|ch|at|pl|uk|co[.-]uk)$', ''),
        '[^a-z0-9]', '', 'g')
"""


def norm_sql(column: str) -> str:
    """Fragmento SQL que normaliza una columna de texto libre (tienda o marca) a su clave."""
    return RAW_STORE_CASE.format(s=column)


def create_zones(conn, regions: list[dict]) -> None:
    """Tabla temporal zones(tag, zone) con las regiones de mappings/regions.yml."""
    conn.execute("CREATE TEMP TABLE zones(tag VARCHAR, zone VARCHAR)")
    conn.executemany("INSERT INTO zones VALUES (?, ?)", [(r["tag"], r.get("zone", "")) for r in regions])


def source_sql(fmt: str, files: list[str], zone_tags: list[str]) -> str:
    """SELECT con columnas comunes (una fila por producto) y los filtros baratos ya aplicados."""
    in_files = "[" + ", ".join("'" + f.replace("'", "''") + "'" for f in files) + "]"
    zones = "[" + ", ".join("'" + t + "'" for t in zone_tags) + "]"
    if fmt == "parquet":
        return f"""
        SELECT code,
               coalesce(
                   list_filter(product_name, lambda x: x.lang = lang AND trim(x.text) <> '')[1].text,
                   list_filter(product_name, lambda x: x.lang = 'main' AND trim(x.text) <> '')[1].text,
                   list_filter(product_name, lambda x: trim(x.text) <> '')[1].text) AS name,
               lang AS language, brands, quantity, serving_size,
               list_filter(nutriments, lambda x: x.name = 'energy-kcal')[1]."100g" AS kcal,
               list_filter(nutriments, lambda x: x.name = 'proteins')[1]."100g" AS protein,
               list_filter(nutriments, lambda x: x.name = 'carbohydrates')[1]."100g" AS carbs,
               list_filter(nutriments, lambda x: x.name = 'fat')[1]."100g" AS fat,
               list_filter(nutriments, lambda x: x.name = 'sugars')[1]."100g" AS sugars,
               list_filter(nutriments, lambda x: x.name = 'saturated-fat')[1]."100g" AS fat_saturated,
               list_filter(nutriments, lambda x: x.name = 'fiber')[1]."100g" AS fiber,
               list_filter(nutriments, lambda x: x.name = 'salt')[1]."100g" AS salt,
               nutriscore_grade, nova_group, popularity_key, stores_tags, countries_tags,
               last_modified_t,
               -- foto frontal: la del idioma del producto o la generica 'front', con rev y miniatura de 400 px
               coalesce(
                   list_filter(images, lambda x: x.key = 'front_' || lang AND x.rev IS NOT NULL AND x.sizes."400" IS NOT NULL)[1],
                   list_filter(images, lambda x: x.key = 'front' AND x.rev IS NOT NULL AND x.sizes."400" IS NOT NULL)[1]
               ) AS front
        FROM read_parquet({in_files})
        WHERE NOT coalesce(obsolete, false) AND {barcode_sql('code')}
          AND list_has_any(countries_tags, {zones})
        """
    # Deltas diarios: un producto OFF por linea; nutriments es un diccionario (energy-kcal_100g, ...).
    # Los campos de tipo cambiante se leen como JSON y se convierten con TRY_CAST.
    return f"""
        SELECT * EXCLUDE (front_key, images),
               CASE WHEN front_key IS NOT NULL THEN {{'key': front_key,
                   'rev': try_cast(json_extract_string(images, '$."' || front_key || '".rev') AS BIGINT)}} END AS front
        FROM (
        SELECT code,
               nullif(trim(json_extract_string(product_name, '$')), '') AS name,
               lang AS language, brands, quantity, serving_size,
               try_cast(json_extract_string(nutriments, '$."energy-kcal_100g"') AS DOUBLE) AS kcal,
               try_cast(json_extract_string(nutriments, '$."proteins_100g"') AS DOUBLE) AS protein,
               try_cast(json_extract_string(nutriments, '$."carbohydrates_100g"') AS DOUBLE) AS carbs,
               try_cast(json_extract_string(nutriments, '$."fat_100g"') AS DOUBLE) AS fat,
               try_cast(json_extract_string(nutriments, '$."sugars_100g"') AS DOUBLE) AS sugars,
               try_cast(json_extract_string(nutriments, '$."saturated-fat_100g"') AS DOUBLE) AS fat_saturated,
               try_cast(json_extract_string(nutriments, '$."fiber_100g"') AS DOUBLE) AS fiber,
               try_cast(json_extract_string(nutriments, '$."salt_100g"') AS DOUBLE) AS salt,
               nutriscore_grade,
               try_cast(json_extract_string(nova_group, '$') AS INTEGER) AS nova_group,
               try_cast(json_extract_string(popularity_key, '$') AS BIGINT) AS popularity_key,
               stores_tags, countries_tags,
               try_cast(json_extract_string(last_modified_t, '$') AS BIGINT) AS last_modified_t,
               CASE WHEN lang ~ '^[a-z]{{2,3}}$'
                         AND try_cast(json_extract_string(images, '$."front_' || lang || '".sizes."400".h') AS INTEGER) IS NOT NULL
                         AND try_cast(json_extract_string(images, '$."front_' || lang || '".rev') AS BIGINT) IS NOT NULL
                    THEN 'front_' || lang
                    WHEN try_cast(json_extract_string(images, '$.front.sizes."400".h') AS INTEGER) IS NOT NULL
                         AND try_cast(json_extract_string(images, '$.front.rev') AS BIGINT) IS NOT NULL
                    THEN 'front' END AS front_key,
               images
        FROM read_json({in_files}, format = 'newline_delimited', compression = 'auto_detect',
                       maximum_object_size = 134217728, ignore_errors = true,
                       columns = {{
                           code: 'VARCHAR', product_name: 'JSON', lang: 'VARCHAR', brands: 'VARCHAR',
                           quantity: 'VARCHAR', serving_size: 'VARCHAR', nutriments: 'JSON',
                           nutriscore_grade: 'VARCHAR', nova_group: 'JSON', popularity_key: 'JSON',
                           obsolete: 'JSON', stores_tags: 'VARCHAR[]', countries_tags: 'VARCHAR[]',
                           last_modified_t: 'JSON', images: 'JSON'}})
        WHERE lower(coalesce(json_extract_string(obsolete, '$'), '')) NOT IN ('on', '1', 'true', 'yes')
          AND {barcode_sql('code')}
          AND list_has_any(countries_tags, {zones})
        ) s
        """


def create_src(conn, fmt: str, files: list[str], zone_tags: list[str]) -> None:
    """Tabla temporal src: filas comunes de los dos formatos, un producto por barcode (el ultimo modificado)."""
    conn.execute(
        f"""
        CREATE TEMP TABLE src AS
        SELECT * FROM ({source_sql(fmt, files, zone_tags)})
        QUALIFY row_number() OVER (PARTITION BY code ORDER BY last_modified_t DESC NULLS LAST) = 1
        """
    )


def create_products(conn, zone_tags: list[str]) -> None:
    """Tabla temporal p: calidad aplicada, campos como los espera el CHECK de products (lo que no cumple un campo
    opcional pasa a NULL)."""
    conn.execute(
        """
        CREATE TEMP TABLE p AS
        SELECT code AS barcode,
               replace(trim(name), chr(0), '') AS name,
               CASE WHEN language ~ '^[a-z]{2,3}$' THEN language END AS language,
               nullif(replace(trim(split_part(brands, ',', 1)), chr(0), ''), '') AS brand,
               nullif(replace(trim(quantity), chr(0), ''), '') AS quantity,
               nullif(replace(trim(serving_size), chr(0), ''), '') AS serving_size,
               kcal::REAL AS kcal, protein::REAL AS protein, carbs::REAL AS carbs, fat::REAL AS fat,
               CASE WHEN sugars BETWEEN 0 AND 100 THEN sugars::REAL END AS sugars,
               CASE WHEN fat_saturated BETWEEN 0 AND 100 THEN fat_saturated::REAL END AS fat_saturated,
               CASE WHEN fiber BETWEEN 0 AND 100 THEN fiber::REAL END AS fiber,
               CASE WHEN salt BETWEEN 0 AND 100 THEN salt::REAL END AS salt,
               CASE WHEN lower(nutriscore_grade) IN ('a', 'b', 'c', 'd', 'e') THEN lower(nutriscore_grade) END AS nutriscore,
               CASE WHEN nova_group BETWEEN 1 AND 4 THEN nova_group::SMALLINT END AS nova,
               least(greatest(coalesce(popularity_key, 0), 0), 2147483647)::INTEGER AS popularity,
               list_filter(countries_tags, lambda x: list_contains(__ZONES__, x)) AS region_tags,
               CASE WHEN front.key IS NOT NULL AND front.rev IS NOT NULL THEN
                   'https://images.openfoodfacts.org/images/products/'
                   || CASE WHEN length(code) <= 8 THEN code
                           ELSE regexp_replace(lpad(code, 13, '0'), '^(.{3})(.{3})(.{3})(.*)$', '\\1/\\2/\\3/\\4') END
                   || '/' || front.key || '.' || front.rev || '.400.jpg' END AS image_url,
               stores_tags
        FROM src
        WHERE __BARCODE__
          AND __NAME__
          AND __MACROS__
        """.replace("__ZONES__", "[" + ", ".join("'" + t + "'" for t in zone_tags) + "]")
        .replace("__BARCODE__", barcode_sql("code"))
        .replace("__NAME__", name_sql("name"))
        .replace("__MACROS__", macros_sql("kcal", "protein", "carbs", "fat"))
    )


def create_product_stores(conn) -> None:
    """Tabla temporal ps: una fila por (producto, tienda) con la clave normalizada y el texto original."""
    conn.execute(
        f"""
        CREATE TEMP TABLE ps AS
        SELECT DISTINCT barcode, {norm_sql('s')} AS key, trim(s) AS raw
        FROM p, unnest(p.stores_tags) AS t(s)
        WHERE trim(s) <> ''
        """
    )
    conn.execute("DELETE FROM ps WHERE key = ''")


def create_product_brands(conn) -> None:
    """Tabla temporal pb: una fila por (producto, marca) con la clave normalizada y el texto original."""
    conn.execute(
        f"""
        CREATE TEMP TABLE pb AS
        SELECT DISTINCT barcode, {norm_sql('brand')} AS key, brand AS raw FROM p WHERE brand IS NOT NULL
        """
    )
    conn.execute("DELETE FROM pb WHERE key = ''")


def create_key_map(conn, table: str, entries: dict) -> None:
    """Tabla temporal `table`(key, canonical): cada clave y cada alias apuntan a la clave canonica de su entrada."""
    alias = {}
    for key, m in entries.items():
        alias[key] = key
        for a in (m.get("aliases") or []):
            alias[a] = key
    conn.execute(f"CREATE TEMP TABLE {table}(key VARCHAR, canonical VARCHAR)")
    conn.executemany(f"INSERT INTO {table} VALUES (?, ?)", list(alias.items()))


def create_product_markets(conn) -> None:
    """Tabla temporal pm: claves de tienda canonicas por producto."""
    conn.execute(
        """
        CREATE TEMP TABLE pm AS
        SELECT ps.barcode, list_sort(list(DISTINCT m.canonical)) AS market_keys
        FROM ps JOIN market_map m ON m.key = ps.key GROUP BY ps.barcode
        """
    )


def create_product_brand_keys(conn) -> None:
    """Tabla temporal pbm: clave de marca canonica por producto."""
    conn.execute(
        """
        CREATE TEMP TABLE pbm AS
        SELECT pb.barcode, any_value(b.canonical) AS brand_key
        FROM pb JOIN brand_map b ON b.key = pb.key GROUP BY pb.barcode
        """
    )
