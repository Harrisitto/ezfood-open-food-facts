# /// script
# requires-python = ">=3.10"
# dependencies = ["duckdb", "pyyaml"]
# ///
"""Propone aliases para markets.yml y brands.yml: pares de entradas que parecen la misma tienda o marca.

NO fusiona nada: escribe `suggested_aliases` (una lista de claves, con su puntuacion en --report) dentro de cada
entrada, y build_clean.py / load.py la ignoran. Para aceptar una sugerencia hay que mover la clave a `aliases` de la
entrada principal y borrar la entrada de la clave fusionada, a mano.

Pasos (solo lee el parquet limpio de build_clean.py y los .yml; no toca la base de datos):
  1. Candidatos: pares con claves parecidas (misma letra inicial y similitud Jaro-Winkler alta, o una clave
     contenida en la otra con >= 5 letras). Nunca todos contra todos.
  2. Senales por par: similitud, paises en comun, y productos compartidos (supermercados: productos que figuran en
     las dos tiendas; marcas: prefijos de barcode, 7 primeros digitos, que usan las dos, porque un fabricante tiene
     el mismo prefijo en todas sus marcas).
  3. Puntuacion 0-1 = 0.5 similitud + 0.3 compartidos + 0.2 paises. Con --laya se anade, solo como columna informativa,
     la probabilidad que da Laya de que sean lo mismo. NO entra en la puntuacion: probado con los datos reales, dice
     que si a casi todo (kmarket/kmart, superu/supervalu, denner/dennree...), asi que no discrimina.

Ejemplo:  uv run suggest_aliases.py --input /tmp/clean.parquet --report /tmp/aliases.txt [--apply] [--laya]
"""
import argparse
import sys
from pathlib import Path

import duckdb
import yaml

HERE = Path(__file__).resolve().parent


def n(v: int) -> str:
    return f"{v:,}".replace(",", ".")


def candidates(con: duckdb.DuckDBPyConnection, kind: str, entries: dict, min_sim: float) -> list[dict]:
    """Pares (principal, sugerido) con sus senales. La principal es la entrada con mas productos."""
    key_col = "market_keys" if kind == "markets" else "brand_key"
    con.execute(
        f"""
        CREATE OR REPLACE TEMP TABLE pk AS
        SELECT barcode, {'unnest(market_keys)' if kind == 'markets' else 'brand_key'} AS key,
               region_tags, left(barcode, 7) AS prefix, name
        FROM clean {'' if kind == 'markets' else 'WHERE brand_key IS NOT NULL'}
        """
    )
    con.execute("CREATE OR REPLACE TEMP TABLE ek(key VARCHAR, products BIGINT)")
    con.executemany("INSERT INTO ek VALUES (?, ?)", [(k, int(v.get("products") or 0)) for k, v in entries.items()])
    con.execute(
        f"""
        CREATE OR REPLACE TEMP TABLE cand AS
        SELECT a.key AS main, b.key AS other, a.products AS n_main, b.products AS n_other,
               jaro_winkler_similarity(a.key, b.key) AS sim,
               (length(b.key) >= 5 AND (a.key LIKE b.key || '%' OR a.key LIKE '%' || b.key)
                 OR length(a.key) >= 5 AND (b.key LIKE a.key || '%' OR b.key LIKE '%' || a.key)) AS contained
        FROM ek a JOIN ek b ON a.key <> b.key AND (a.products > b.products OR (a.products = b.products AND a.key < b.key))
        WHERE left(a.key, 1) = left(b.key, 1)
          AND (jaro_winkler_similarity(a.key, b.key) >= {min_sim}
               OR length(b.key) >= 5 AND (a.key LIKE b.key || '%' OR a.key LIKE '%' || b.key)
               OR length(a.key) >= 5 AND (b.key LIKE a.key || '%' OR b.key LIKE '%' || a.key))
        """
    )
    # Paises por clave
    con.execute(
        "CREATE OR REPLACE TEMP TABLE kc AS SELECT key, list_distinct(flatten(list(region_tags))) AS regions FROM pk GROUP BY key"
    )
    if kind == "markets":
        con.execute(  # productos que figuran en las dos tiendas
            """
            CREATE OR REPLACE TEMP TABLE shared AS
            SELECT x.key AS main, y.key AS other, count(*) AS n
            FROM pk x JOIN pk y ON x.barcode = y.barcode AND x.key < y.key GROUP BY ALL
            """
        )
        shared_sql = "coalesce((SELECT n FROM shared s WHERE (s.main = c.main AND s.other = c.other) OR (s.main = c.other AND s.other = c.main)), 0)"
    else:
        con.execute(  # prefijos de barcode (fabricante) por marca
            "CREATE OR REPLACE TEMP TABLE kp AS SELECT key, list_distinct(list(prefix)) AS prefixes FROM pk GROUP BY key"
        )
        shared_sql = ("len(list_intersect((SELECT prefixes FROM kp WHERE key = c.main), "
                      "(SELECT prefixes FROM kp WHERE key = c.other)))")
    rows = con.execute(
        f"""
        SELECT c.main, c.other, c.n_main, c.n_other, c.sim, c.contained,
               {shared_sql} AS shared,
               {'c.n_other' if kind == 'markets' else '(SELECT len(prefixes) FROM kp WHERE key = c.other)'} AS shared_base,
               coalesce(len(list_intersect(ma.regions, mb.regions)) * 1.0 / nullif(len(list_distinct(list_concat(ma.regions, mb.regions))), 0), 0) AS countries
        FROM cand c LEFT JOIN kc ma ON ma.key = c.main LEFT JOIN kc mb ON mb.key = c.other
        """
    ).fetchall()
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


def examples(con: duckdb.DuckDBPyConnection, key: str, k: int = 3) -> list[str]:
    return [r[0] for r in con.execute("SELECT name FROM pk WHERE key = ? ORDER BY barcode LIMIT ?", [key, k]).fetchall()]


def laya_scores(pairs: list[dict], entries: dict, con: duckdb.DuckDBPyConnection, kind: str) -> None:
    """Anade `laya` (0-1) a cada par, solo informativo. Laya recibe nombre, paises y productos de ejemplo de cada lado."""
    from laya import Router  # pip: laya; descarga el checkpoint de Hugging Face en el primer uso

    router = Router()  # carga perezosa: solo lo que se pide
    what = "supermercado" if kind == "markets" else "marca"
    regions = dict(con.execute("SELECT key, regions FROM kc").fetchall())
    for p in pairs:
        side = lambda key: {
            "nombre": entries[key]["name"], "clave": key,
            "paises": sorted(regions.get(key) or [])[:6], "productos_de_ejemplo": examples(con, key),
        }
        result = router.predict(
            {"a": side(p["main"]), "b": side(p["other"])},
            {"same": {"type": "choice",
                      "instructions": (f"A y B son dos claves de {what} de una base de datos de alimentos. ¿Son exactamente el mismo "
                                       f"{what}, escrito de otra forma o con una errata? Si son empresas o cadenas distintas "
                                       f"aunque el nombre se parezca, o un formato distinto de la misma cadena, responde no."),
                      "criteria": {"yes": f"Mismo {what} con otra grafia o errata",
                                   "no": f"{what.capitalize()} distinto, aunque el nombre se parezca"}}},
        )
        ans = result["answers"]["same"]
        probs = ans.get("probabilities") or ans.get("probs") or {}
        p["laya"] = float(probs.get("yes", 1.0 if ans["choice"] == "yes" else 0.0))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--input", required=True, help="parquet limpio de build_clean.py")
    ap.add_argument("--markets", default=str(HERE / "markets.yml"))
    ap.add_argument("--brands", default=str(HERE / "brands.yml"))
    ap.add_argument("--report", required=True, help="fichero de texto con todos los candidatos y sus senales")
    ap.add_argument("--min-sim", type=float, default=0.9, help="similitud Jaro-Winkler minima de un candidato")
    ap.add_argument("--min-score", type=float, default=0.8, help="puntuacion minima para escribir la sugerencia")
    ap.add_argument("--laya", action="store_true", help="mezclar la opinion de Laya (descarga su modelo la primera vez)")
    ap.add_argument("--max-laya", type=int, default=300, help="maximo de pares que se pasan a Laya, los mejor puntuados")
    ap.add_argument("--apply", action="store_true", help="escribir suggested_aliases en los .yml (sin esto solo informe)")
    args = ap.parse_args()

    con = duckdb.connect()
    con.execute("CREATE VIEW clean AS SELECT * FROM read_parquet('" + args.input.replace("'", "''") + "')")
    lines = ["Aliases sugeridos (no se aplica nada automaticamente)", ""]
    for kind, path in (("markets", Path(args.markets)), ("brands", Path(args.brands))):
        entries = yaml.safe_load(path.read_text(encoding="utf-8"))[kind]
        pairs = candidates(con, kind, entries, args.min_sim)
        pairs.sort(key=lambda p: -p["score"])
        if args.laya:
            laya_scores(pairs[: args.max_laya], entries, con, kind)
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
            header += "# [sa] suggested_aliases: sugerencias de suggest_aliases.py (se ignoran). Para aceptar una, mueve la clave a aliases.\n"
            path.write_text(header + yaml.safe_dump({kind: entries}, allow_unicode=True, sort_keys=False), encoding="utf-8")
    Path(args.report).write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Informe: {args.report}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
