"""scripts/build_clean/db/ con datos sinteticos minimos (DuckDB en memoria, ficheros en tmp_path).

El paquete `db` de build_clean se carga aislado con otro nombre (hay un `db` en cada script y se importan como
`from db import ...`), asi que no choca con los demas ni deja `db` en sys.modules.
"""
import gzip
import importlib.util
import json
import sys
from pathlib import Path

import pytest

duckdb = pytest.importorskip("duckdb")

ROOT = Path(__file__).resolve().parent.parent
DB_DIR = ROOT / "scripts" / "build_clean" / "db"
MODULE = "_build_clean_db_under_test"

REGIONS = [{"tag": "en:spain", "zone": "iberia"}, {"tag": "en:france", "zone": "europe"}, {"tag": "en:portugal"}]
ZONE_TAGS = [r["tag"] for r in REGIONS]
MARKETS = {"mercadona": {"name": "Mercadona", "aliases": []},
           "carrefour": {"name": "Carrefour", "aliases": ["carrefourexpress"]}}
BRANDS = {"pascual": {"name": "Pascual", "aliases": None}}


@pytest.fixture(scope="module")
def db():
    """scripts/build_clean/db como modulo aislado (los imports relativos .count, .create... funcionan)."""
    spec = importlib.util.spec_from_file_location(MODULE, DB_DIR / "__init__.py",
                                                  submodule_search_locations=[str(DB_DIR)])
    mod = importlib.util.module_from_spec(spec)
    sys.modules[MODULE] = mod
    try:
        spec.loader.exec_module(mod)
        yield mod
    finally:
        for name in [m for m in sys.modules if m == MODULE or m.startswith(MODULE + ".")]:
            del sys.modules[name]


@pytest.fixture
def conn():
    c = duckdb.connect()
    yield c
    c.close()


# ---------------------------------------------------------------- datos sinteticos (deltas .json.gz)

def _nutr(kcal, protein, carbs, fat, **extra):
    d = {"energy-kcal_100g": kcal, "proteins_100g": protein, "carbohydrates_100g": carbs, "fat_100g": fat}
    d.update({k.replace("__", "-") + "_100g": v for k, v in extra.items()})
    return d


LECHE = "8410000000001"   # 13 digitos
PAN = "12345678"          # 8 digitos
RARA = "22222222"         # tienda que no mapea
SIN_TIENDA = "33333333"

JSONL_PRODUCTS = [
    # version antigua del mismo barcode: pierde contra la de last_modified_t mayor
    {"code": LECHE, "product_name": "Viejo", "lang": "es", "nutriments": _nutr(1, 1, 1, 1),
     "countries_tags": ["en:spain"], "stores_tags": ["Mercadona"], "last_modified_t": 100},
    {"code": LECHE, "product_name": "  Leche entera ", "lang": "es", "brands": "Pascual, Otra marca",
     "quantity": " 1 l ", "nutriments": _nutr(64, 3.1, 4.7, 3.6, sugars=4.7, saturated__fat=150, salt="0.1"),
     "nutriscore_grade": "B", "nova_group": 1, "popularity_key": 5_000_000_000,
     "stores_tags": ["Mercadona", "https://www.Carrefour.es", "  "], "countries_tags": ["en:spain", "en:germany"],
     "last_modified_t": 200,
     "images": {"front_es": {"rev": 7, "sizes": {"400": {"h": 400, "w": 300}}}}},
    {"code": PAN, "product_name": "Pain", "lang": "fr", "brands": "Bimbo", "nutriments": _nutr("250", 8, 50, 2),
     "nutriscore_grade": "x", "nova_group": "4", "popularity_key": -5, "stores_tags": ["Carrefour"],
     "countries_tags": ["en:france"], "last_modified_t": "300",
     "images": {"front": {"rev": 3, "sizes": {"400": {"h": 400}}}}},
    {"code": RARA, "product_name": "Rara", "lang": "es", "nutriments": _nutr(100, 1, 1, 1),
     "stores_tags": ["Tienda Rara"], "countries_tags": ["en:portugal"]},
    {"code": SIN_TIENDA, "product_name": "Sin tienda", "lang": "es", "nutriments": _nutr(100, 1, 1, 1),
     "countries_tags": ["en:spain"]},
    # pasan a src pero no a p
    {"code": "44444444", "product_name": "Macros imposibles", "nutriments": _nutr(1000, 1, 1, 1),
     "countries_tags": ["en:spain"], "stores_tags": ["Mercadona"]},
    {"code": "55555555", "product_name": "   ", "nutriments": _nutr(100, 1, 1, 1),
     "countries_tags": ["en:spain"], "stores_tags": ["Mercadona"]},
    # no pasan a src
    {"code": "11111111", "product_name": "Obsoleto", "obsolete": "on", "nutriments": _nutr(100, 1, 1, 1),
     "countries_tags": ["en:spain"]},
    {"code": "11111112", "product_name": "Obsoleto bool", "obsolete": True, "nutriments": _nutr(100, 1, 1, 1),
     "countries_tags": ["en:spain"]},
    {"code": "66666666", "product_name": "Fuera de zona", "nutriments": _nutr(100, 1, 1, 1),
     "countries_tags": ["en:germany"], "stores_tags": ["Mercadona"]},
    {"code": "1234", "product_name": "Barcode corto", "nutriments": _nutr(100, 1, 1, 1),
     "countries_tags": ["en:spain"]},
    {"code": "84100000000a", "product_name": "Barcode con letra", "nutriments": _nutr(100, 1, 1, 1),
     "countries_tags": ["en:spain"]},
]


@pytest.fixture
def jsonl_gz(tmp_path):
    path = tmp_path / "delta.json.gz"
    with gzip.open(path, "wt", encoding="utf-8") as f:
        for p in JSONL_PRODUCTS:
            f.write(json.dumps(p) + "\n")
        f.write("{esto no es json\n")  # ignore_errors = true
    return path


@pytest.fixture
def built(db, conn, jsonl_gz):
    """Pipeline completo de index.py hasta pm/pbm (sin catalogo: los mapas vienen de MARKETS/BRANDS)."""
    db.create_zones(conn, REGIONS)
    db.create_src(conn, "jsonl-gz", [str(jsonl_gz)], ZONE_TAGS)
    db.create_products(conn, ZONE_TAGS)
    db.create_product_stores(conn)
    db.create_product_brands(conn)
    db.create_key_map(conn, "market_map", MARKETS)
    db.create_key_map(conn, "brand_map", BRANDS)
    db.create_product_markets(conn)
    db.create_product_brand_keys(conn)
    return conn


def _row(conn, sql, params=()):
    cur = conn.execute(sql, list(params))
    cols = [d[0] for d in cur.description]
    return [dict(zip(cols, r)) for r in cur.fetchall()]


# ---------------------------------------------------------------- tests

def test_norm_sql(db, conn):
    cases = {
        "Mercadona": "mercadona",
        "https://www.Carrefour.es": "carrefour",
        "www-lidl.de": "lidl",
        "Día %": "dia",
        "  El Corte Inglés  ": "elcorteingles",
        "tesco.co.uk": "tesco",
        "---": "",
    }
    for raw, key in cases.items():
        assert conn.execute(f"SELECT {db.create.norm_sql('?')}", [raw]).fetchone()[0] == key, raw


def test_create_zones(db, conn):
    db.create_zones(conn, REGIONS)
    assert sorted(conn.execute("SELECT tag, zone FROM zones").fetchall()) == [
        ("en:france", "europe"), ("en:portugal", ""), ("en:spain", "iberia")]


def test_src_filtros_baratos_y_ultimo_modificado(db, conn, jsonl_gz):
    db.create_src(conn, "jsonl-gz", [str(jsonl_gz)], ZONE_TAGS)
    codes = sorted(r[0] for r in conn.execute("SELECT code FROM src").fetchall())
    assert codes == sorted([LECHE, PAN, RARA, SIN_TIENDA, "44444444", "55555555"])
    assert db.count_src(conn) == 6
    assert conn.execute("SELECT name FROM src WHERE code = ?", [LECHE]).fetchone()[0] == "Leche entera"
    # campos de tipo cambiante convertidos con TRY_CAST
    assert conn.execute("SELECT kcal, nova_group, last_modified_t FROM src WHERE code = ?", [PAN]).fetchone() == (
        250.0, 4, 300)


def test_counts(built, db):
    assert db.count_src(built) == 6
    assert db.count_products(built) == 4            # sin macros imposibles ni nombre vacio
    assert db.count_products_with_store(built) == 3  # SIN_TIENDA no tiene
    assert db.count_unmapped_products(built) == 1   # RARA


def test_products_campos(built):
    rows = {r["barcode"]: r for r in _row(built, "SELECT * FROM p")}
    assert set(rows) == {LECHE, PAN, RARA, SIN_TIENDA}
    leche, pan = rows[LECHE], rows[PAN]
    assert leche["name"] == "Leche entera"
    assert leche["language"] == "es"
    assert leche["brand"] == "Pascual"                       # primera marca de la lista
    assert leche["quantity"] == "1 l"
    assert leche["fat_saturated"] is None                   # fuera de 0-100 -> NULL
    assert leche["salt"] == pytest.approx(0.1)               # venia como texto
    assert leche["nutriscore"] == "b"
    assert leche["nova"] == 1
    assert leche["popularity"] == 2147483647                 # recortado a int4
    assert leche["region_tags"] == ["en:spain"]              # en:germany no es de la zona
    assert leche["image_url"] == ("https://images.openfoodfacts.org/images/products/841/000/000/0001/"
                                  "front_es.7.400.jpg")
    assert pan["nutriscore"] is None and pan["nova"] == 4 and pan["popularity"] == 0
    assert pan["image_url"] == "https://images.openfoodfacts.org/images/products/12345678/front.3.400.jpg"
    assert rows[RARA]["image_url"] is None and rows[RARA]["brand"] is None


def test_product_stores_y_markets(built):
    ps = sorted(built.execute("SELECT barcode, key, raw FROM ps").fetchall())
    assert ps == sorted([(LECHE, "mercadona", "Mercadona"), (LECHE, "carrefour", "https://www.Carrefour.es"),
                         (PAN, "carrefour", "Carrefour"), (RARA, "tiendarara", "Tienda Rara")])
    pm = dict(built.execute("SELECT barcode, market_keys FROM pm").fetchall())
    assert pm == {LECHE: ["carrefour", "mercadona"], PAN: ["carrefour"]}


def test_key_map_alias_apunta_a_la_canonica(db, conn):
    db.create_key_map(conn, "market_map", MARKETS)
    assert dict(conn.execute("SELECT key, canonical FROM market_map").fetchall()) == {
        "mercadona": "mercadona", "carrefour": "carrefour", "carrefourexpress": "carrefour"}


def test_brands(built):
    assert sorted(built.execute("SELECT barcode, key FROM pb").fetchall()) == [(PAN, "bimbo"), (LECHE, "pascual")]
    assert built.execute("SELECT barcode, brand_key FROM pbm").fetchall() == [(LECHE, "pascual")]


def test_fetch_unmapped_stores(built, db):
    assert db.fetch_unmapped_stores(built) == [("tiendarara", 1, "Tienda Rara")]


def test_fetch_catalog_candidates(built, db):
    assert db.fetch_catalog_candidates(built, "ps", 2) == [("carrefour", "Carrefour", 2)]  # empate: el raw menor
    todos = db.fetch_catalog_candidates(built, "ps", 1)
    assert todos[0] == ("carrefour", "Carrefour", 2)
    assert sorted(todos[1:]) == [("mercadona", "Mercadona", 1), ("tiendarara", "Tienda Rara", 1)]
    assert sorted(db.fetch_catalog_candidates(built, "pb", 1)) == [("bimbo", "Bimbo", 1), ("pascual", "Pascual", 1)]


def test_export_y_lectura_del_parquet(built, db, tmp_path):
    out = tmp_path / "clean.parquet"
    db.export_clean(built, out)
    assert db.count_parquet(built, out) == 2  # solo los que tienen tienda que mapea
    rows = _row(built, "SELECT barcode, brand_key, region_tags, market_keys FROM read_parquet(?)", [str(out)])
    assert rows == [
        {"barcode": PAN, "brand_key": None, "region_tags": ["en:france"], "market_keys": ["carrefour"]},
        {"barcode": LECHE, "brand_key": "pascual", "region_tags": ["en:spain"],
         "market_keys": ["carrefour", "mercadona"]},
    ]
    assert sorted(db.fetch_region_counts(built, out)) == [("en:france", "europe", 1), ("en:spain", "iberia", 1)]


def test_export_ruta_con_comilla(built, db, tmp_path):
    out = tmp_path / "it's clean.parquet"
    db.export_clean(built, out)
    assert db.count_parquet(built, out) == 2


# ---------------------------------------------------------------- entrada parquet (carga mensual)

def _write_parquet(conn, path: Path) -> None:
    """Parquet minimo con la forma del de OFF: listas de structs para nombre, nutrientes e imagenes."""
    conn.execute(f"""
        COPY (
            SELECT * FROM (VALUES
                ('{LECHE}', [{{'lang': 'es', 'text': ' '}}, {{'lang': 'main', 'text': 'Leche'}}], 'es',
                 [{{'name': 'energy-kcal', '100g': 64.0}}, {{'name': 'proteins', '100g': 3.0}},
                  {{'name': 'carbohydrates', '100g': 4.0}}, {{'name': 'fat', '100g': 3.0}}],
                 false, ['en:spain'], ['Mercadona'], 200::BIGINT,
                 [{{'key': 'front_es', 'rev': 5::BIGINT, 'sizes': {{'400': {{'h': 400}}}}}}]),
                ('{LECHE}', [{{'lang': 'es', 'text': 'Viejo'}}], 'es',
                 [{{'name': 'energy-kcal', '100g': 64.0}}, {{'name': 'proteins', '100g': 3.0}},
                  {{'name': 'carbohydrates', '100g': 4.0}}, {{'name': 'fat', '100g': 3.0}}],
                 false, ['en:spain'], ['Mercadona'], 100::BIGINT, NULL),
                ('{PAN}', [{{'lang': 'de', 'text': 'Brot'}}], 'fr',
                 [{{'name': 'energy-kcal', '100g': 250.0}}],
                 NULL, ['en:france'], ['Carrefour'], 300::BIGINT,
                 [{{'key': 'front', 'rev': 2::BIGINT, 'sizes': {{'400': {{'h': 400}}}}}}]),
                ('11111111', [{{'lang': 'es', 'text': 'Obsoleto'}}], 'es', [], true, ['en:spain'], [], 1::BIGINT, NULL),
                ('66666666', [{{'lang': 'es', 'text': 'Fuera'}}], 'es', [], false, ['en:germany'], [], 1::BIGINT, NULL),
                ('123', [{{'lang': 'es', 'text': 'Corto'}}], 'es', [], false, ['en:spain'], [], 1::BIGINT, NULL)
            ) t(code, product_name, lang, nutriments, obsolete, countries_tags, stores_tags, last_modified_t, images)
        ) TO '{path}' (FORMAT parquet)
    """)
    # columnas que el SELECT espera y no importan aqui
    conn.execute(f"""
        COPY (SELECT *, NULL::VARCHAR AS brands, NULL::VARCHAR AS quantity, NULL::VARCHAR AS serving_size,
                     NULL::VARCHAR AS nutriscore_grade, NULL::INTEGER AS nova_group, NULL::BIGINT AS popularity_key
              FROM read_parquet('{path}')) TO '{path}.full' (FORMAT parquet)
    """)


def test_src_y_products_desde_parquet(db, conn, tmp_path):
    src = tmp_path / "food.parquet"
    _write_parquet(conn, src)
    full = str(src) + ".full"
    db.create_src(conn, "parquet", [full], ZONE_TAGS)
    assert db.count_src(conn) == 2
    names = dict(conn.execute("SELECT code, name FROM src").fetchall())
    assert names == {LECHE: "Leche", PAN: "Brot"}  # nombre: idioma del producto, 'main' o el primero no vacio
    db.create_products(conn, ZONE_TAGS)
    assert db.count_products(conn) == 1  # PAN no tiene macros completos
    url = conn.execute("SELECT image_url FROM p").fetchone()[0]
    assert url == "https://images.openfoodfacts.org/images/products/841/000/000/0001/front_es.5.400.jpg"
