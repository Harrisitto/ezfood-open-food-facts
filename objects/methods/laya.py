"""Laya (Router): pregunta a un modelo si dos descripciones A y B son lo mismo y devuelve la probabilidad del si.

Necesita el paquete `laya` (pip: laya), que descarga su checkpoint de Hugging Face en el primer uso; se importa y se
crea el Router la primera vez que se llama, asi que importar Compare no cuesta nada ni exige la dependencia.

A y B pueden ser cualquier cosa que Laya sepa serializar (normalmente dicts con nombre, pais, ejemplos...): se le pasan
tal cual como {"a": a, "b": b}, junto con una pregunta de tipo "choice" (instrucciones + criterios por respuesta).
Las instrucciones son texto para el modelo: conviene que hablen de "A" y "B".
"""
from functools import lru_cache

from .options import resolve

DEFAULTS = {
    "task": "same",          # nombre de la pregunta en la peticion y en result["answers"]
    "instructions": ("A y B describen dos entidades. ¿Son exactamente la misma, escrita de otra forma o con una "
                     "errata? Si son distintas aunque el nombre se parezca, responde no."),
    "criteria": {"yes": "La misma entidad con otra grafia o errata",
                 "no": "Entidades distintas, aunque el nombre se parezca"},
    "positive": "yes",       # respuesta cuya probabilidad se devuelve
}


@lru_cache(maxsize=None)
def _router():
    """Un solo Router, reutilizado entre llamadas (carga perezosa: solo lo que se pide)."""
    from laya import Router  # import perezoso: dependencia opcional

    return Router()


def laya(a, b, options: dict | None = None) -> float:
    """Probabilidad 0-1 de que Laya responda `positive` a la pregunta sobre (A, B).

    options: las claves de DEFAULTS. Si la respuesta no trae probabilidades ("probabilities" o "probs"), devuelve 1.0
    si la opcion elegida es `positive` y 0.0 si no.
    """
    o = resolve(options, DEFAULTS, "laya")  # antes del import: un typo falla sin cargar laya
    result = _router().predict(
        {"a": a, "b": b},
        {o["task"]: {"type": "choice", "instructions": o["instructions"], "criteria": o["criteria"]}},
    )
    ans = result["answers"][o["task"]]
    probs = ans.get("probabilities") or ans.get("probs") or {}
    return float(probs.get(o["positive"], 1.0 if ans["choice"] == o["positive"] else 0.0))
