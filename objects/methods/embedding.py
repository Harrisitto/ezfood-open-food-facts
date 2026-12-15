"""Similitud semantica con multilingual-e5-small (el mismo modelo que scripts/match_ingredients/index.py).

Necesita `sentence-transformers` (y `numpy`); se importan y se carga el modelo la primera vez que se usan, asi que
importar Compare no cuesta nada ni exige las dependencias.

- embed(textos, options): vectores normalizados de muchos textos a la vez (lotes, GPU, media precision). Es lo que
  hay que usar para comparar en masa: se codifica una vez y se comparan matrices (`a @ b.T`).
- embedding(a, b, options): similitud de un solo par, conveniente pero lenta si se repite en bucle.
"""
from functools import lru_cache

from .options import resolve

DEFAULTS = {
    "kind": "query",         # prefijo de e5: "query" o "passage"
    "model": "intfloat/multilingual-e5-small",
    "max_seq_length": 64,
    "device": None,          # None -> cuda si hay, si no cpu
    "half": None,            # None -> media precision solo en cuda
    "batch_size": 256,
    "show_progress": False,
    "sort_by_length": True,  # textos de longitud parecida juntos: mucho mas rapido
}


@lru_cache(maxsize=None)
def _model(name: str, max_seq_length: int, device: str | None, half: bool | None):
    """Un modelo por configuracion, reutilizado entre llamadas."""
    import torch  # import perezoso: dependencia opcional
    from sentence_transformers import SentenceTransformer

    if device is None:
        device = "cuda" if torch.cuda.is_available() else "cpu"
    model = SentenceTransformer(name, device=device)
    model.max_seq_length = max_seq_length
    if device == "cuda" if half is None else half:
        model.half()
    return model


def embed(texts: list[str], options: dict | None = None):
    """Vectores float32 normalizados (n, dim), en el orden de `texts`.

    options: las claves de DEFAULTS. kind es el prefijo que e5 espera: para comparar textos simetricos usa "query" en
    ambos lados; para buscar en un catalogo, "query" para lo buscado y "passage" para el catalogo.
    """
    o = resolve(options, DEFAULTS, "embed")  # antes de importar nada: un typo da TypeError
    import numpy as np

    model = _model(o["model"], o["max_seq_length"], o["device"], o["half"])
    if not texts:
        return np.zeros((0, model.get_sentence_embedding_dimension()), dtype=np.float32)
    texts = [f"{o['kind']}: {t}" for t in texts]
    order = np.argsort([len(t) for t in texts]) if o["sort_by_length"] else np.arange(len(texts))
    emb = model.encode([texts[i] for i in order], batch_size=o["batch_size"], normalize_embeddings=True,
                       show_progress_bar=o["show_progress"])
    out = np.empty_like(emb)
    out[order] = emb
    return out.astype(np.float32)


def embedding(a: str, b: str, options: dict | None = None) -> float:
    """Similitud coseno entre a y b, recortada a [0, 1]. Funciona entre idiomas. options: las de embed()."""
    va, vb = embed([a, b], options)
    return max(0.0, float(va @ vb))
