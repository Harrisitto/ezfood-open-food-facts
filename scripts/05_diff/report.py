"""Informe de 05_diff (--report): cuanto hay que subir."""
from pathlib import Path

from common import n


def report_lines(input_path: str, total: int, new: int, changed: int, full: bool, published: int,
                 retired: int) -> list[str]:
    """Lineas del informe (tambien salen por consola). published y retired solo cuentan con --full."""
    lines = [
        "Informe de scripts/05_diff/index.py",
        f"Entrada: {input_path}",
        "",
        f"{'Productos en el parquet':<62}{n(total):>12}",
        f"{'   nuevos (no estan en la base)':<62}{n(new):>12}",
        f"{'   cambiados':<62}{n(changed):>12}",
        f"{'   sin cambios (no se suben)':<62}{n(total - new - changed):>12}",
    ]
    if full:
        lines += ["", f"{'Publicados de OFF en la base':<62}{n(published):>12}",
                  f"{'   a retirar (ya no estan en el parquet)':<62}{n(retired):>12}"]
    return lines


def write_report(path, lines: list[str]) -> None:
    """Escribe el informe en `path` (una linea por elemento, con salto final)."""
    Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")
