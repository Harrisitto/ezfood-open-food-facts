# /// script
# requires-python = ">=3.10"
# dependencies = ["duckdb", "pyyaml"]
# ///
"""Propone aliases para mappings/markets.yml y mappings/brands.yml: pares de entradas que parecen la misma tienda o marca.

NO fusiona nada: escribe `suggested_aliases` (una lista de claves, con su puntuacion en --report) dentro de cada
entrada, y scripts/build_clean/index.py / scripts/load/index.py la ignoran. Para aceptar una sugerencia hay que mover la clave a `aliases` de la
entrada principal y borrar la entrada de la clave fusionada, a mano.

Pasos (solo lee el parquet limpio de scripts/build_clean/index.py y los mappings/*.yml; no toca la base de datos):
  1. Candidatos: pares con claves parecidas (misma letra inicial y similitud Jaro-Winkler alta, o una clave
     contenida en la otra con >= 5 letras). Nunca todos contra todos.
  2. Senales por par: similitud, paises en comun, y productos compartidos (supermercados: productos que figuran en
     las dos tiendas; marcas: prefijos de barcode, 7 primeros digitos, que usan las dos, porque un fabricante tiene
     el mismo prefijo en todas sus marcas).
  3. Puntuacion 0-1 = 0.5 similitud + 0.3 compartidos + 0.2 paises. Con --laya se anade, solo como columna informativa,
     la probabilidad que da Laya de que sean lo mismo. NO entra en la puntuacion: probado con los datos reales, dice
     que si a casi todo (kmarket/kmart, superu/supervalu, denner/dennree...), asi que no discrimina.

Ejemplo:  uv run scripts/suggest_aliases/index.py --input /tmp/clean.parquet --report /tmp/aliases.txt [--apply] [--laya]
"""
import argparse
import sys
from pathlib import Path

import duckdb
import yaml

sys.path.append(str(Path(__file__).resolve().parents[2]))  # raiz del repo: common/, objects/
from common import add_mapping_args, create_clean_view, load_brands, load_markets, n  # noqa: E402
from objects.index import Compare  # noqa: E402
from db import (create_candidates, create_entry_keys, create_key_prefixes, create_key_products,
                create_key_regions, create_shared_products, fetch_candidate_rows, fetch_examples, fetch_key_regions)


def candidates(conn: duckdb.DuckDBPyConnection, kind: str, entries: dict, min_sim: float) -> list[dict]:
    """Pares (principal, sugerido) con sus senales. La principal es la entrada con mas productos."""
    create_key_products(conn, kind)
    create_entry_keys(conn, entries)
    create_candidates(conn, min_sim)
    create_key_regions(conn)
    if kind == "markets":
        create_shared_products(conn)  # productos que figuran en las dos tiendas
    else:
        create_key_prefixes(conn)  # prefijos de barcode (fabricante) por marca
    rows = fetch_candidate_rows(conn, kind)
    out = []
    for main, other, n_main, n_other, sim, contained, shared, base, countries in rows:
        share = min(1.0, (shared or 0) / base) if base else 0.0
        sim_eff = max(sim, 0.95) if contained else sim
        out.append({
            "main": main, "other": other, "n_main": n_main, "n_other": n_other, "sim": sim, "contained": bool(contained),
            "share": share, "countries": countries,
            "score": 0.5 * sim_eff + 0.3 * share + 0.2 * countries,
        })
    return out


def laya_scores(pairs: list[dict], entries: dict, conn: duckdb.DuckDBPyConnection, kind: str) -> None:
    """Anade `laya` (0-1) a cada par, solo informativo. Laya recibe nombre, paises y productos de ejemplo de cada lado.

    Usa Compare.laya: necesita el paquete laya (pip: laya), que descarga su checkpoint de Hugging Face en el primer uso.
    """
    what = "supermercado" if kind == "markets" else "marca"
    options = {
        "instructions": (f"A y B son dos claves de {what} de una base de datos de alimentos. ¿Son exactamente el mismo "
                         f"{what}, escrito de otra forma o con una errata? Si son empresas o cadenas distintas "
                         f"aunque el nombre se parezca, o un formato distinto de la misma cadena, responde no."),
        "criteria": {"yes": f"Mismo {what} con otra grafia o errata",
                     "no": f"{what.capitalize()} distinto, aunque el nombre se parezca"},
    }
    regions = fetch_key_regions(conn)
    for p in pairs:
        side = lambda key: {
            "nombre": entries[key]["name"], "clave": key,
            "paises": sorted(regions.get(key) or [])[:6], "productos_de_ejemplo": fetch_examples(conn, key),
        }
        p["laya"] = Compare.laya(side(p["main"]), side(p["other"]), options)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--input", required=True, help="parquet limpio de scripts/build_clean/index.py")
    add_mapping_args(ap, regions=False)
    ap.add_argument("--report", required=True, help="fichero de texto con todos los candidatos y sus senales")
    ap.add_argument("--min-sim", type=float, default=0.9, help="similitud Jaro-Winkler minima de un candidato")
    ap.add_argument("--min-score", type=float, default=0.8, help="puntuacion minima para escribir la sugerencia")
    ap.add_argument("--laya", action="store_true", help="anadir la opinion de Laya como columna informativa, sin entrar en la puntuacion "
                         "(necesita el paquete laya; descarga su modelo la primera vez)")
    ap.add_argument("--max-laya", type=int, default=300, help="maximo de pares que se pasan a Laya, los mejor puntuados")
    ap.add_argument("--apply", action="store_true", help="escribir suggested_aliases en los .yml (sin esto solo informe)")
    args = ap.parse_args()

    conn = duckdb.connect()
    create_clean_view(conn, args.input)
    lines = ["Aliases sugeridos (no se aplica nada automaticamente)", ""]
    for kind, path in (("markets", Path(args.markets)), ("brands", Path(args.brands))):
        entries = (load_markets if kind == "markets" else load_brands)(path)
        pairs = candidates(conn, kind, entries, args.min_sim)
        pairs.sort(key=lambda p: -p["score"])
        if args.laya:
            laya_scores(pairs[: args.max_laya], entries, conn, kind)
            pairs.sort(key=lambda p: -p["score"])
        good = [p for p in pairs if p["score"] >= args.min_score]
        lines += [f"== {kind}: {len(pairs)} candidatos, {len(good)} con puntuacion >= {args.min_score}",
                  f"  {'principal':<24}{'sugerido':<24}{'prod.':>14}{'sim':>6}{'comp.':>7}{'pais':>6}{'laya':>6}{'total':>7}"]
        for p in pairs:
            laya = f"{p['laya']:.2f}" if "laya" in p else "-"
            lines.append(f"  {p['main']:<24}{p['other']:<24}{n(p['n_main']) + '/' + n(p['n_other']):>14}"
                         f"{p['sim']:>6.2f}{p['share']:>7.2f}{p['countries']:>6.2f}{laya:>6}{p['score']:>7.2f}")
        lines.append("")
        print(f"{kind}: {len(pairs)} candidatos, {len(good)} sugeridos (>= {args.min_score})")
        if args.apply:
            for e in entries.values():
                e.pop("suggested_aliases", None)
            for p in good:
                entries[p["main"]].setdefault("suggested_aliases", []).append(p["other"])
            header = "".join(line + "\n" for line in path.read_text(encoding="utf-8").splitlines()
                             if line.startswith("#") and "[sa]" not in line)
            header += "# [sa] suggested_aliases: sugerencias de scripts/suggest_aliases/index.py (se ignoran). Para aceptar una, mueve la clave a aliases.\n"
            path.write_text(header + yaml.safe_dump({kind: entries}, allow_unicode=True, sort_keys=False), encoding="utf-8")
    Path(args.report).write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Informe: {args.report}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
