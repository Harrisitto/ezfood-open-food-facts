"""Compare: metodos para comparar strings. Cada metodo vive en methods/ y devuelve una similitud en [0, 1]."""
from .methods.contains import contains
from .methods.embedding import embed, embedding
from .methods.exact import exact
from .methods.group import group
from .methods.jaro_winkler import jaro_winkler
from .methods.laya import laya
from .methods.macros import macro_dist, macros
from .methods.normalize import normalize
from .methods.ratio import ratio
from .methods.rerank import rerank
from .methods.token_set import token_set


class Compare:
    normalize = staticmethod(normalize)
    exact = staticmethod(exact)
    ratio = staticmethod(ratio)
    contains = staticmethod(contains)
    token_set = staticmethod(token_set)
    jaro_winkler = staticmethod(jaro_winkler)
    embedding = staticmethod(embedding)  # un par; carga el modelo e5 en la primera llamada
    embed = staticmethod(embed)  # muchos textos a la vez (lotes, GPU): vectores para comparar con `a @ b.T`
    macro_dist = staticmethod(macro_dist)  # distancia sobre (kcal, proteina, hidratos, grasa); 0 = iguales
    macros = staticmethod(macros)  # la misma comparacion como similitud en [0, 1]
    group = staticmethod(group)  # lista de textos -> lista de listas de textos parecidos
    rerank = staticmethod(rerank)  # pares (consulta, texto) -> puntuacion 0-1; carga bge-reranker-v2-m3 en la primera llamada
    laya = staticmethod(laya)  # (a, b) -> probabilidad 0-1 de que Laya diga que son lo mismo; carga laya en la primera llamada
