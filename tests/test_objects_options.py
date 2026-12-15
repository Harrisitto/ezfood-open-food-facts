"""options.resolve, rechazo de opciones desconocidas en cada metodo e import perezoso de Compare."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from objects.index import Compare
from objects.methods.options import resolve

ROOT = Path(__file__).resolve().parent.parent


# ---------------------------------------------------------------- resolve

def test_resolve_none_y_vacio_devuelven_los_defaults():
    defaults = {"a": 1, "b": 2}
    assert resolve(None, defaults, "m") == defaults
    assert resolve({}, defaults, "m") == defaults


def test_resolve_mezcla_sobre_los_defaults():
    assert resolve({"b": 3}, {"a": 1, "b": 2}, "m") == {"a": 1, "b": 3}


def test_resolve_no_modifica_defaults_ni_options():
    defaults, options = {"a": 1, "b": 2}, {"b": 3}
    out = resolve(options, defaults, "m")
    out["a"] = 99
    assert defaults == {"a": 1, "b": 2}
    assert options == {"b": 3}


def test_resolve_clave_desconocida_typeerror():
    with pytest.raises(TypeError) as exc:
        resolve({"a": 1, "zz": 2, "yy": 3}, {"a": 1}, "metodo_x")
    msg = str(exc.value)
    assert "metodo_x" in msg and "yy" in msg and "zz" in msg and "'a'" in msg


# ---------------------------------------------------------------- cada metodo rechaza claves desconocidas

BAD = {"no_existe": 1}

CALLS = {
    "normalize": lambda o: Compare.normalize("x", o),
    "exact": lambda o: Compare.exact("x", "y", o),
    "ratio": lambda o: Compare.ratio("x", "y", o),
    "contains": lambda o: Compare.contains("x", "y", o),
    "token_set": lambda o: Compare.token_set("x", "y", o),
    "jaro_winkler": lambda o: Compare.jaro_winkler("x", "y", o),
    "macro_dist": lambda o: Compare.macro_dist((1,), (2,), o),
    "macros": lambda o: Compare.macros((1,), (2,), o),
    "group": lambda o: Compare.group(["x", "y"], o),
}


@pytest.mark.parametrize("name", sorted(CALLS))
def test_metodo_rechaza_opcion_desconocida(name):
    with pytest.raises(TypeError, match="no_existe"):
        CALLS[name](BAD)


@pytest.mark.parametrize("name", sorted(set(CALLS) - {"normalize", "macro_dist", "macros", "group"}))
def test_metodo_rechaza_opcion_desconocida_de_normalize_anidada(name):
    with pytest.raises(TypeError, match="normalize"):
        CALLS[name]({"normalize": BAD})


def test_group_pasa_method_options_y_detecta_typos_del_metodo():
    with pytest.raises(TypeError, match="jaro_winkler"):
        Compare.group(["x", "y"], {"method_options": BAD})


def test_group_rechaza_aunque_la_lista_este_vacia():
    with pytest.raises(TypeError):
        Compare.group([], BAD)


# ---------------------------------------------------------------- import perezoso

HEAVY = ["torch", "sentence_transformers", "laya", "numpy", "transformers"]


def test_importar_compare_no_carga_dependencias_pesadas():
    code = (
        "import json, sys\n"
        f"sys.path.insert(0, {str(ROOT)!r})\n"
        "from objects.index import Compare\n"
        "Compare.jaro_winkler('a', 'b'); Compare.group(['a', 'b'])\n"
        f"print(json.dumps([m for m in {HEAVY!r} if m in sys.modules]))\n"
    )
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True,
                         env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}, cwd=str(ROOT))
    assert json.loads(out.stdout.strip().splitlines()[-1]) == []
