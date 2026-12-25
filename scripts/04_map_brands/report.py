"""Informe de 04_map_brands (--report): marcas mas frecuentes."""
from pathlib import Path

from common import n


def report_lines(input_path: str, total: int, with_brand: int, with_brand_key: int,
                 brands: list[tuple[str, int, str]]) -> tuple[list[str], list[str]]:
    """(resumen, detalle) del informe; el resumen tambien sale por consola. brands: (clave, productos, ejemplo), de mas
    a menos productos (solo se listan las 500 primeras). La marca es opcional: no se descarta ningun producto."""
    summary = [
        "Informe de scripts/04_map_brands/index.py",
        f"Entrada: {input_path}",
        "",
        f"{'Productos':<62}{n(total):>12}",
        f"{'   con marca':<62}{n(with_brand):>12}",
        f"{'   sin marca (brand_key nulo)':<62}{n(total - with_brand_key):>12}",
        "",
    ]
    lines = [f"Marcas ({len(brands)} claves distintas, de mas a menos productos; las primeras 500):",
             f"  {'clave':<36}{'productos':>10}  ejemplo"]
    for key, products, example in brands[:500]:
        lines.append(f"  {key:<36}{n(products):>10}  {example}")
    return summary, lines


def write_report(path, lines: list[str]) -> None:
    """Escribe el informe en `path` (una linea por elemento, con salto final)."""
    Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")
