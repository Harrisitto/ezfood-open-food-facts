"""Reranker bge-reranker-v2-m3 (CrossEncoder): puntua pares (consulta, texto) de 0 a 1 (sigmoide).

Necesita `sentence-transformers` (y `torch`); se importan y se carga el modelo la primera vez que se usan, asi que
importar Compare no cuesta nada ni exige las dependencias.
"""
from functools import lru_cache

from .options import resolve

DEFAULTS = {
    "model": "BAAI/bge-reranker-v2-m3",
    "max_length": 128,
    "device": None,          # None -> cuda si hay, si no cpu
    "half": None,            # None -> media precision (float16) solo en cuda
    "batch_size": 32,
    "show_progress": False,
}


@lru_cache(maxsize=None)
def _model(name: str, max_length: int, device: str | None, half: bool | None):
    """Un modelo por configuracion, reutilizado entre llamadas."""
    import torch  # import perezoso: dependencia opcional
    from sentence_transformers import CrossEncoder

    if device is None:
        device = "cuda" if torch.cuda.is_available() else "cpu"
    if half is None:
        half = device == "cuda"
    return CrossEncoder(name, device=device, max_length=max_length,
                        model_kwargs={"torch_dtype": torch.float16} if half else {})


def rerank(pairs: list[tuple[str, str]], options: dict | None = None):
    """Puntuacion 0-1 de cada par (consulta, texto), en el orden de `pairs` (array de numpy).

    options: las claves de DEFAULTS.
    """
    o = resolve(options, DEFAULTS, "rerank")  # antes de importar nada: un typo da TypeError
    import numpy as np

    if not pairs:
        return np.zeros((0,), dtype=np.float32)
    import torch  # import perezoso: dependencia opcional

    model = _model(o["model"], o["max_length"], o["device"], o["half"])
    return model.predict(pairs, batch_size=o["batch_size"], activation_fn=torch.nn.Sigmoid(),
                         show_progress_bar=o["show_progress"])
