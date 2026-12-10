# /// script
# requires-python = ">=3.10"
# dependencies = ["duckdb"]
# ///
"""Cuenta cuantos productos de Open Food Facts estan "bien creados" para importarlos.

Solo lee .open_food_facts/food.parquet: no escribe nada ni toca la base de datos.
Ejecutar desde la raiz del repo:  uv run count_products.py

Un producto cuenta si tiene:
  - codigo de barras numerico (8 a 14 digitos)
  - nombre
  - macros por 100 g (kcal, proteinas, hidratos, grasa) y que sean plausibles
  - al menos una tienda (stores_tags)
  - al menos un pais de la zona (España, Latinoamerica o Europa)
"""
from pathlib import Path

import duckdb

PARQUET = Path(__file__).resolve().parent / ".open_food_facts" / "food.parquet"

ZONES = {
    "España": ["en:spain"],
    "Latinoamerica": [
        "en:mexico", "en:argentina", "en:colombia", "en:chile", "en:peru", "en:ecuador", "en:uruguay",
        "en:bolivia", "en:paraguay", "en:venezuela", "en:costa-rica", "en:panama", "en:dominican-republic",
        "en:guatemala", "en:honduras", "en:el-salvador", "en:nicaragua", "en:cuba", "en:puerto-rico",
    ],
    "Europa": [
        "en:france", "en:germany", "en:italy", "en:portugal", "en:united-kingdom", "en:ireland",
        "en:netherlands", "en:belgium", "en:luxembourg", "en:switzerland", "en:austria", "en:denmark",
        "en:sweden", "en:norway", "en:finland", "en:poland", "en:czech-republic", "en:slovakia",
        "en:hungary", "en:romania", "en:bulgaria", "en:greece", "en:croatia", "en:slovenia",
        "en:lithuania", "en:latvia", "en:estonia", "en:iceland", "en:malta", "en:cyprus",
    ],
}


def n(value) -> str:
    return f"{value:,}".replace(",", ".")


def main() -> None:
    if not PARQUET.exists():
        raise SystemExit(f"No existe {PARQUET}. Descargalo con hf download (ver README).")

    con = duckdb.connect()
    con.execute("CREATE TEMP TABLE zones(zone VARCHAR, country VARCHAR)")
    con.executemany(
        "INSERT INTO zones VALUES (?, ?)",
        [(zone, country) for zone, countries in ZONES.items() for country in countries],
    )

    # Una fila por producto con lo que hace falta para decidir si esta bien creado
    con.execute(
        f"""
        CREATE TEMP TABLE p AS
        SELECT
            code,
            coalesce(obsolete, false) AS obsolete,
            code ~ '^[0-9]{{8,14}}$' AS has_barcode,
            len(list_filter(product_name, lambda x: x.text <> '')) > 0 AS has_name,
            list_filter(nutriments, lambda x: x.name = 'energy-kcal')[1]."100g" AS kcal,
            list_filter(nutriments, lambda x: x.name = 'proteins')[1]."100g" AS protein,
            list_filter(nutriments, lambda x: x.name = 'carbohydrates')[1]."100g" AS carbs,
            list_filter(nutriments, lambda x: x.name = 'fat')[1]."100g" AS fat,
            coalesce(len(stores_tags), 0) > 0 AS has_store,
            stores_tags,
            countries_tags
        FROM read_parquet('{PARQUET}')
        """
    )
    con.execute(
        """
        CREATE TEMP TABLE good AS
        SELECT *,
               (kcal IS NOT NULL AND protein IS NOT NULL AND carbs IS NOT NULL AND fat IS NOT NULL
                AND kcal BETWEEN 0 AND 900
                AND protein >= 0 AND carbs >= 0 AND fat >= 0
                AND protein + carbs + fat <= 105) AS has_macros
        FROM p
        """
    )

    print(f"Fichero: {PARQUET}\n")
    total, = con.execute("SELECT count(*) FROM good").fetchone()
    steps = [
        ("Productos en el fichero", "true"),
        ("... no obsoletos, con barcode y nombre", "NOT obsolete AND has_barcode AND has_name"),
        ("... y con macros completos y plausibles", "NOT obsolete AND has_barcode AND has_name AND has_macros"),
        ("... y con tienda", "NOT obsolete AND has_barcode AND has_name AND has_macros AND has_store"),
    ]
    for label, where in steps:
        count, = con.execute(f"SELECT count(*) FROM good WHERE {where}").fetchone()
        print(f"{label:<46}{n(count):>12}  ({count / total:6.1%})")

    base = "NOT obsolete AND has_barcode AND has_name AND has_macros AND has_store"
    print("\nBien creados (barcode, nombre, macros y tienda) por zona; un producto puede estar en varias:")
    rows = con.execute(
        f"""
        SELECT z.zone, count(DISTINCT g.code) AS products
        FROM good g JOIN zones z ON list_contains(g.countries_tags, z.country)
        WHERE {base}
        GROUP BY z.zone ORDER BY products DESC
        """
    ).fetchall()
    for zone, count in rows:
        print(f"  {zone:<16}{n(count):>10}")
    any_zone, = con.execute(
        f"SELECT count(DISTINCT g.code) FROM good g JOIN zones z ON list_contains(g.countries_tags, z.country) WHERE {base}"
    ).fetchone()
    print(f"  {'Total (sin repetir)':<16}{n(any_zone):>10}")

    print("\nPor pais (los 25 con mas productos):")
    for country, count in con.execute(
        f"""
        SELECT z.country, count(DISTINCT g.code) AS products
        FROM good g JOIN zones z ON list_contains(g.countries_tags, z.country)
        WHERE {base}
        GROUP BY z.country ORDER BY products DESC LIMIT 25
        """
    ).fetchall():
        print(f"  {country:<26}{n(count):>10}")

    # OFF guarda las tiendas como texto libre: se agrupan por nombre en minusculas
    print("\nTiendas en España (las 20 con mas productos, agrupadas por minusculas):")
    for store, count in con.execute(
        f"""
        SELECT lower(trim(s)) AS store, count(DISTINCT g.code) AS products
        FROM good g, unnest(g.stores_tags) AS t(s)
        WHERE {base} AND list_contains(g.countries_tags, 'en:spain')
        GROUP BY store ORDER BY products DESC LIMIT 20
        """
    ).fetchall():
        print(f"  {store:<26}{n(count):>10}")


if __name__ == "__main__":
    main()
