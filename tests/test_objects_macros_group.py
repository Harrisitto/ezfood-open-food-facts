"""Compare.macro_dist / Compare.macros y Compare.group."""
import pytest

from objects.index import Compare
from objects.methods.macros import DEFAULTS as MACRO_DEFAULTS

OFFSET = MACRO_DEFAULTS["offset"]


# ---------------------------------------------------------------- macro_dist / macros

def test_macros_iguales():
    m = (250, 10, 30, 5)
    assert Compare.macro_dist(m, m) == 0.0
    assert Compare.macros(m, m) == 1.0


def test_macro_dist_relativa_a_la_referencia_mas_offset():
    # |y - x| / (x + offset) con un solo macro
    assert Compare.macro_dist((0,), (OFFSET,)) == pytest.approx(1.0)
    assert Compare.macro_dist((90,), (100,)) == pytest.approx(10 / (90 + OFFSET))


def test_macro_dist_media_de_los_macros():
    a, b = (100, 0, 0, 0), (150, 0, 0, 0)
    assert Compare.macro_dist(a, b) == pytest.approx(50 / (100 + OFFSET) / 4)


def test_macro_dist_asimetrica_a_es_la_referencia():
    assert Compare.macro_dist((0,), (10,)) != pytest.approx(Compare.macro_dist((10,), (0,)))


def test_macro_dist_none_no_cuenta():
    # un None en cualquiera de los dos lados quita ese macro de la media (y de los pesos)
    assert Compare.macro_dist((100, None, 20, 5), (100, 50, 20, 5)) == 0.0
    assert Compare.macro_dist((100, 50, 20, 5), (100, None, 20, 5)) == 0.0
    assert Compare.macro_dist((0, None), (OFFSET, 999)) == pytest.approx(1.0)


def test_macro_dist_sin_pares_comparables_es_cero():
    # Comportamiento actual: sin ningun macro comparable la distancia es 0 (y macros() da similitud 1.0)
    nones = (None, None, None, None)
    assert Compare.macro_dist(nones, (1, 2, 3, 4)) == 0.0
    assert Compare.macros(nones, (1, 2, 3, 4)) == 1.0
    assert Compare.macro_dist((), ()) == 0.0


def test_macro_dist_weights():
    a, b = (0, 0), (OFFSET, 0)  # distancias por macro: 1 y 0
    assert Compare.macro_dist(a, b) == pytest.approx(0.5)
    assert Compare.macro_dist(a, b, {"weights": [2, 1]}) == pytest.approx(2 / 3)
    assert Compare.macro_dist(a, b, {"weights": [0, 1]}) == 0.0


def test_macro_dist_weights_ignoran_los_none():
    # el peso del macro None tampoco cuenta en el total
    assert Compare.macro_dist((0, None), (OFFSET, 5), {"weights": [1, 100]}) == pytest.approx(1.0)


def test_macro_dist_offset():
    assert Compare.macro_dist((10,), (20,), {"offset": 0}) == pytest.approx(1.0)
    assert Compare.macro_dist((10,), (20,), {"offset": 10}) == pytest.approx(0.5)


def test_macros_recorta_a_cero():
    assert Compare.macro_dist((0,), (10 * OFFSET,)) > 1
    assert Compare.macros((0,), (10 * OFFSET,)) == 0.0


def test_macros_es_uno_menos_distancia():
    a, b = (250, 10, 30, 5), (260, 12, 28, 6)
    assert Compare.macros(a, b) == pytest.approx(1 - Compare.macro_dist(a, b))
    assert Compare.macros(a, b, {"offset": 1}) == pytest.approx(1 - Compare.macro_dist(a, b, {"offset": 1}))


# ---------------------------------------------------------------- group

def _near(a, b, options=None):
    """Metodo de prueba: textos numericos 'parecidos' si difieren en 1 como mucho."""
    return 1.0 if abs(int(a) - int(b)) <= (options or {}).get("tol", 1) else 0.0


def test_group_lista_vacia():
    assert Compare.group([]) == []


def test_group_transitivo():
    # 1~2 y 2~3 -> mismo grupo aunque 1 y 3 no se parezcan; 10 aparte
    out = Compare.group(["1", "10", "3", "2"], {"method": _near, "threshold": 1.0})
    assert out == [["1", "3", "2"], ["10"]]


def test_group_transitivo_cadena_larga_en_cualquier_orden():
    texts = ["5", "1", "4", "2", "3"]
    out = Compare.group(texts, {"method": _near, "threshold": 1.0})
    assert len(out) == 1 and sorted(out[0]) == sorted(texts)


def test_group_method_options_se_pasan_al_metodo():
    texts = ["1", "3", "10"]
    assert Compare.group(texts, {"method": _near, "threshold": 1.0}) == [["1"], ["3"], ["10"]]
    assert Compare.group(texts, {"method": _near, "threshold": 1.0, "method_options": {"tol": 2}}) == [["1", "3"], ["10"]]


def test_group_duplicados_y_variantes_normalizadas_van_juntos():
    texts = ["Leche", "pan", "leche", "LÉCHE!", "pan"]
    # metodo que nunca une: solo agrupa la clave normalizada
    out = Compare.group(texts, {"method": lambda a, b, o: 0.0})
    assert out == [["Leche", "leche", "LÉCHE!"], ["pan", "pan"]]


def test_group_conserva_todos_los_textos():
    texts = ["leche entera", "leche enteras", "Leche Entera", "pan de molde", "pan molde", "agua"]
    out = Compare.group(texts)
    assert sorted(t for g in out for t in g) == sorted(texts)


def test_group_orden_de_primera_aparicion_y_variantes_juntas():
    # "b" aparece antes que "A", pero dentro del grupo los iguales al normalizar ("a", "A") quedan juntos
    out = Compare.group(["a", "b", "A"], {"method": lambda x, y, o: 1.0})
    assert out == [["a", "A", "b"]]


def test_group_por_defecto_jaro_winkler():
    out = Compare.group(["leche entera", "pan", "leche enteras"])
    assert out == [["leche entera", "leche enteras"], ["pan"]]


def test_group_threshold():
    texts = ["leche entera", "leche enteras"]
    assert Compare.group(texts, {"threshold": 1.01}) == [["leche entera"], ["leche enteras"]]


def test_group_normalize_cambia_la_clave():
    out = Compare.group(["Leche", "leche"], {"method": lambda a, b, o: 0.0, "normalize": {"lower": False}})
    assert out == [["Leche"], ["leche"]]
