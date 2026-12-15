# ezfood-open-food-facts

Scripts para construir una base derivada de [Open Food Facts](https://openfoodfacts.org) (OFF): se queda con los
productos bien formados de ciertos países, los asocia a supermercados y marcas normalizados, y los carga en Postgres
(Supabase).

Código bajo MIT (`LICENSE`). Datos de OFF bajo ODbL / DbCL; imágenes bajo CC BY-SA 4.0. Ver `DATA_LICENSE.md`.

## Estructura

```
scripts/
  build_clean/        parquet de OFF o deltas .json.gz -> parquet limpio (no toca la base de datos)
    index.py          argparse y orden de los pasos
    db/               llamadas a DuckDB (create, fetch, count, export)
    catalog.py        sync_catalog: lee mappings/markets.yml y mappings/brands.yml; con --propose, añade claves nuevas
    report.py         informe --report (embudo, países, tiendas sin mapear)
  load/               parquet limpio -> Postgres (idempotente)
    index.py
    db/               DuckDB: lectura del parquet (create, fetch)
    pg/               Postgres: staging, upsert, inserciones y borrados (copy, count, create, delete, fetch, insert, upsert)
  suggest_aliases/    sugiere alias de tiendas/marcas repetidas en mappings/*.yml (no fusiona nada)
    index.py
    db/
  count_products/     cuenta cuántos productos de food.parquet pasan el criterio de calidad
    index.py
    db/
  match_ingredients/  propone enlaces ingrediente -> producto (opcional; embeddings + reranker)
    index.py
    db/  pg/          DuckDB (config, create, fetch) y Postgres (fetch, insert)
    data.py           pasos 1-2: carga, selección de ingredientes y embeddings de productos (con caché)
    score.py          pasos 2-5: similitud, filtro de macros, reranker y clasificación
    output.py         links.csv, review.csv, summary.txt y escritura con --write
objects/
  index.py            clase Compare (métodos para comparar textos y macros)
  methods/            un método por fichero: normalize, exact, ratio, contains, token_set, jaro_winkler,
                      macros (macro_dist, macros), group, embedding (embed, embedding), rerank, laya; options.py
common/
  paths.py            ROOT, MAPPINGS y rutas por defecto de los yml
  mappings.py         load_yaml, load_regions, load_markets, load_brands
  args.py             add_mapping_args: --markets, --brands, --regions con la ruta de mappings/ por defecto
  quality.py          criterio de calidad único (barcode, nombre, macros) compartido por build_clean y count_products
  format.py           n(): enteros con punto de miles
mappings/
  regions.yml         países de la zona -> all_regions
  markets.yml         supermercados: clave normalizada -> nombre y aliases -> all_markets
  brands.yml          marcas: clave normalizada -> nombre y aliases -> all_brands
tests/                pytest
.github/workflows/open-food-facts-sync.yml   sincronización diaria y mensual (jobs plan y sync)
```

Los `mappings/*.yml` se revisan y editan a mano; `build_clean --propose` añade claves nuevas y
`suggest_aliases --apply` escribe sugerencias (`suggested_aliases`, que los demás scripts ignoran).

## Convenciones

- **Una función por llamada a la base de datos.** Las de DuckDB reciben `conn` como primer argumento y viven en
  `scripts/<x>/db/`; las de Postgres reciben `cur` (cursor de psycopg) y viven en `scripts/<x>/pg/`. Se agrupan por
  verbo en ficheros con ese nombre (`create.py`, `fetch.py`, `count.py`, `insert.py`...) y se reexportan en el
  `__init__.py` del paquete.
- **`index.py` solo tiene argparse y el orden de los pasos.** La lógica de cada paso va en `db/`, `pg/` o en módulos
  propios del script (`catalog.py`, `report.py`, `data.py`, `score.py`, `output.py`). Lo compartido entre scripts va
  en `common/`.
- **Dependencias en la cabecera `# /// script` de cada `index.py`** (PEP 723); no hay `uv.lock`. Cada `index.py`
  añade la raíz del repo a `sys.path` para importar `common/` y `objects/`.
- **`Compare`** (`objects/index.py`): cada método recibe al final un dict opcional `options` con las claves de su
  `DEFAULTS`; una clave desconocida da `TypeError`. Los métodos con modelos (`embed`/`embedding`, `rerank`, `laya`)
  importan sus librerías y cargan el modelo la primera vez que se llaman (y lo cachean), así que importar `Compare`
  no exige torch, sentence-transformers ni laya.
- **Textos en español sin tildes en el código** (comentarios, docstrings, ayudas y mensajes). Las instrucciones que se
  pasan a modelos (p. ej. a Laya) se escriben con normalidad.

## Uso

Requisitos: [uv](https://docs.astral.sh/uv/) y, para cargar, un Postgres con el esquema que espera
`scripts/load/index.py` (`public_open_food_facts`, `public_recipes`; ver su docstring). Todos los comandos se lanzan
desde la raíz del repo; `--help` muestra la documentación completa de cada script.

### Regenerar la base derivada

```bash
# 1. Descarga OFF (completo, ~7 GB) en .open_food_facts/food.parquet
#    https://huggingface.co/datasets/openfoodfacts/product-database
uvx --from huggingface_hub hf download openfoodfacts/product-database food.parquet \
  --repo-type dataset --local-dir .open_food_facts
# 2. Limpia y mapea
uv run scripts/build_clean/index.py --input .open_food_facts/food.parquet --output /tmp/clean.parquet --report /tmp/report.txt
# 3. Carga (prueba antes con --dry-run)
export SUPABASE_DB_URL="postgresql://USER:PASS@HOST:5432/DB"
uv run scripts/load/index.py --input /tmp/clean.parquet --dry-run
uv run scripts/load/index.py --input /tmp/clean.parquet
```

Los deltas diarios (`https://static.openfoodfacts.org/data/delta/`) se procesan con
`--input-format jsonl-gz --input d1.json.gz --input d2.json.gz ...`. La conexión siempre sale de `SUPABASE_DB_URL`
o `--db-url`: no hay credenciales en el repo.

### `scripts/build_clean/index.py`

Aplica el criterio de calidad de `common/quality.py`, mapea países (`mappings/regions.yml`), tiendas
(`mappings/markets.yml`) y marcas (`mappings/brands.yml`) y escribe el parquet limpio (`--output`) y un informe de
tiendas sin mapear (`--report`). Solo lee ficheros.

```bash
uv run scripts/build_clean/index.py --input .open_food_facts/food.parquet --output /tmp/clean.parquet --report /tmp/report.txt
uv run scripts/build_clean/index.py --input-format jsonl-gz --input d1.json.gz --input d2.json.gz --output /tmp/clean.parquet --report /tmp/report.txt
# Añadir a mappings/markets.yml y mappings/brands.yml las claves nuevas: supermercados con >= 20 productos y todas las marcas (las existentes no se tocan)
uv run scripts/build_clean/index.py --input .open_food_facts/food.parquet --output /tmp/clean.parquet --report /tmp/report.txt --propose --min-products 20 --min-brand-products 1
```

`--markets`, `--brands` y `--regions` cambian las rutas de los yml (por defecto, los de `mappings/`).

### `scripts/load/index.py`

Carga el parquet limpio en Postgres: crea las regiones, supermercados y marcas que falten, las relaciones
supermercado-región y hace upsert de los productos y sus relaciones. Idempotente.

```bash
uv run scripts/load/index.py --input /tmp/clean.parquet --dry-run   # hace todo y deshace la transacción
uv run scripts/load/index.py --input /tmp/clean.parquet
uv run scripts/load/index.py --input /tmp/clean.parquet --prune     # borra lo que no esté: solo con cargas completas
```

### `scripts/suggest_aliases/index.py`

Busca pares de entradas de `mappings/markets.yml` y `mappings/brands.yml` que parecen la misma tienda o marca y los
puntúa. Sin `--apply` solo escribe el informe; con `--apply` añade `suggested_aliases` a los yml. Aceptar una
sugerencia (mover la clave a `aliases`) se hace a mano. No toca la base de datos.

```bash
uv run scripts/suggest_aliases/index.py --input /tmp/clean.parquet --report /tmp/aliases.txt
uv run scripts/suggest_aliases/index.py --input /tmp/clean.parquet --report /tmp/aliases.txt --apply
# Con la opinión de Laya como columna informativa (no entra en la puntuación)
uv run --with laya scripts/suggest_aliases/index.py --input /tmp/clean.parquet --report /tmp/aliases.txt --laya
```

### `scripts/count_products/index.py`

Cuenta cuántos productos de `.open_food_facts/food.parquet` pasan el criterio, por zona, país y tienda (España). No
tiene opciones ni escribe nada.

```bash
uv run scripts/count_products/index.py
```

Usa el mismo criterio de calidad que `build_clean` (`common/quality.py`), que además exige que proteínas, hidratos y
grasa estén cada uno entre 0 y 100 g. Por eso sus cifras bajan un poco respecto a versiones anteriores del script.

### `scripts/match_ingredients/index.py`

Propone enlaces ingrediente → producto para `public_open_food_facts.ingredient_options`. Es opcional: necesita las
tablas propias del proyecto original (`public_recipes.all_ingredients`) y modelos de embeddings y reranking
(multilingual-e5-small y bge-reranker-v2-m3, ~2,7 GB la primera vez; torch se instala desde el índice CUDA 12.6).
Por defecto solo deja `links.csv`, `review.csv` y `summary.txt` en `--out` (`match_out/`); `--write` inserta los
enlaces.

```bash
uv run scripts/match_ingredients/index.py --ingredient 1 --ingredient 2 --ingredient 60   # prueba con 3 ingredientes
uv run scripts/match_ingredients/index.py --ingredient "Quinoa" --k 200 --no-gpu           # por nombre, solo CPU
uv run scripts/match_ingredients/index.py                                                  # todos los ingredientes
uv run scripts/match_ingredients/index.py --write                                          # además inserta los enlaces
```

## Tests

```bash
uv run --with pytest --with duckdb --with pyyaml pytest
```

La configuración de pytest está en `pyproject.toml`. Los tests que cargan modelos (embedding, rerank, laya) se saltan
salvo que `OFF_TEST_MODELS=1` y las librerías estén instaladas, p. ej.:

```bash
OFF_TEST_MODELS=1 uv run --with pytest --with duckdb --with pyyaml --with sentence-transformers --with laya pytest
```

## Automatización (GitHub Actions)

El workflow `.github/workflows/open-food-facts-sync.yml` carga los deltas cada día (08:30 UTC) y la base completa el
día 3 de cada mes (03:15 UTC). Tiene dos jobs:

- **`plan`**: decide el modo una sola vez. En los lanzamientos programados lo deduce del cron (día del mes fijo =
  `monthly`, `*` = `daily`); en los manuales, del input `mode`.
- **`sync`**: según el modo, descarga `food.parquet` de Hugging Face (`monthly`, liberando antes disco) o los deltas
  de los últimos `delta_days` días (`daily`, 2 por defecto); ejecuta `scripts/build_clean/index.py`, sube el informe
  como artefacto (30 días el mensual, 14 el diario) y carga con `scripts/load/index.py` (sin `--prune`).

Mensual y diario nunca corren a la vez (el segundo espera). Los lanzamientos manuales son *dry run* (construyen y
suben el informe, sin escribir en Supabase) salvo que se desmarque la casilla.

Secrets del repo (Settings > Secrets and variables > Actions):

- `SUPABASE_DB_URL`: conexión Postgres. En Actions usa el pooler en modo sesión (IPv4), p. ej.
  `postgresql://postgres.<ref>:<pass>@aws-0-<region>.pooler.supabase.com:5432/postgres`.
- `HF_TOKEN` (opcional): sube el límite de descargas de Hugging Face.

El esquema de las tablas (`public_open_food_facts`) vive en el repo de la base de datos, no aquí.

## Atribución

Contiene información de Open Food Facts (https://openfoodfacts.org), disponible bajo la ODbL.
