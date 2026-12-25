"""Tabla src de parquet_to_duckdb: el volcado completo de OFF (food.parquet) con las columnas comunes de los dos formatos."""
from common import barcode_sql, clean_sql, names_json_sql


def source_sql(files: list[str], zone_tags: list[str]) -> str:
    """SELECT con las columnas comunes (una fila por producto) y los filtros baratos ya aplicados."""
    in_files = "[" + ", ".join("'" + f.replace("'", "''") + "'" for f in files) + "]"
    zones = "[" + ", ".join("'" + t + "'" for t in zone_tags) + "]"
    names = names_json_sql(
        lambda l: clean_sql(f"list_filter(product_name, lambda x: x.lang = '{l}')[1].text"),
        clean_sql("list_filter(product_name, lambda x: x.lang = 'main')[1].text"))
    return f"""
        SELECT * EXCLUDE (front_full),
               CASE WHEN front_full.key IS NOT NULL THEN {{'key': front_full.key, 'rev': front_full.rev::BIGINT}} END AS front
        FROM (
        SELECT code,
               {names} AS name,
               lang AS language, brands, quantity, serving_size,
               list_filter(nutriments, lambda x: x.name = 'energy-kcal')[1]."100g"::FLOAT AS kcal,
               list_filter(nutriments, lambda x: x.name = 'proteins')[1]."100g"::FLOAT AS protein,
               list_filter(nutriments, lambda x: x.name = 'carbohydrates')[1]."100g"::FLOAT AS carbs,
               list_filter(nutriments, lambda x: x.name = 'fat')[1]."100g"::FLOAT AS fat,
               list_filter(nutriments, lambda x: x.name = 'sugars')[1]."100g"::FLOAT AS sugars,
               list_filter(nutriments, lambda x: x.name = 'saturated-fat')[1]."100g"::FLOAT AS fat_saturated,
               list_filter(nutriments, lambda x: x.name = 'fiber')[1]."100g"::FLOAT AS fiber,
               list_filter(nutriments, lambda x: x.name = 'salt')[1]."100g"::FLOAT AS salt,
               nutriscore_grade, nova_group::INTEGER AS nova_group, popularity_key::BIGINT AS popularity_key,
               stores_tags, countries_tags, last_modified_t::BIGINT AS last_modified_t,
               -- foto frontal: la del idioma del producto o la generica 'front', con rev y miniatura de 400 px
               coalesce(
                   list_filter(images, lambda x: x.key = 'front_' || lang AND x.rev IS NOT NULL AND x.sizes."400" IS NOT NULL)[1],
                   list_filter(images, lambda x: x.key = 'front' AND x.rev IS NOT NULL AND x.sizes."400" IS NOT NULL)[1]
               ) AS front_full
        FROM read_parquet({in_files})
        WHERE NOT coalesce(obsolete, false) AND {barcode_sql('code')}
          AND list_has_any(countries_tags, {zones})
        )
        """


def create_src(conn, files: list[str], zone_tags: list[str]) -> None:
    """Tabla src: un producto por barcode (el ultimo modificado). last_modified_t solo sirve para elegirlo y no se guarda."""
    conn.execute(
        f"""
        CREATE OR REPLACE TABLE src AS
        SELECT * EXCLUDE (last_modified_t) FROM ({source_sql(files, zone_tags)})
        QUALIFY row_number() OVER (PARTITION BY code ORDER BY last_modified_t DESC NULLS LAST) = 1
        """
    )
