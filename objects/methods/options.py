def resolve(options: dict | None, defaults: dict, method: str) -> dict:
    """Mezcla `options` sobre `defaults`. Una clave desconocida da error: asi un typo no pasa desapercibido."""
    options = options or {}
    unknown = set(options) - set(defaults)
    if unknown:
        raise TypeError(f"{method}: opciones desconocidas {sorted(unknown)}; validas: {sorted(defaults)}")
    return {**defaults, **options}
