"""05_diff: que cuenta como cambio. Prueba la comparacion de db/create.py sobre tablas de DuckDB, sin Postgres."""
import importlib.util
from pathlib import Path

import pytest

duckdb = pytest.importorskip("duckdb")

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("diff_create", ROOT / "scripts" / "05_diff" / "db" / "create.py")
diff_create = importlib.util.module_from_spec(spec)
spec.loader.exec_module(diff_create)

CLEAN = dict(barcode="1", name='{"en":"Cookies","es":"Galletas"}', language="es", brand="Coop", brand_key="coop",
             quantity="200 g", serving_size=None, kcal=450.0, protein=7.0, carbs=70.0, fat=15.0, sugars=12.3,
             fat_saturated=None, fiber=3.0, salt=1.0, nutriscore="c", nova=3, popularity=10, image_url=None,
             region_tags=["en:spain"], market_keys=["carrefour"])
# Lo que devuelve Postgres para ese mismo producto: jsonb (claves reordenadas, con espacios), numeros como texto
DB = dict(barcode="1", name='{"es": "Galletas", "en": "Cookies"}', language="es", brand="Coop", brand_key="coop",
          quantity="200 g", serving_size=None, kcal="450", protein="7", carbs="70", fat="15", sugars="12.3",
          fat_saturated=None, fiber="3", salt="1", nutriscore="c", nova="3", popularity="10", image_front_url=None,
          origin="off", status="published", recent="f")


def changes(clean_rows, db_rows, db_regions=(), db_markets=()):
    """{barcode: is_new} de los productos que el diff sube."""
    con = duckdb.connect()
    con.execute("CREATE TABLE clean (barcode VARCHAR, name VARCHAR, language VARCHAR, brand VARCHAR, brand_key VARCHAR, "
                "quantity VARCHAR, serving_size VARCHAR, kcal DOUBLE, protein DOUBLE, carbs DOUBLE, fat DOUBLE, "
                "sugars DOUBLE, fat_saturated DOUBLE, fiber DOUBLE, salt DOUBLE, nutriscore VARCHAR, nova BIGINT, "
                "popularity BIGINT, image_url VARCHAR, region_tags VARCHAR[], market_keys VARCHAR[])")
    con.executemany(f"INSERT INTO clean VALUES ({', '.join('?' * len(CLEAN))})", [list(r.values()) for r in clean_rows])
    con.execute(f"CREATE TABLE db_products ({', '.join(f'{k} VARCHAR' for k in DB)})")
    if db_rows:
        con.executemany(f"INSERT INTO db_products VALUES ({', '.join('?' * len(DB))})", [list(r.values()) for r in db_rows])
    con.execute("CREATE TABLE db_regions (barcode VARCHAR, name_en VARCHAR)")
    con.execute("CREATE TABLE db_markets (barcode VARCHAR, market VARCHAR)")
    for table, rows in (("db_regions", db_regions), ("db_markets", db_markets)):
        for row in rows:
            con.execute(f"INSERT INTO {table} VALUES (?, ?)", list(row))
    diff_create.create_macros(con)
    diff_create.create_regions(con, [{"tag": "en:spain", "name": {"en": "Spain"}}, {"tag": "en:france", "name": {"en": "France"}}])
    diff_create.create_changes(con)
    return dict(con.execute("SELECT barcode, is_new FROM changes").fetchall())


def one(clean=None, db=None, regions=(("1", "Spain"),), markets=(("1", "carrefour"),)):
    return changes([{**CLEAN, **(clean or {})}], [{**DB, **(db or {})}], regions, markets)


def test_igual_no_cambia():
    # el jsonb reordena las claves y el float4 llega como texto: no es un cambio
    assert one() == {}


@pytest.mark.parametrize("clean, db", [
    ({"kcal": 451.0}, {}),
    ({"name": '{"en":"Cookies","es":"Otro"}'}, {}),
    ({"brand_key": "otra"}, {}),
    ({"sugars": None}, {}),                  # None contra 12.3
    ({}, {"sugars": None}),
    ({"nova": 4}, {}),
    ({"image_url": "x"}, {}),
    ({}, {"status": "retired"}),             # la carga lo vuelve a publicar
    ({}, {"origin": "ezfood"}),              # y lo deja de OFF
])
def test_cambia(clean, db):
    assert one(clean, db) == {"1": False}


def test_cambian_regiones_y_tiendas():
    assert one(regions=[]) == {"1": False}
    assert one(regions=[("1", "Spain"), ("1", "France")]) == {"1": False}
    assert one(markets=[]) == {"1": False}
    assert one(markets=[("1", "carrefour"), ("1", "lidl")]) == {"1": False}
    assert one(clean={"region_tags": ["en:spain", "en:spain"]}) == {}   # repetidos: el mismo conjunto


def test_nuevo():
    assert changes([CLEAN], []) == {"1": True}
