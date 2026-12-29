"""Pipeline completo (01_jsongz_to_duckdb -> 02_filter_products -> 03_map_stores -> 04_map_brands; 05_diff y 06_load necesitan Postgres)
ejecutando los index.py como en los workflows, con un delta de juguete."""
import gzip
import json
import subprocess
import sys
from pathlib import Path

import pytest

duckdb = pytest.importorskip("duckdb")
pytest.importorskip("yaml")

ROOT = Path(__file__).resolve().parents[1]
SRC_COLUMNS = [c["name"] for c in json.loads((ROOT / "contracts" / "src.json").read_text())["tables"][0]["columns"]]


def product(code, name="Galletas", brands="Coop", stores="Carrefour", countries=("en:spain",), kcal=450, **extra):
    nutrients = {k: {"value": v} for k, v in
                 {"energy-kcal": kcal, "proteins": 7, "carbohydrates": 70, "fat": 15, "sugars": 20,
                  "saturated-fat": 5, "fiber": 3, "salt": 1}.items() if kcal is not None}
    return {"code": code, "product_name": name, "lang": "es", "brands": brands, "stores_tags": [stores] if stores else [],
            "countries_tags": list(countries), "last_modified_t": 1,
            "images": {"selected": {"front": {"es": {"rev": 1, "sizes": {"400": {"h": 400, "w": 300}}}}}},
            "nutrition": {"aggregated_set": {"nutrients": nutrients}},
            **extra}


@pytest.fixture
def run(tmp_path):
    """run('01_jsongz_to_duckdb', '--input', ...) -> salida estandar; falla si el script sale con error."""
    def _run(script, *args):
        r = subprocess.run([sys.executable, str(ROOT / "scripts" / script / "index.py"), *map(str, args)],
                           capture_output=True, text=True, cwd=ROOT)
        assert r.returncode == 0, r.stdout + r.stderr
        return r.stdout
    return _run


def write_delta(path, products):
    with gzip.open(path, "wt", encoding="utf-8") as f:
        f.write("\n".join(json.dumps(p) for p in products) + "\n")


def test_pipeline(tmp_path, run):
    delta = tmp_path / "delta.json.gz"
    write_delta(delta, [
        product("1111111111111"),                                                   # todo mapea
        product("2222222222222", brands="MarcaX", stores="Tienda rara"),            # tienda y marca raras: tambien se cargan
        product("3333333333333", stores="Intermarche France", brands="Cooperativa"),  # no se agrupa con "intermarche"
        product("4444444444444", stores="Normal"),                                  
        product("5555555555555", kcal=None),                                        # sin macros: fuera en el filtro
        product("6666666666666", countries=("en:atlantis",)),                       # fuera de zona: fuera en el conversor
        product("77", name="Barcode corto"),                                        # barcode invalido: fuera en el conversor
        product("8888888888888", brands=None),                                      # sin marca: fuera en el filtro
        product("9999999999999", stores=None),                                      # sin tienda: fuera en el filtro
        product("1212121212121", brands="!!!"),                                     # marca solo de simbolos: fuera
        product("1313131313131", stores="---"),                                     # tienda solo de simbolos: fuera
        product("1414141414141", images={}),                                        # sin foto: fuera en el filtro
    ])
    regions = ROOT / "mappings" / "regions.yml"
    p = lambda f: tmp_path / f

    run("01_jsongz_to_duckdb", "--input", delta, "--output", p("src.duckdb"), "--regions", regions)
    con = duckdb.connect(str(p("src.duckdb")), read_only=True)
    assert [r[0] for r in con.execute("DESCRIBE src").fetchall()] == SRC_COLUMNS      # cumple el contrato
    assert con.execute("SELECT count(*) FROM src").fetchone()[0] == 10
    con.close()

    run("02_filter_products", "--input", p("src.duckdb"), "--output", p("clean.parquet"), "--report", p("f.txt"),
        "--regions", regions)
    assert duckdb.sql(f"SELECT count(*) FROM '{p('clean.parquet')}'").fetchall()[0][0] == 4   # sin macros, marca, tienda ni foto
    assert "stores_tags" in [r[0] for r in duckdb.sql(f"DESCRIBE SELECT * FROM '{p('clean.parquet')}'").fetchall()]

    run("03_map_stores", "--input", p("clean.parquet"), "--output", p("stores.parquet"), "--report", p("s.txt"))
    cols = [r[0] for r in duckdb.sql(f"DESCRIBE SELECT * FROM '{p('stores.parquet')}'").fetchall()]
    assert "market_keys" in cols and "stores_tags" not in cols and "brand_key" not in cols
    assert "tienda rara" in p("s.txt").read_text().lower() or "tiendarara" in p("s.txt").read_text()

    run("04_map_brands", "--input", p("stores.parquet"), "--output", p("mapped.parquet"), "--report", p("b.txt"))
    cols = [r[0] for r in duckdb.sql(f"DESCRIBE SELECT * FROM '{p('mapped.parquet')}'").fetchall()]
    assert cols[3:5] == ["brand", "brand_key"] and cols[-1] == "market_keys" and len(cols) == 21   # orden que lee 06_load
    rows = {r[0]: r[1:] for r in duckdb.sql(
        f"SELECT barcode, brand_key, market_keys FROM '{p('mapped.parquet')}'").fetchall()}
    assert set(rows) == {"1111111111111", "2222222222222", "3333333333333", "4444444444444"}
    assert rows["1111111111111"] == ("coop", ["carrefour"])
    assert rows["2222222222222"] == ("marcax", ["tiendarara"])   # sin mappings: cada una es su propia clave
    assert rows["3333333333333"] == ("cooperativa", ["intermarchefrance"])
    assert rows["4444444444444"] == ("coop", ["normal"])
    assert all(brand and markets for brand, markets in rows.values())   # marca y tienda son obligatorias


def test_parquet_to_duckdb_delete_input(tmp_path, run):
    """El conversor del parquet completo cumple el contrato y, con --delete-input, borra el parquet al terminar."""
    parquet = tmp_path / "food.parquet"
    duckdb.sql(f"""
        COPY (SELECT '1111111111111' AS code,
                     [{{'lang': 'main', 'text': 'Galletas'}}]::STRUCT(lang VARCHAR, text VARCHAR)[] AS product_name,
                     'es' AS lang, 'Coop' AS brands, '200 g' AS quantity, '30 g' AS serving_size,
                     [{{'name': 'energy-kcal', '100g': 450.0}}, {{'name': 'proteins', '100g': 7.0}},
                      {{'name': 'carbohydrates', '100g': 70.0}}, {{'name': 'fat', '100g': 15.0}}]::STRUCT(name VARCHAR, "100g" DOUBLE)[] AS nutriments,
                     'c' AS nutriscore_grade, 3 AS nova_group, 10 AS popularity_key,
                     ['carrefour'] AS stores_tags, ['en:spain'] AS countries_tags, 1 AS last_modified_t,
                     []::STRUCT(key VARCHAR, rev INTEGER, sizes STRUCT("400" STRUCT(h INTEGER, w INTEGER)))[] AS images,
                     false AS obsolete) TO '{parquet}' (FORMAT parquet)""")
    args = ("--input", parquet, "--output", tmp_path / "src.duckdb")

    run("01_parquet_to_duckdb", *args)
    assert parquet.exists()                                  # sin la opcion no se toca

    out = run("01_parquet_to_duckdb", *args, "--delete-input")
    assert not parquet.exists() and "Borrado" in out
    con = duckdb.connect(str(tmp_path / "src.duckdb"), read_only=True)
    assert [r[0] for r in con.execute("DESCRIBE src").fetchall()] == SRC_COLUMNS
    assert con.execute("SELECT count(*) FROM src").fetchone()[0] == 1
    con.close()
