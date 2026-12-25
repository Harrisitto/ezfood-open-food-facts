"""Regla 11 - paises (regiones): solo los de mappings/regions.yml.

region_tags son los countries_tags del producto que estan en esa lista (p. ej. en:spain). Como la tabla src ya trae solo
productos con algun pais de la lista, siempre queda al menos uno. Al cargar, cada pais es una fila de all_regions.
"""


def columns(zone_tags: list[str]) -> list[str]:
    zones = "[" + ", ".join("'" + t + "'" for t in zone_tags) + "]"
    return [f"list_filter(countries_tags, lambda x: list_contains({zones}, x)) AS region_tags"]
