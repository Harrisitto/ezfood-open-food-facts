"""Formato de numeros para los informes."""


def n(value: int) -> str:
    """Entero con punto de miles: 1234567 -> '1.234.567'."""
    return f"{value:,}".replace(",", ".")
