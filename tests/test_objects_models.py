"""embedding/embed, rerank y laya.

Sin modelos (siempre): opciones desconocidas, rerank([]) y laya con un modulo `laya` falso.
Con modelos reales: solo con OFF_TEST_MODELS=1 y las librerias instaladas (descargan checkpoints la primera vez).
"""
import importlib
import os
import sys
import types

import pytest

from objects.index import Compare

laya_mod = importlib.import_module("objects.methods.laya")
embedding_mod = importlib.import_module("objects.methods.embedding")
rerank_mod = importlib.import_module("objects.methods.rerank")

needs_models = pytest.mark.skipif(os.environ.get("OFF_TEST_MODELS") != "1",
                                  reason="tests con modelos reales: define OFF_TEST_MODELS=1 para ejecutarlos")


# ---------------------------------------------------------------- sin modelos: opciones

@pytest.mark.parametrize("call", [
    lambda: Compare.embed(["x"], {"no_existe": 1}),
    lambda: Compare.embedding("x", "y", {"no_existe": 1}),
    lambda: Compare.rerank([("x", "y")], {"no_existe": 1}),
    lambda: Compare.rerank([], {"no_existe": 1}),
], ids=["embed", "embedding", "rerank", "rerank_vacio"])
def test_opcion_desconocida_falla_antes_de_cargar_el_modelo(call, monkeypatch):
    # las opciones se resuelven antes de importar numpy o cargar el modelo
    def boom(*a, **k):
        raise AssertionError("no deberia cargar el modelo")

    monkeypatch.setattr(embedding_mod, "_model", boom)
    monkeypatch.setattr(rerank_mod, "_model", boom)
    with pytest.raises(TypeError, match="no_existe"):
        call()


def test_rerank_vacio_no_carga_modelo(monkeypatch):
    np = pytest.importorskip("numpy")
    monkeypatch.setattr(rerank_mod, "_model", lambda *a, **k: pytest.fail("no deberia cargar el modelo"))
    out = Compare.rerank([])
    assert isinstance(out, np.ndarray) and out.shape == (0,) and out.dtype == np.float32


def test_laya_opcion_desconocida_no_importa_laya(monkeypatch):
    laya_mod._router.cache_clear()
    monkeypatch.delitem(sys.modules, "laya", raising=False)
    with pytest.raises(TypeError, match="no_existe"):
        Compare.laya("a", "b", {"no_existe": 1})
    assert "laya" not in sys.modules


# ---------------------------------------------------------------- sin modelos: laya con un modulo falso

class FakeRouter:
    instances = 0
    answer: dict = {}
    calls: list = []

    def __init__(self):
        type(self).instances += 1

    def predict(self, data, questions):
        type(self).calls.append((data, questions))
        return {"answers": {name: dict(type(self).answer) for name in questions}}


@pytest.fixture
def fake_laya(monkeypatch):
    """Inyecta un modulo `laya` falso y limpia la cache del Router antes y despues."""
    module = types.ModuleType("laya")
    router = type("Router", (FakeRouter,), {"instances": 0, "answer": {}, "calls": []})
    module.Router = router
    monkeypatch.setitem(sys.modules, "laya", module)
    laya_mod._router.cache_clear()
    yield router
    laya_mod._router.cache_clear()


@pytest.mark.parametrize("answer, expected", [
    ({"choice": "yes", "probabilities": {"yes": 0.83, "no": 0.17}}, 0.83),
    ({"choice": "no", "probabilities": {"yes": 0.4, "no": 0.6}}, 0.4),
    ({"choice": "no", "probs": {"yes": 0.25, "no": 0.75}}, 0.25),
    ({"choice": "yes"}, 1.0),                                   # sin probabilidades: la eleccion
    ({"choice": "no"}, 0.0),
    ({"choice": "yes", "probabilities": {}}, 1.0),             # dict vacio = sin probabilidades
    ({"choice": "yes", "probabilities": {"no": 0.1}}, 1.0),    # falta la positiva: la eleccion
])
def test_laya_extrae_la_probabilidad(fake_laya, answer, expected):
    fake_laya.answer = answer
    assert Compare.laya("a", "b") == pytest.approx(expected)


def test_laya_peticion_y_router_reutilizado(fake_laya):
    fake_laya.answer = {"choice": "yes", "probabilities": {"yes": 0.9}}
    a, b = {"name": "Mercadona"}, {"name": "Mercadona SA"}
    Compare.laya(a, b)
    Compare.laya(a, b)
    assert fake_laya.instances == 1  # lru_cache: un solo Router
    data, questions = fake_laya.calls[0]
    assert data == {"a": a, "b": b}
    defaults = laya_mod.DEFAULTS
    assert questions == {defaults["task"]: {"type": "choice", "instructions": defaults["instructions"],
                                            "criteria": defaults["criteria"]}}


def test_laya_options_task_y_positive(fake_laya):
    fake_laya.answer = {"choice": "no", "probabilities": {"si": 0.3, "no": 0.7}}
    o = {"task": "igual", "positive": "no", "criteria": {"si": "...", "no": "..."}, "instructions": "A o B"}
    assert Compare.laya("a", "b", o) == pytest.approx(0.7)
    _, questions = fake_laya.calls[-1]
    assert questions == {"igual": {"type": "choice", "instructions": "A o B", "criteria": o["criteria"]}}


# ---------------------------------------------------------------- con modelos reales (opt-in)

@needs_models
@pytest.mark.models
def test_embed_y_embedding_real():
    np = pytest.importorskip("numpy")
    pytest.importorskip("sentence_transformers")
    v = Compare.embed(["leche entera", "whole milk", "tornillo"], {"device": "cpu"})
    assert v.shape[0] == 3 and v.dtype == np.float32
    assert np.allclose(np.linalg.norm(v, axis=1), 1.0, atol=1e-3)
    assert Compare.embed([], {"device": "cpu"}).shape == (0, v.shape[1])
    assert float(v[0] @ v[1]) > float(v[0] @ v[2])
    assert Compare.embedding("leche", "leche", {"device": "cpu"}) == pytest.approx(1.0, abs=1e-3)


@needs_models
@pytest.mark.models
def test_rerank_real():
    np = pytest.importorskip("numpy")
    pytest.importorskip("sentence_transformers")
    s = Compare.rerank([("leche entera", "whole milk"), ("leche entera", "tornillo")], {"device": "cpu"})
    assert np.asarray(s).shape == (2,)
    assert all(0.0 <= x <= 1.0 for x in s) and s[0] > s[1]


@needs_models
@pytest.mark.models
def test_laya_real():
    pytest.importorskip("laya")
    laya_mod._router.cache_clear()
    p = Compare.laya({"name": "Mercadona"}, {"name": "Mercadona"})
    assert 0.0 <= p <= 1.0
