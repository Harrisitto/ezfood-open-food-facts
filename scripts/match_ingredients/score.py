"""Pasos 2-5: por ingrediente, similitud con los productos, filtro de macros, reranker, puntuacion y clasificacion."""
import re
import sys

import numpy as np

from objects.index import Compare


def strip_parens(s: str) -> str:
    """Quita lo que va entre parentesis."""
    return re.sub(r"\(.*?\)", "", s or "").strip()


def score_ingredients(ingredients, products, pemb, args, device: str):
    """(links, review, summary): filas de links.csv y review.csv y lineas de summary.txt.

    args: las opciones de la linea de ordenes (k, max_macro_dist, macro_weight, umbrales, max_per_name, max_links,
    keep_internal_barcodes, no_rerank). Con --no-rerank no se carga el reranker y se puntua con la similitud.
    """
    internal = np.array([p["barcode"].startswith("2") for p in products])

    links, review, summary = [], [], []
    for n_ing, ing in enumerate(ingredients, 1):
        names = [strip_parens(n) for n in ing["names"].values()]
        q = Compare.embed(names, {"kind": "query", "device": device})
        sims = (pemb @ q.T).max(axis=1)
        if not args.keep_internal_barcodes:
            sims = np.where(internal, -1.0, sims)
        top = np.argsort(-sims)[: args.k]
        top = [i for i in top if sims[i] > 0]
        cands = []
        for i in top:
            d = Compare.macro_dist(ing["macros"], products[i]["macros"])
            if d <= args.max_macro_dist:
                cands.append((i, d))
        if not args.no_rerank and cands:
            query = " / ".join(dict.fromkeys(strip_parens(ing["names"].get(l, "")) for l in ("en", "es") if ing["names"].get(l)))
            pairs = [(query, products[i]["name"] + (f" ({products[i]['cats']})" if products[i]["cats"] else "")) for i, _ in cands]
            rr = Compare.rerank(pairs, {"device": device})
        else:
            rr = [float(sims[i]) for i, _ in cands]
        scored = sorted(((float(r) - args.macro_weight * d, float(r), d, i) for r, (i, d) in zip(rr, cands)), reverse=True)
        n_link = n_rev = 0
        seen: dict[str, int] = {}
        for score, r, d, i in scored:
            p = products[i]
            key = Compare.normalize(p["name"]) + "|" + Compare.normalize(p["brand"])
            seen[key] = seen.get(key, 0) + 1
            if seen[key] > args.max_per_name:
                continue
            row = [ing["id"], ing["names"].get("es") or ing["names"].get("en"), p["barcode"], p["name"], p["brand"] or "",
                   p["cats"], f"{score:.3f}", f"{r:.3f}", f"{d:.3f}"]
            if score >= args.link_threshold and n_link < args.max_links:
                links.append(row)
                n_link += 1
            elif score >= args.review_threshold:
                review.append(row)
                n_rev += 1
        best = "; ".join(f"{products[i]['name'][:40]} ({s:.2f})" for s, _, _, i in scored[:5])
        summary.append(f"{ing['id']:>4} {ing['names'].get('es') or ing['names'].get('en')}: {n_link} enlaces, {n_rev} a revisar, "
                       f"{len(cands)}/{args.k} tras macros | {best}")
        print(summary[-1], flush=True)
        print(f"  [{n_ing}/{len(ingredients)}]", file=sys.stderr)
    return links, review, summary
