# TODO

## Pendiente

- [ ] **Retomar la reorganizacion (puntos 2, 3, 4, 5 y 7), pausada el 2026-12-10 a mitad de la Fase B/C.**
  - Hecho y verificado: punto 1 (`common/`), punto 6 (workflow, validado con actionlint).
  - Empezado, SIN verificar (los agentes se pararon a medias; revisar antes de seguir): `scripts/*/pg/`,
    `build_clean/{report,catalog}.py`, `match_ingredients/{data,score,output}.py`,
    `objects/methods/{rerank,laya}.py`, `tests/`, `pyproject.toml`, y los cambios de README y `DATA_LICENSE.md`.
  - Falta: comprobar que los `index.py` de `load` y `match_ingredients` usan de verdad `pg/` y `Compare.rerank`;
    `suggest_aliases` con `Compare.laya`; ejecutar los tests; terminar el README; verificacion final
    (parquet identico a la linea base, `py_compile`, `git status`, `git diff --stat mappings/` vacio).
  - Linea base de comparacion: `/tmp/offbase.GHd4` (datos sinteticos y salidas del codigo anterior; es temporal,
    si ya no existe hay que regenerarla con `git show HEAD:<script>`). Al comparar, ordenar los yml y el informe
    de `count_products` porque los empates en `ORDER BY ... DESC` no tienen desempate.

- [ ] **Agrupar productos por macros y nombre antes de compararlos con los ingredientes de nuestra base de datos**
  (anotado el 2026-12-10, para hacer el 2026-12-11).
  - Idea: formar grupos de productos de OFF que sean "lo mismo" (nombre parecido y macros cercanos) y comparar con los
    ingredientes solo un representante por grupo, en vez de todos los productos. Los enlaces resultantes se
    expanden luego a todos los barcodes del grupo.
  - Por que: menos comparaciones en `scripts/match_ingredients` (embeddings + reranker), y menos duplicados de la
    misma cosa con distinta marca.
  - Cuidado:
    - `Compare.group` compara todos los pares (O(n²)): solo vale para pocos miles de textos. Hay que dividir antes
      en bloques (p. ej. por macros redondeados o por la primera palabra del nombre) y agrupar dentro de cada bloque.
    - La union es transitiva (enlace simple): con umbrales bajos encadena grupos distintos.
    - Si el representante del grupo es malo, se pierde el producto bueno: elegir el más frecuente o el más
      cercano al centro de los macros.
  - Como comprobar que mejora: con los ~150 ingredientes, comparar enlaces encontrados, tiempo y revisiones manuales
    contra el flujo actual (`--max-per-name`, filtro de macros).
