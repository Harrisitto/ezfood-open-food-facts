"""Carga de las reglas de un script: ficheros rules/NN_nombre.py, uno por regla, en orden."""
import importlib.util
from pathlib import Path


def load_rules(rules_dir: Path, prefix: str) -> dict:
    """{nombre: modulo} de rules_dir/NN_nombre.py en orden. Cada regla explica en su docstring que comprueba y puede
    tener funciones que el script que las carga sabe usar (where, columns, normalize...). Se cargan por ruta, no por
    nombre de paquete: los ficheros empiezan por un numero y no se pueden importar con `import`. `prefix` da un nombre
    unico a cada modulo."""
    rules = {}
    for f in sorted(Path(rules_dir).glob("[0-9][0-9]_*.py")):
        spec = importlib.util.spec_from_file_location(f"{prefix}_{f.stem}", f)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        rules[f.stem] = mod
    return rules
