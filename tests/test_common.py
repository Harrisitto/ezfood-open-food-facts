"""common/: formato de numeros y criterio de calidad (fragmentos SQL ejecutados en DuckDB en memoria)."""
import re

import pytest

from common import (BARCODE_REGEX, KCAL_MAX, KCAL_MIN, MACRO_MAX, MACRO_MIN, MACRO_SUM_MAX, barcode_sql,
                    macros_sql, n, name_sql)

# ---------------------------------------------------------------- format.n


@pytest.mark.parametrize("value, expected", [
    (0, "0"),
    (7, "7"),
    (999, "999"),
    (1000, "1.000"),
    (1234567, "1.234.567"),
    (-1234, "-1.234"),
])
def test_n(value, expected):
    assert n(value) == expected


# ---------------------------------------------------------------- barcode_sql

_m = re.fullmatch(r"\^\[0-9\]\{(\d+),(\d+)\}\$", BARCODE_REGEX)
assert _m, f"BARCODE_REGEX con forma inesperada: {BARCODE_REGEX}"
BC_MIN, BC_MAX = int(_m.group(1)), int(_m.group(2))


def _eval(conn, expr: str, **cols):
    """Evalua `expr` sobre una fila con las columnas dadas (valores Python, None = NULL)."""
    names = list(cols)
    select = ", ".join(f"?::{'VARCHAR' if isinstance(cols[c], str) or c in ('code', 'name') else 'DOUBLE'} AS {c}"
                       for c in names)
    return conn.execute(f"SELECT {expr} FROM (SELECT {select})", [cols[c] for c in names]).fetchone()[0]


BARCODES = [
    ("0" * BC_MIN, True),                 # longitud minima, solo ceros (puede empezar por cero)
    ("9" * BC_MAX, True),                 # longitud maxima
    ("0" + "1" * (BC_MIN - 1), True),
    ("1" * (BC_MIN - 1), False),          # una menos que el minimo
    ("1" * (BC_MAX + 1), False),          # una mas que el maximo
    ("", False),
    ("1" * (BC_MIN - 1) + "a", False),    # letra
    ("1" * (BC_MIN - 1) + "-", False),
    ("1" * BC_MIN + " ", False),          # espacio al final (no se hace trim)
    (" " + "1" * BC_MIN, False),
    ("1" * BC_MIN + "\n", False),         # salto de linea final: '$' no lo acepta
    ("1" * (BC_MIN // 2) + " " + "1" * (BC_MIN // 2), False),
    ("１" * BC_MIN, False),               # digitos de ancho completo (unicode)
    ("1" * BC_MIN + ".0", False),         # como numero con decimales
    ("-" + "1" * BC_MIN, False),
]


@pytest.mark.parametrize("code, expected", BARCODES)
def test_barcode_sql(duck, code, expected):
    assert _eval(duck, barcode_sql(), code=code) is expected
    # misma respuesta que la regex en Python (fullmatch)
    assert bool(re.fullmatch(BARCODE_REGEX, code)) is expected


@pytest.mark.parametrize("length", range(BC_MIN - 2, BC_MAX + 3))
def test_barcode_sql_todas_las_longitudes(duck, length):
    assert _eval(duck, barcode_sql(), code="7" * length) is (BC_MIN <= length <= BC_MAX)


def test_barcode_sql_null_es_null(duck):
    assert _eval(duck, barcode_sql(), code=None) is None


def test_barcode_sql_columna(duck):
    assert duck.execute(f"SELECT {barcode_sql('ean')} FROM (SELECT ? AS ean)", ["0" * BC_MIN]).fetchone()[0] is True


# ---------------------------------------------------------------- name_sql

@pytest.mark.parametrize("name, expected", [
    ("Leche", True),
    (" a ", True),
    ("\x00a\x00", True),
    ("", False),
    ("   ", False),
    ("\x00", False),
    (" \x00 \x00 ", False),
    (None, False),                         # coalesce: NULL -> False (no NULL)
])
def test_name_sql(duck, name, expected):
    assert _eval(duck, name_sql(), name=name) is expected


@pytest.mark.xfail(strict=True, reason="name_sql usa trim() de DuckDB, que no quita tabuladores ni saltos de linea: "
                                       "un nombre solo con \\t o \\n pasa el criterio")
@pytest.mark.parametrize("name", ["\t", "\n", " \t\n "])
def test_name_sql_solo_espacios_de_control(duck, name):
    assert _eval(duck, name_sql(), name=name) is False


def test_name_sql_columna(duck):
    assert duck.execute(f"SELECT {name_sql('product_name')} FROM (SELECT 'x' AS product_name)").fetchone()[0] is True


# ---------------------------------------------------------------- macros_sql

EPS = 0.001


def _macros(duck, kcal, protein, carbs, fat):
    return _eval(duck, macros_sql(), kcal=kcal, protein=protein, carbs=carbs, fat=fat)


def test_constantes_coherentes():
    assert KCAL_MIN <= KCAL_MAX and MACRO_MIN <= MACRO_MAX
    assert MACRO_MIN <= MACRO_SUM_MAX - MACRO_MAX <= MACRO_MAX  # los casos de suma de abajo lo necesitan


@pytest.mark.parametrize("kcal, expected", [
    (KCAL_MIN, True),
    (KCAL_MAX, True),
    ((KCAL_MIN + KCAL_MAX) / 2, True),
    (KCAL_MIN - EPS, False),
    (KCAL_MAX + EPS, False),
    (float("nan"), False),
    (float("inf"), False),
    (float("-inf"), False),
])
def test_macros_sql_kcal(duck, kcal, expected):
    assert _macros(duck, kcal, MACRO_MIN, MACRO_MIN, MACRO_MIN) is expected


@pytest.mark.parametrize("field", ["protein", "carbs", "fat"])
@pytest.mark.parametrize("value, expected", [
    (MACRO_MIN, True),
    (MACRO_MAX, MACRO_MAX <= MACRO_SUM_MAX),
    (MACRO_MIN - EPS, False),
    (MACRO_MAX + EPS, False),
    (float("nan"), False),
])
def test_macros_sql_rango_por_macro(duck, field, value, expected):
    vals = {"protein": MACRO_MIN, "carbs": MACRO_MIN, "fat": MACRO_MIN, field: value}
    assert _macros(duck, KCAL_MIN, vals["protein"], vals["carbs"], vals["fat"]) is expected


@pytest.mark.parametrize("protein, carbs, fat, expected", [
    (MACRO_MAX, MACRO_SUM_MAX - MACRO_MAX, MACRO_MIN, True),          # suma justo en el limite
    (MACRO_MAX, MACRO_SUM_MAX - MACRO_MAX, MACRO_MIN + 0.5, False),   # suma por encima
    (MACRO_SUM_MAX / 3, MACRO_SUM_MAX / 3, MACRO_SUM_MAX / 3, True),
    (MACRO_MAX, MACRO_MAX, MACRO_MAX, 3 * MACRO_MAX <= MACRO_SUM_MAX),
])
def test_macros_sql_suma(duck, protein, carbs, fat, expected):
    assert _macros(duck, KCAL_MIN, protein, carbs, fat) is expected


@pytest.mark.parametrize("field", ["kcal", "protein", "carbs", "fat"])
def test_macros_sql_null_es_null_y_no_pasa_el_where(duck, field):
    vals = {"kcal": KCAL_MIN, "protein": MACRO_MIN, "carbs": MACRO_MIN, "fat": MACRO_MIN, field: None}
    assert _macros(duck, **vals) is None
    # en un WHERE, NULL equivale a no cumplir
    duck.execute("CREATE TEMP TABLE m(kcal DOUBLE, protein DOUBLE, carbs DOUBLE, fat DOUBLE)")
    duck.execute("INSERT INTO m VALUES (?, ?, ?, ?)", [vals["kcal"], vals["protein"], vals["carbs"], vals["fat"]])
    assert duck.execute(f"SELECT count(*) FROM m WHERE {macros_sql()}").fetchone()[0] == 0
    assert duck.execute(f"SELECT count(*) FROM m WHERE NOT ({macros_sql()})").fetchone()[0] == 0


def test_macros_sql_null_con_otro_campo_invalido_es_false(duck):
    assert _macros(duck, None, MACRO_MAX + EPS, MACRO_MIN, MACRO_MIN) is False


def test_macros_sql_columnas(duck):
    expr = macros_sql("e", "p", "c", "g")
    row = duck.execute(f"SELECT {expr} FROM (SELECT ?::DOUBLE e, ?::DOUBLE p, ?::DOUBLE c, ?::DOUBLE g)",
                       [KCAL_MAX, MACRO_MIN, MACRO_MIN, MACRO_MIN]).fetchone()
    assert row[0] is True


def test_macros_sql_con_real(duck):
    # create_products filtra columnas DOUBLE pero en parquet pueden venir como REAL/FLOAT
    row = duck.execute(f"SELECT {macros_sql()} FROM (SELECT ?::REAL kcal, ?::REAL protein, ?::REAL carbs, ?::REAL fat)",
                       [KCAL_MAX, MACRO_MAX, MACRO_SUM_MAX - MACRO_MAX, MACRO_MIN]).fetchone()
    assert row[0] is True
