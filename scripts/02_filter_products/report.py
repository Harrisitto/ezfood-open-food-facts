"""Informe de filter_products (--report): embudo de productos y paises de los cargados."""
from pathlib import Path

from common import n


def report_lines(input_path: str, in_zone: int, kept: int, region_counts) -> tuple[list[str], list[str]]:
    """(resumen, detalle) del informe; el resumen (titulo, entrada y embudo) tambien sale por consola.
    region_counts: (tag, zona, productos)."""
    summary = [
        "Informe de scripts/02_filter_products/index.py",
        f"Entrada: {input_path}",
        "",
        f"{'Productos no obsoletos, con barcode y de un pais de la zona':<62}{n(in_zone):>12}",
        f"{'... con nombre, macros, marca, foto y tienda (SE CARGAN)':<62}{n(kept):>12}",
        f"{'Descartados por nombre, macros, marca, foto o tienda':<62}{n(in_zone - kept):>12}",
        "",
    ]
    lines = ["Pais de los productos cargados (un producto cuenta en cada pais):"]
    for tag, zone, c in region_counts:
        lines.append(f"  {tag:<28}{zone:<16}{n(c):>10}")
    return summary, lines


def write_report(path, lines: list[str]) -> None:
    """Escribe el informe en `path` (una linea por elemento, con salto final)."""
    Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")
