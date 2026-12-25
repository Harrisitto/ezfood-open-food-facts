"""Tabla src de jsongz_to_duckdb: los deltas diarios de OFF (.json.gz, un producto por linea) con las columnas comunes
de los dos formatos."""
from common import NAME_LANGS, barcode_sql, clean_sql, names_json_sql, nutrient_sql


def source_sql(files: list[str], zone_tags: list[str]) -> str:
    """SELECT con las columnas comunes (una fila por producto) y los filtros baratos ya aplicados."""
    in_files = "[" + ", ".join("'" + f.replace("'", "''") + "'" for f in files) + "]"
    zones = "[" + ", ".join("'" + t + "'" for t in zone_tags) + "]"
    # Deltas diarios: un producto OFF por linea; los macros van en `nutrition` (formato nuevo) o en `nutriments` (el antiguo).
    # Los campos de tipo cambiante se leen como JSON y se convierten con TRY_CAST.
    names = names_json_sql(lambda l: clean_sql(f"product_name_{l}"),
                           clean_sql("json_extract_string(product_name, '$')"))
    name_columns = " ".join(f"product_name_{l}: 'VARCHAR'," for l in NAME_LANGS)
    return f"""
        SELECT * EXCLUDE (front_key, images),
               CASE WHEN front_key IS NOT NULL THEN {{'key': front_key,
                   'rev': try_cast(json_extract_string(images, '$."' || front_key || '".rev') AS BIGINT)}} END AS front
        FROM (
        SELECT code,
               {names} AS name,
               lang AS language, brands, quantity, serving_size,
               {nutrient_sql('energy-kcal')} AS kcal,
               {nutrient_sql('proteins')} AS protein,
               {nutrient_sql('carbohydrates')} AS carbs,
               {nutrient_sql('fat')} AS fat,
               {nutrient_sql('sugars')} AS sugars,
               {nutrient_sql('saturated-fat')} AS fat_saturated,
               {nutrient_sql('fiber')} AS fiber,
               {nutrient_sql('salt')} AS salt,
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
                           code: 'VARCHAR', product_name: 'JSON', {name_columns} lang: 'VARCHAR', brands: 'VARCHAR',
                           quantity: 'VARCHAR', serving_size: 'VARCHAR', nutriments: 'JSON', nutrition: 'JSON',
                           nutriscore_grade: 'VARCHAR', nova_group: 'JSON', popularity_key: 'JSON',
                           obsolete: 'JSON', stores_tags: 'VARCHAR[]', countries_tags: 'VARCHAR[]',
                           last_modified_t: 'JSON', images: 'JSON'}})
        WHERE lower(coalesce(json_extract_string(obsolete, '$'), '')) NOT IN ('on', '1', 'true', 'yes')
          AND {barcode_sql('code')}
          AND list_has_any(countries_tags, {zones})
        ) s
        """


def create_src(conn, files: list[str], zone_tags: list[str]) -> None:
    """Tabla src: un producto por barcode (el ultimo modificado de todos los ficheros). last_modified_t solo sirve para elegirlo y no se guarda."""
    conn.execute(
        f"""
        CREATE OR REPLACE TABLE src AS
        SELECT * EXCLUDE (last_modified_t) FROM ({source_sql(files, zone_tags)})
        QUALIFY row_number() OVER (PARTITION BY code ORDER BY last_modified_t DESC NULLS LAST) = 1
        """
    )
