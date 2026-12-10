# /// script
# requires-python = ">=3.10"
# dependencies = ["duckdb", "pyyaml"]
# ///
"""Limpia y mapea productos de Open Food Facts (OFF) ANTES de llegar a Postgres.

Lee .parquet (carga mensual) o .json.gz (deltas diarios de OFF), aplica el criterio de calidad de
count_products.py, mapea paises (regions.yml) y tiendas (markets.yml) y escribe un parquet limpio que carga
load.py. Solo lee los ficheros de entrada: no toca la base de datos.

Criterio (un producto entra si cumple todo):
  - no obsoleto; barcode numerico de 8 a 14 digitos (text: puede empezar por cero)
  - nombre; kcal 0-900; proteinas, hidratos y grasa entre 0 y 100 y su suma <= 105 g por 100 g
  - al menos un pais de regions.yml y al menos una tienda que mapee a markets.yml
Lo que no mapea se descarta y sale en el informe (--report), ordenado por numero de productos.

Tiendas: se normaliza el nombre (minusculas, sin tildes, sin https://www., sin .com/.fr, sin espacios, guiones ni
signos). markets.yml dice que claves normalizadas son un supermercado (y que alias se unen a el). Si no existe, o con
--propose-markets, se propone: una entrada por clave con >= --min-products productos (las ya escritas se respetan).

Marcas: igual con brands.yml (all_brands); solo las marcas con >= --min-products productos tienen brand_key,
el resto la dejan en null y el texto queda en brand.

Salida (--output), una fila por producto: barcode, name, language, brand, brand_key, quantity, serving_size, kcal, protein, carbs,
fat, sugars, fat_saturated, fiber, salt, nutriscore, nova, popularity, image_url (miniatura frontal de images.openfoodfacts.org, o null), region_tags (etiquetas OFF, p. ej. en:spain) y
market_keys (claves de markets.yml); brand_key, en brands.yml. load.py las convierte en ids.

Ejemplos (desde la raiz del repo):
  uv run build_clean.py --input .open_food_facts/food.parquet --output /tmp/clean.parquet --report /tmp/report.txt
  uv run build_clean.py --input-format jsonl-gz --input d1.json.gz --input d2.json.gz --output ... --report ...
"""
import argparse
import sys
from pathlib import Path

import duckdb
import yaml

HERE = Path(__file__).resolve().parent
RAW_STORE_CASE = """
    -- tienda de OFF (texto libre) -> clave normalizada
    regexp_replace(
        regexp_replace(
            regexp_replace(lower(strip_accents(trim({s}))), '^(https?:)?/*(www[.-])?', ''),
            '[.-](com|net|org|eu|fr|es|de|it|pt|nl|be|ch|at|pl|uk|co[.-]uk)$', ''),
        '[^a-z0-9]', '', 'g')
"""


def norm_sql(column: str) -> str:
    return RAW_STORE_CASE.format(s=column)


def load_yaml(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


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
        WHERE NOT coalesce(obsolete, false) AND code ~ '^[0-9]{{8,14}}$'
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
          AND code ~ '^[0-9]{{8,14}}$'
          AND list_has_any(countries_tags, {zones})
        ) s
        """


def n(value: int) -> str:
    return f"{value:,}".replace(",", ".")


def sync_catalog(con, table: str, path: Path, yaml_key: str, title: str, db_table: str, propose: bool,
                 min_products: int) -> dict:
    """Devuelve las entradas de markets.yml / brands.yml; con propose, anade las claves nuevas con >= min_products
    productos (name = el texto original mas frecuente) y reescribe el fichero ordenado por productos."""
    existing = load_yaml(path).get(yaml_key, {}) if path.exists() else {}
    if not propose:
        return existing
    newly = con.execute(
        f"""
        WITH k AS (SELECT key, count(DISTINCT barcode) AS products FROM {table} GROUP BY key),
             r AS (SELECT key, raw, row_number() OVER (PARTITION BY key ORDER BY count(*) DESC, raw) AS rk
                   FROM {table} GROUP BY key, raw)
        SELECT k.key, r.raw, k.products FROM k JOIN r USING (key)
        WHERE r.rk = 1 AND k.products >= ? ORDER BY k.products DESC
        """,
        [min_products],
    ).fetchall()
    known = set(existing) | {a for m in existing.values() for a in (m.get("aliases") or [])}
    added = 0
    for key, raw, products in newly:
        if key in known:
            continue
        name = raw if raw != raw.lower() else raw.replace("-", " ").replace("_", " ").title()
        existing[key] = {"name": name, "aliases": [], "products": products}
        added += 1
    header = (
        f"# {title}: clave normalizada -> nombre que se guarda en {db_table}.\n"
        "# Propuesta generada por build_clean.py: REVISAR. name = nombre visible; aliases = otras claves normalizadas\n"
        "# (minusculas, sin tildes, sin .com/.fr, sin espacios ni signos) que son lo mismo;\n"
        "# products = numero de productos al generarla (informativo, no se lee).\n"
        "# Para fusionar dos entradas, mueve la clave de una a aliases de la otra y borra su entrada.\n"
    )
    ordered = dict(sorted(existing.items(), key=lambda kv: -(kv[1].get("products") or 0)))
    path.write_text(header + yaml.safe_dump({yaml_key: ordered}, allow_unicode=True, sort_keys=False), encoding="utf-8")
    print(f"{path.name}: {len(ordered)} entradas ({added} nuevas) -> {path}")
    return ordered


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--input", action="append", required=True, help="fichero de entrada (repetible)")
    ap.add_argument("--input-format", choices=["parquet", "jsonl-gz"], default="parquet")
    ap.add_argument("--output", required=True, help="parquet limpio")
    ap.add_argument("--report", required=True, help="informe de tiendas sin mapear")
    ap.add_argument("--markets", default=str(HERE / "markets.yml"))
    ap.add_argument("--brands", default=str(HERE / "brands.yml"))
    ap.add_argument("--regions", default=str(HERE / "regions.yml"))
    ap.add_argument("--propose", action="store_true",
                    help="(re)generar markets.yml y brands.yml: anade las claves nuevas con >= --min-products, sin tocar las existentes")
    ap.add_argument("--propose-markets", action="store_true", help="solo markets.yml")
    ap.add_argument("--min-products", type=int, default=20)
    args = ap.parse_args()

    for f in args.input:
        if not Path(f).exists():
            raise SystemExit(f"No existe {f}")
    regions = load_yaml(Path(args.regions))["regions"]
    zone_tags = [r["tag"] for r in regions]
    markets_path = Path(args.markets)
    brands_path = Path(args.brands)
    propose_markets = args.propose or args.propose_markets or not markets_path.exists()
    propose_brands = args.propose or not brands_path.exists()

    con = duckdb.connect()
    con.execute("CREATE TEMP TABLE zones(tag VARCHAR, zone VARCHAR)")
    con.executemany("INSERT INTO zones VALUES (?, ?)", [(r["tag"], r.get("zone", "")) for r in regions])

    # 1. Filas comunes de los dos formatos; un producto por barcode (el ultimo modificado)
    con.execute(
        f"""
        CREATE TEMP TABLE src AS
        SELECT * FROM ({source_sql(args.input_format, args.input, zone_tags)})
        QUALIFY row_number() OVER (PARTITION BY code ORDER BY last_modified_t DESC NULLS LAST) = 1
        """
    )
    in_zone, = con.execute("SELECT count(*) FROM src").fetchone()

    # 2. Calidad: campos como los espera el CHECK de products (lo que no cumple un campo opcional pasa a NULL)
    con.execute(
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
        WHERE code ~ '^[0-9]{8,14}$'
          AND trim(replace(coalesce(name, ''), chr(0), '')) <> ''
          AND kcal BETWEEN 0 AND 900
          AND protein BETWEEN 0 AND 100 AND carbs BETWEEN 0 AND 100 AND fat BETWEEN 0 AND 100
          AND protein + carbs + fat <= 105
        """.replace("__ZONES__", "[" + ", ".join("'" + t + "'" for t in zone_tags) + "]")
    )
    good, = con.execute("SELECT count(*) FROM p").fetchone()
    with_store, = con.execute("SELECT count(*) FROM p WHERE coalesce(len(stores_tags), 0) > 0").fetchone()

    # 3. Una fila por (producto, tienda) con la clave normalizada y el texto original
    con.execute(
        f"""
        CREATE TEMP TABLE ps AS
        SELECT DISTINCT barcode, {norm_sql('s')} AS key, trim(s) AS raw
        FROM p, unnest(p.stores_tags) AS t(s)
        WHERE trim(s) <> ''
        """
    )
    con.execute("DELETE FROM ps WHERE key = ''")

    # 4. markets.yml y brands.yml: propuesta (claves nuevas con >= min_products) o el que ya hay
    con.execute(
        f"""
        CREATE TEMP TABLE pb AS
        SELECT DISTINCT barcode, {norm_sql('brand')} AS key, brand AS raw FROM p WHERE brand IS NOT NULL
        """
    )
    con.execute("DELETE FROM pb WHERE key = ''")
    market_existing = sync_catalog(con, "ps", markets_path, "markets", "Supermercados", "all_markets",
                                   propose_markets, args.min_products)
    brand_existing = sync_catalog(con, "pb", brands_path, "brands", "Marcas", "all_brands",
                                  propose_brands, args.min_products)
    for table, existing in (("market_map", market_existing), ("brand_map", brand_existing)):
        alias = {}
        for key, m in existing.items():
            alias[key] = key
            for a in (m.get("aliases") or []):
                alias[a] = key
        con.execute(f"CREATE TEMP TABLE {table}(key VARCHAR, canonical VARCHAR)")
        con.executemany(f"INSERT INTO {table} VALUES (?, ?)", list(alias.items()))

    # 5. Mapeo y escritura
    con.execute(
        """
        CREATE TEMP TABLE pm AS
        SELECT ps.barcode, list_sort(list(DISTINCT m.canonical)) AS market_keys
        FROM ps JOIN market_map m ON m.key = ps.key GROUP BY ps.barcode
        """
    )
    con.execute(
        """
        CREATE TEMP TABLE pbm AS
        SELECT pb.barcode, any_value(b.canonical) AS brand_key
        FROM pb JOIN brand_map b ON b.key = pb.key GROUP BY pb.barcode
        """
    )
    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    con.execute(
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
    kept, = con.execute("SELECT count(*) FROM read_parquet(?)", [str(out)]).fetchone()

    # 6. Informe: lo que no se ha mapeado, ordenado por numero de productos
    unmapped = con.execute(
        """
        SELECT key, count(DISTINCT barcode) AS products, any_value(raw) AS example
        FROM ps WHERE key NOT IN (SELECT key FROM market_map)
        GROUP BY key ORDER BY products DESC, key
        """
    ).fetchall()
    total_unmapped, = con.execute(
        "SELECT count(*) FROM p WHERE barcode NOT IN (SELECT barcode FROM pm) AND coalesce(len(stores_tags), 0) > 0"
    ).fetchone()
    lines = [
        "Informe de build_clean.py",
        f"Entrada: {args.input_format}, {len(args.input)} fichero(s)",
        "",
        f"{'Productos no obsoletos, con barcode y de un pais de la zona':<62}{n(in_zone):>12}",
        f"{'... con nombre y macros completos y plausibles':<62}{n(good):>12}",
        f"{'... y con tienda':<62}{n(with_store):>12}",
        f"{'... y con tienda que mapea (SE CARGAN)':<62}{n(kept):>12}",
        f"{'Descartados porque ninguna de sus tiendas mapea':<62}{n(total_unmapped):>12}",
        "",
        "Pais de los productos cargados (un producto cuenta en cada pais):",
    ]
    for tag, zone, c in con.execute(
        """
        SELECT z.tag, z.zone, count(*) FROM read_parquet(?) o, unnest(o.region_tags) AS t(tag)
        JOIN zones z ON z.tag = t.tag GROUP BY z.tag, z.zone ORDER BY 3 DESC
        """, [str(out)]).fetchall():
        lines.append(f"  {tag:<28}{zone:<16}{n(c):>10}")
    lines += ["", f"Tiendas sin mapear ({len(unmapped)} claves, de mas a menos productos; "
              "las primeras 500). Para mapear una: anadela a markets.yml o a los aliases de otra:",
              f"  {'clave':<36}{'productos':>10}  ejemplo"]
    for key, products, example in unmapped[:500]:
        lines.append(f"  {key:<36}{n(products):>10}  {example}")
    Path(args.report).write_text("\n".join(lines) + "\n", encoding="utf-8")

    print("\n".join(lines[:9]))
    print(f"Informe: {args.report}\nSalida: {out}")
    if kept == 0:
        print("AVISO: no queda ningun producto", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
