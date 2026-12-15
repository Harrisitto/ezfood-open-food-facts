"""Metodos de texto de Compare: normalize, exact, ratio, contains, token_set, jaro_winkler."""
import pytest

from objects.index import Compare


# ---------------------------------------------------------------- normalize

@pytest.mark.parametrize("raw, expected", [
    ("  Café, CON   Leche! ", "cafe con leche"),
    ("ÁÉÍÓÚ ñ ü", "aeiou n u"),
    ("Leche\tentera\n", "leche entera"),
    ("coca-cola 1,5L", "coca cola 1 5l"),
    ("", ""),
    ("   ", ""),
    ("!!!", ""),
])
def test_normalize_por_defecto(raw, expected):
    assert Compare.normalize(raw) == expected


def test_normalize_sin_lower_conserva_mayusculas():
    assert Compare.normalize("Café CON Leche", {"lower": False}) == "Cafe CON Leche"


def test_normalize_sin_strip_punctuation_solo_colapsa_espacios():
    assert Compare.normalize("  Café,   leche! ", {"strip_punctuation": False}) == "cafe, leche!"


def test_normalize_sin_strip_accents_borra_las_letras_acentuadas():
    # Comportamiento actual: el filtro de signos solo deja [a-zA-Z0-9], asi que sin quitar tildes la letra
    # acentuada desaparece entera ("cafe" -> "caf").
    assert Compare.normalize("café", {"strip_accents": False}) == "caf"


def test_normalize_todo_desactivado_solo_colapsa_espacios():
    o = {"lower": False, "strip_accents": False, "strip_punctuation": False}
    assert Compare.normalize("  Café,\t ¡Sí!  ", o) == "Café, ¡Sí!"


def test_normalize_alfabetos_no_latinos_quedan_vacios():
    # Comportamiento actual (ver test_exact_textos_no_latinos_distintos): cirilico, griego... -> "".
    assert Compare.normalize("молоко") == ""


# ---------------------------------------------------------------- exact

@pytest.mark.parametrize("a, b, expected", [
    ("Leche entera", "leche  ENTERA", 1.0),
    ("Café", "cafe", 1.0),
    ("leche", "leche!", 1.0),
    ("leche entera", "entera leche", 0.0),
    ("leche", "lech", 0.0),
])
def test_exact(a, b, expected):
    assert Compare.exact(a, b) == expected


def test_exact_con_normalize_sin_lower():
    assert Compare.exact("Leche", "leche", {"normalize": {"lower": False}}) == 0.0


@pytest.mark.xfail(strict=True, reason="exact no comprueba vacios: dos textos que normalizan a '' (vacios, solo "
                                       "signos o alfabetos no latinos) dan 1.0; contains/jaro_winkler/token_set dan 0.0")
@pytest.mark.parametrize("a, b", [("", ""), ("!!!", "???"), ("молоко", "хлеб")])
def test_exact_textos_vacios_tras_normalizar(a, b):
    assert Compare.exact(a, b) == 0.0


# ---------------------------------------------------------------- ratio

def test_ratio_iguales_tras_normalizar():
    assert Compare.ratio("Café con leche", "cafe  con LECHE") == 1.0


def test_ratio_valor_conocido():
    # difflib: 2 * coincidencias / longitud total -> "abcd" vs "abce": 2*3/8
    assert Compare.ratio("abcd", "abce") == pytest.approx(0.75)


def test_ratio_disjuntos():
    assert Compare.ratio("abc", "xyz") == 0.0


def test_ratio_rango():
    r = Compare.ratio("leche entera", "leche desnatada")
    assert 0.0 < r < 1.0


def test_ratio_autojunk_solo_afecta_a_textos_largos():
    a, b = "ab" * 150, "ab" * 149 + "ba"
    assert Compare.ratio(a, b, {"autojunk": False}) > Compare.ratio(a, b, {"autojunk": True})


@pytest.mark.xfail(strict=True, reason="ratio de dos textos vacios tras normalizar es 1.0 (SequenceMatcher), "
                                       "a diferencia de jaro_winkler/token_set/contains que dan 0.0")
@pytest.mark.parametrize("a, b", [("", ""), ("!!!", "???")])
def test_ratio_textos_vacios_tras_normalizar(a, b):
    assert Compare.ratio(a, b) == 0.0


# ---------------------------------------------------------------- contains

@pytest.mark.parametrize("a, b, expected", [
    ("leche entera", "leche", 1.0),
    ("leche", "leche entera", 1.0),          # simetrico por defecto
    ("Leche ENTERA", "léche", 1.0),
    ("leche", "pan", 0.0),
    ("salsa", "sal", 1.0),                    # subcadena de caracteres, no de palabras
    ("", "leche", 0.0),
    ("leche", "", 0.0),
    ("", "", 0.0),
    ("!!!", "leche", 0.0),
])
def test_contains(a, b, expected):
    assert Compare.contains(a, b) == expected


def test_contains_directional():
    o = {"directional": True}
    assert Compare.contains("leche entera", "leche", o) == 1.0
    assert Compare.contains("leche", "leche entera", o) == 0.0


# ---------------------------------------------------------------- token_set

@pytest.mark.parametrize("a, b, expected", [
    ("leche entera", "entera leche", 1.0),
    ("Leche, entera!", "leche entera", 1.0),
    ("leche entera", "leche desnatada", 1 / 3),
    ("leche leche entera", "leche entera", 1.0),   # conjuntos: las repeticiones no cuentan
    ("leche", "pan", 0.0),
    ("", "", 0.0),
    ("", "leche", 0.0),
])
def test_token_set(a, b, expected):
    assert Compare.token_set(a, b) == pytest.approx(expected)


# ---------------------------------------------------------------- jaro_winkler

def test_jaro_winkler_martha():
    assert Compare.jaro_winkler("MARTHA", "MARHTA") == pytest.approx(0.961111, abs=1e-6)


@pytest.mark.parametrize("a, b, expected", [
    ("DWAYNE", "DUANE", 0.84),
    ("DIXON", "DICKSONX", 0.813333),
])
def test_jaro_winkler_valores_clasicos(a, b, expected):
    assert Compare.jaro_winkler(a, b) == pytest.approx(expected, abs=1e-6)


def test_jaro_winkler_sin_prefijo_es_jaro():
    # p = 0 -> Jaro puro: MARTHA/MARHTA = (6/6 + 6/6 + (6 - 1)/6) / 3
    assert Compare.jaro_winkler("MARTHA", "MARHTA", {"p": 0}) == pytest.approx(17 / 18)


def test_jaro_winkler_prefix_len():
    base = Compare.jaro_winkler("MARTHA", "MARHTA", {"p": 0})
    # prefijo comun "MAR" (3), limitado por prefix_len
    assert Compare.jaro_winkler("MARTHA", "MARHTA", {"prefix_len": 2}) == pytest.approx(base + 2 * 0.1 * (1 - base))
    assert Compare.jaro_winkler("MARTHA", "MARHTA", {"prefix_len": 0}) == pytest.approx(base)


@pytest.mark.parametrize("a, b, expected", [
    ("leche", "leche", 1.0),
    ("Café", "cafe", 1.0),       # iguales tras normalizar
    ("", "", 0.0),               # vacios: 0, no 1
    ("!!!", "", 0.0),
    ("", "leche", 0.0),
    ("leche", "", 0.0),
    ("abc", "xyz", 0.0),         # sin coincidencias
])
def test_jaro_winkler_casos_limite(a, b, expected):
    assert Compare.jaro_winkler(a, b) == expected


def test_jaro_winkler_simetrico_y_en_rango():
    pares = [("leche entera", "leche enteras"), ("mercadona", "carrefour"), ("a", "ab")]
    for a, b in pares:
        s = Compare.jaro_winkler(a, b)
        assert 0.0 <= s <= 1.0
        assert s == pytest.approx(Compare.jaro_winkler(b, a))
