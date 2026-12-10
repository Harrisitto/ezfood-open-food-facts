# ezfood-open-food-facts

Scripts para construir una base derivada de [Open Food Facts](https://openfoodfacts.org) (OFF): se queda con los
productos bien formados de ciertos países, los asocia a supermercados y marcas normalizados, y los carga en Postgres.

Datos de OFF bajo ODbL / DbCL; imágenes bajo CC BY-SA 4.0. Ver `DATA_LICENSE.md`.

## Contenido

| Fichero | Para qué |
|---|---|
| `build_clean.py` | Lee el parquet de OFF (carga completa) o los deltas diarios `.json.gz`, aplica el criterio de calidad, mapea países y tiendas y escribe un parquet limpio. No toca la base de datos. |
| `load.py` | Carga ese parquet en Postgres (idempotente). |
| `markets.yml`, `brands.yml`, `regions.yml` | Mapeo de tiendas, marcas y países. Se editan a mano. |
| `suggest_aliases.py` | Sugiere alias de tiendas/marcas repetidas. No fusiona nada. |
| `count_products.py` | Cuenta cuántos productos pasarían el criterio. |
| `match_ingredients.py` | Propone enlaces ingrediente → producto. Necesita tablas propias del proyecto original y modelos de embeddings; es opcional. |
| `.github/workflows/open-food-facts-sync.yml` | Carga diaria (deltas) y mensual (completa) en Postgres. |

## Regenerar la base derivada

Requisitos: [uv](https://docs.astral.sh/uv/) y un Postgres con el esquema que espera `load.py`
(`public_open_food_facts`, `public_recipes`; ver el docstring de `load.py`).

```bash
# 1. Descarga OFF (completo, ~7 GB) en .open_food_facts/food.parquet
#    https://huggingface.co/datasets/openfoodfacts/product-database
# 2. Limpia y mapea
uv run build_clean.py --input .open_food_facts/food.parquet --output /tmp/clean.parquet --report /tmp/report.txt
# 3. Carga (prueba antes con --dry-run)
export SUPABASE_DB_URL="postgresql://USER:PASS@HOST:5432/DB"
uv run load.py --input /tmp/clean.parquet --dry-run
uv run load.py --input /tmp/clean.parquet
```

Los deltas diarios (`https://static.openfoodfacts.org/data/delta/`) se procesan con
`--input-format jsonl-gz --input d1.json.gz ...`. La conexión siempre sale de `SUPABASE_DB_URL` o `--db-url`:
no hay credenciales en el repo.

## Atribución

Contiene información de Open Food Facts (https://openfoodfacts.org), disponible bajo la ODbL.

## Automatización (GitHub Actions)

El workflow `open-food-facts-sync.yml` carga los deltas cada día (08:30 UTC) y la base completa el día 3 de cada mes.
Los lanzamientos manuales son *dry run* salvo que se desmarque la casilla.

Secrets del repo (Settings > Secrets and variables > Actions):

- `SUPABASE_DB_URL`: conexión Postgres. En Actions usa el pooler en modo sesión (IPv4), p. ej.
  `postgresql://postgres.<ref>:<pass>@aws-0-<region>.pooler.supabase.com:5432/postgres`.
- `HF_TOKEN` (opcional): sube el límite de descargas de Hugging Face.

El esquema de las tablas (`public_open_food_facts`) vive en el repo de la base de datos, no aquí.
