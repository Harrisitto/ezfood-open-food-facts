"""Informe de 03_map_stores (--report): tiendas mas frecuentes."""
from pathlib import Path

from common import n


def report_lines(input_path: str, total: int, with_store: int, with_market: int,
                 stores: list[tuple[str, int, str]]) -> tuple[list[str], list[str]]:
    """(resumen, detalle) del informe; el resumen tambien sale por consola. stores: (clave, productos, ejemplo), de mas
    a menos productos (solo se listan las 500 primeras). Las tiendas son opcionales: no se descarta ningun producto."""
    summary = [
        "Informe de scripts/03_map_stores/index.py",
        f"Entrada: {input_path}",
        "",
        f"{'Productos':<62}{n(total):>12}",
        f"{'   con tienda':<62}{n(with_store):>12}",
        f"{'   sin tienda (market_keys vacio)':<62}{n(total - with_market):>12}",
        "",
    ]
    lines = [f"Tiendas ({len(stores)} claves distintas, de mas a menos productos; las primeras 500):",
             f"  {'clave':<36}{'productos':>10}  ejemplo"]
    for key, products, example in stores[:500]:
        lines.append(f"  {key:<36}{n(products):>10}  {example}")
    return summary, lines


def write_report(path, lines: list[str]) -> None:
    """Escribe el informe en `path` (una linea por elemento, con salto final)."""
    Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")
