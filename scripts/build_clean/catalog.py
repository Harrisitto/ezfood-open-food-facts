"""Catalogo de supermercados y marcas de build_clean: lee mappings/markets.yml / mappings/brands.yml y, con propose,
anade las claves nuevas y reescribe el fichero."""
from pathlib import Path

import yaml

from common import load_yaml
from db import fetch_catalog_candidates


def sync_catalog(conn, table: str, path: Path, yaml_key: str, title: str, db_table: str, propose: bool,
                 min_products: int) -> dict:
    """Devuelve las entradas de mappings/markets.yml / mappings/brands.yml; con propose, anade las claves nuevas
    con >= min_products productos (name = el texto original mas frecuente) y reescribe el fichero ordenado por
    productos."""
    existing = load_yaml(path).get(yaml_key, {}) if path.exists() else {}
    if not propose:
        return existing
    newly = fetch_catalog_candidates(conn, table, min_products)
    known = set(existing) | {a for m in existing.values() for a in (m.get("aliases") or [])}
    added = 0
    for key, raw, products in newly:
        if key in known:
            continue
        name = raw if raw != raw.lower() else raw.replace("-", " ").replace("_", " ").title()
        existing[key] = {"name": name, "aliases": [], "products": products}
        added += 1
    header = (
        f"# {title}: clave normalizada -> nombre que se guarda en {db_table}.\n"
        "# Propuesta generada por scripts/build_clean/index.py: REVISAR. name = nombre visible; aliases = otras claves normalizadas\n"
        "# (minusculas, sin tildes, sin .com/.fr, sin espacios ni signos) que son lo mismo;\n"
        "# products = numero de productos al generarla (informativo, no se lee).\n"
        "# Para fusionar dos entradas, mueve la clave de una a aliases de la otra y borra su entrada.\n"
    )
    ordered = dict(sorted(existing.items(), key=lambda kv: -(kv[1].get("products") or 0)))
    path.write_text(header + yaml.safe_dump({yaml_key: ordered}, allow_unicode=True, sort_keys=False), encoding="utf-8")
    print(f"{path.name}: {len(ordered)} entradas ({added} nuevas) -> {path}")
    return ordered
