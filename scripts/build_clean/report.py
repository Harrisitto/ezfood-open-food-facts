"""Informe de build_clean (--report): embudo de productos, paises de los cargados y tiendas sin mapear."""
from pathlib import Path

from common import n


def report_lines(input_format: str, inputs: int, in_zone: int, good: int, with_store: int, kept: int,
                 total_unmapped: int, region_counts, unmapped: list[tuple[str, int, str]]) -> tuple[list[str], list[str]]:
    """(resumen, detalle) del informe; el resumen (titulo, entrada y embudo) tambien sale por consola.
    region_counts: (tag, zona, productos); unmapped: (clave, productos, ejemplo), de mas a menos productos (solo se
    listan las 500 primeras)."""
    summary = [
        "Informe de scripts/build_clean/index.py",
        f"Entrada: {input_format}, {inputs} fichero(s)",
        "",
        f"{'Productos no obsoletos, con barcode y de un pais de la zona':<62}{n(in_zone):>12}",
        f"{'... con nombre y macros completos y plausibles':<62}{n(good):>12}",
        f"{'... y con tienda':<62}{n(with_store):>12}",
        f"{'... y con tienda que mapea (SE CARGAN)':<62}{n(kept):>12}",
        f"{'Descartados porque ninguna de sus tiendas mapea':<62}{n(total_unmapped):>12}",
        "",
    ]
    lines = ["Pais de los productos cargados (un producto cuenta en cada pais):"]
    for tag, zone, c in region_counts:
        lines.append(f"  {tag:<28}{zone:<16}{n(c):>10}")
    lines += ["", f"Tiendas sin mapear ({len(unmapped)} claves, de mas a menos productos; "
              "las primeras 500). Para mapear una: anadela a mappings/markets.yml o a los aliases de otra:",
              f"  {'clave':<36}{'productos':>10}  ejemplo"]
    for key, products, example in unmapped[:500]:
        lines.append(f"  {key:<36}{n(products):>10}  {example}")
    return summary, lines


def write_report(path, lines: list[str]) -> None:
    """Escribe el informe en `path` (una linea por elemento, con salto final)."""
    Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")
