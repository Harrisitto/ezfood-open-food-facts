from collections.abc import Callable

from .jaro_winkler import jaro_winkler
from .normalize import normalize
from .options import resolve

DEFAULTS = {"method": jaro_winkler, "threshold": 0.92, "method_options": None, "normalize": None}


def group(texts: list[str], options: dict | None = None) -> list[list[str]]:
    """Agrupa textos parecidos: dos textos quedan juntos si method(a, b) >= threshold.

    options: method (metodo de comparacion, por defecto jaro_winkler), threshold (0.92), method_options (dict que
    se pasa a method) y normalize (opciones de normalize para la clave de agrupacion).

    La union es transitiva (enlace simple): si A~B y B~C, los tres van al mismo grupo aunque A y C no se parezcan.
    Los textos que solo difieren al normalizar (mayusculas, tildes, signos) se agrupan siempre, y se compara una
    sola vez por texto distinto. Devuelve una lista de listas con todos los textos de entrada (duplicados incluidos);
    los grupos van por orden de primera aparicion y dentro de cada uno los textos iguales al normalizar van juntos.
    Coste O(n^2) sobre los textos distintos: pensado para cientos o pocos miles de textos, no para todo el
    catalogo (para eso, SQL).
    """
    o = resolve(options, DEFAULTS, "group")
    method: Callable = o["method"]
    by_key: dict[str, list[str]] = {}
    for t in texts:
        by_key.setdefault(normalize(t, o["normalize"]), []).append(t)
    keys = list(by_key)
    parent = list(range(len(keys)))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i in range(len(keys)):
        for j in range(i + 1, len(keys)):
            if find(i) != find(j) and method(keys[i], keys[j], o["method_options"]) >= o["threshold"]:
                parent[find(j)] = find(i)

    groups: dict[int, list[str]] = {}
    for i, k in enumerate(keys):
        groups.setdefault(find(i), []).extend(by_key[k])
    return list(groups.values())
