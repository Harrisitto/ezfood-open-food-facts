# ezfood-open-food-facts

Scripts para construir una base derivada de [Open Food Facts](https://openfoodfacts.org) (OFF): se queda con los
productos bien formados de ciertos países, los asocia a supermercados y marcas normalizados, y los carga en Postgres
(Supabase).

Código bajo MIT (`LICENSE`). Datos de OFF bajo ODbL / DbCL; imágenes bajo CC BY-SA 4.0. Ver `DATA_LICENSE.md`.

## Estructura

```
scripts/
  01_parquet_to_duckdb/  food.parquet de OFF -> base de DuckDB con la tabla src (columnas comunes)
    index.py          argparse y orden de los pasos
    db/               llamadas a DuckDB (create, count)
  01_jsongz_to_duckdb/   deltas diarios .json.gz de OFF -> base de DuckDB con la misma tabla src
    index.py
    db/
  02_filter_products/  base de DuckDB (tabla src) -> parquet limpio: calidad y limpieza de campos (no toca la base de datos)
    index.py          argparse y orden de los pasos
    db/               llamadas a DuckDB (create, fetch, count, export)
    report.py         informe --report (embudo y países)
    rules/            una regla por fichero (01_name, 02_macros, ... 11_regions): qué comprueba, con su SQL; db/create.py las junta en una sola consulta
  03_map_stores/      parquet limpio -> parquet con market_keys (tiendas)
    index.py
    db/               llamadas a DuckDB (create, fetch, count, export)
    report.py         informe --report (tiendas sin mapear)
    rules/            01_stores: normalizar y mapear
  04_map_brands/      parquet con tiendas -> parquet con brand_key (marcas)
    index.py
    db/               llamadas a DuckDB (create, fetch, count, export)
    report.py         informe --report (marcas sin mapear)
    rules/            01_brands: normalizar y mapear
  05_diff/            parquet mapeado + Postgres (solo lectura) -> parquet con lo nuevo o cambiado (y lo que retirar)
    index.py
    db/               llamadas a DuckDB (create, count, export)
    pg/               Postgres de solo lectura: COPY de las tablas a CSV (export)
    report.py         informe --report (nuevos, cambiados, a retirar)
  06_load/            parquet de 05_diff -> Postgres (idempotente)
    index.py
    db/               DuckDB: lectura del parquet (create, fetch)
    pg/               Postgres: staging, upsert, inserciones, borrados y retiradas (copy, create, delete, fetch, insert, update, upsert)
contracts/
  src.json            contrato de la base de DuckDB entre los conversores y filter_products
common/
  paths.py            ROOT, MAPPINGS y rutas por defecto de los yml
  mappings.py         load_yaml, load_regions
  args.py             add_mapping_args: --regions con la ruta de mappings/regions.yml por defecto
  quality.py          criterio de calidad único (barcode, nombre, macros) compartido por los conversores y filter_products
  format.py           n(): enteros con punto de miles
mappings/
  regions.yml         países de la zona -> all_regions
tests/                pytest
.github/workflows/open-food-facts-sync.yml   sincronización diaria y mensual (jobs plan y sync)
```

`mappings/regions.yml` se revisa y edita a mano. Tiendas y marcas no tienen mapping: cada una distinta es su propia clave normalizada y no se agrupan las parecidas.

## Convenciones

- **Una función por llamada a la base de datos.** Las de DuckDB reciben `conn` como primer argumento y viven en
  `scripts/<x>/db/`; las de Postgres reciben `cur` (cursor de psycopg) y viven en `scripts/<x>/pg/`. Se agrupan por
  verbo en ficheros con ese nombre (`create.py`, `fetch.py`, `count.py`, `insert.py`...) y se reexportan en el
  `__init__.py` del paquete.
- **`index.py` solo tiene argparse y el orden de los pasos.** La lógica de cada paso va en `db/`, `pg/` o en módulos
  propios del script (`report.py`, `rules/`). Lo compartido entre scripts va
  en `common/`.
- **Dependencias en la cabecera `# /// script` de cada `index.py`** (PEP 723); no hay `uv.lock`. Cada `index.py`
  añade la raíz del repo a `sys.path` para importar `common/`.
- **Textos en español sin tildes en el código** (comentarios, docstrings, ayudas y mensajes). 

## Uso

Requisitos: [uv](https://docs.astral.sh/uv/) y, para cargar, un Postgres con el esquema que espera
`scripts/06_load/index.py` (`public_open_food_facts`, `public_recipes`; ver su docstring). Todos los comandos se lanzan
desde la raíz del repo; `--help` muestra la documentación completa de cada script.

### Regenerar la base derivada

```bash
# 1. Descarga OFF (completo, ~7 GB) en .open_food_facts/food.parquet
#    https://huggingface.co/datasets/openfoodfacts/product-database
uvx --from huggingface_hub hf download openfoodfacts/product-database food.parquet \
  --repo-type dataset --local-dir .open_food_facts
# 2. Convierte a DuckDB y luego limpia y mapea
uv run scripts/01_parquet_to_duckdb/index.py --input .open_food_facts/food.parquet --output /tmp/src.duckdb
uv run scripts/02_filter_products/index.py --input /tmp/src.duckdb --output /tmp/clean.parquet --report /tmp/report.txt
uv run scripts/03_map_stores/index.py --input /tmp/clean.parquet --output /tmp/stores.parquet --report /tmp/stores.txt
uv run scripts/04_map_brands/index.py --input /tmp/stores.parquet --output /tmp/mapped.parquet --report /tmp/brands.txt
# 3. Compara con la base y carga solo lo que cambia (prueba antes con --dry-run)
export SUPABASE_DB_URL="postgresql://USER:PASS@HOST:5432/DB"
uv run scripts/05_diff/index.py --input /tmp/mapped.parquet --output /tmp/changes.parquet --report /tmp/diff.txt
uv run scripts/06_load/index.py --input /tmp/changes.parquet --dry-run
uv run scripts/06_load/index.py --input /tmp/changes.parquet
```

Los deltas diarios (`https://static.openfoodfacts.org/data/delta/`) se convierten con
`uv run scripts/01_jsongz_to_duckdb/index.py --input d1.json.gz --input d2.json.gz --output /tmp/src.duckdb` y siguen el
mismo camino (`02_filter_products`, `03_map_stores`, `04_map_brands`, `05_diff`, luego `06_load`). La conexión siempre sale de `SUPABASE_DB_URL`
o `--db-url`: no hay credenciales en el repo.

### `scripts/01_parquet_to_duckdb/index.py` y `scripts/01_jsongz_to_duckdb/index.py`

Un conversor por formato de entrada: `parquet_to_duckdb` lee el volcado completo de OFF (`food.parquet`, ~7 GB, la
carga mensual) y `jsongz_to_duckdb` los deltas diarios (`.json.gz`, JSON Lines con gzip). Los dos escriben una base
de DuckDB (`--output`) con la misma tabla `src`: un producto por barcode (el último modificado), sin obsoletos, con
barcode válido y de un país de `mappings/regions.yml`. En los deltas, los macros se leen de `nutrition` (el formato
nuevo de OFF) y, si faltan, de `nutriments`. No aplican el criterio de calidad. La forma exacta de la base (columnas,
tipos, orden y qué no puede ser NULL) está en el contrato `contracts/src.json`, y los tests comprueban que los dos
conversores lo cumplen.

```bash
uv run scripts/01_parquet_to_duckdb/index.py --input .open_food_facts/food.parquet --output /tmp/src.duckdb
uv run scripts/01_jsongz_to_duckdb/index.py --input d1.json.gz --input d2.json.gz --output /tmp/src.duckdb
```

### `scripts/02_filter_products/index.py`

Aplica el criterio de calidad de `common/quality.py` y limpia los campos (reglas numeradas en
`scripts/02_filter_products/rules/`) y escribe el parquet limpio (`--output`) y un informe del embudo y los países
(`--report`). Su entrada (`--input`) es la base de DuckDB de uno de los dos conversores. Solo lee ficheros. Un producto
solo se descarta por nombre, macros, marca, foto frontal o tienda (al menos una de cada); `brand` y `stores_tags` salen en crudo.

```bash
uv run scripts/02_filter_products/index.py --input /tmp/src.duckdb --output /tmp/clean.parquet --report /tmp/report.txt
```

`--regions` cambia la ruta de `mappings/regions.yml`.

### `scripts/03_map_stores/index.py`

Convierte las tiendas del parquet limpio en claves normalizadas y escribe otro parquet (`--output`) con `market_keys` en
lugar de `stores_tags`, y un informe con las tiendas más frecuentes (`--report`). Nunca descarta un producto (la tienda la exige `02_filter_products`). No hay mapping ni se agrupan tiendas parecidas.

```bash
uv run scripts/03_map_stores/index.py --input /tmp/clean.parquet --output /tmp/stores.parquet --report /tmp/stores.txt
```

### `scripts/04_map_brands/index.py`

Convierte la marca en una clave normalizada y escribe otro parquet (`--output`) con `brand_key` justo después de `brand`, y
un informe con las marcas más frecuentes (`--report`). Nunca descarta un producto (la marca la exige `02_filter_products`). No hay mapping ni se agrupan marcas parecidas. Su salida es la que lee `05_diff`.

```bash
uv run scripts/04_map_brands/index.py --input /tmp/stores.parquet --output /tmp/mapped.parquet --report /tmp/brands.txt
```

### `scripts/05_diff/index.py`

Compara el parquet mapeado con lo que ya hay en Postgres y escribe (`--output`) solo los productos **nuevos o cambiados**
(las mismas 21 columnas). Solo lee de la base: nunca escribe. Cambia un producto si no está, si difiere cualquier columna
que escribe la carga, si sus regiones o tiendas son otras, o si está retirado o no es de OFF. Se compara por exceso: ante
la duda, "cambiado" (cuesta filas de más, nunca se pierde un cambio).

```bash
uv run scripts/05_diff/index.py --input /tmp/mapped.parquet --output /tmp/changes.parquet --report /tmp/diff.txt
uv run scripts/05_diff/index.py --input /tmp/mapped.parquet --output /tmp/changes.parquet --report /tmp/diff.txt \
    --full --retire-output /tmp/retired.parquet     # el parquet es el catálogo completo
```

Sin `--full` (deltas) solo lee de la base los productos del parquet. Con `--full` baja las tablas enteras y escribe
en `--retire-output` los barcode de OFF publicados que el parquet ya no trae (menos los de la app y los tocados hace menos
de `--grace-days`, 7). Si serían más del `--max-retired-pct` (10 %) de los publicados, falla sin escribir nada.

### `scripts/06_load/index.py`

Carga el parquet de `05_diff` en Postgres: crea las regiones, supermercados y marcas que falten, las relaciones
supermercado-región y hace upsert de los productos y sus relaciones **por tandas** (`--batch-size`, 20.000 por defecto), cada una
con su transacción y su commit y con el avance en el log (`tanda 3/17: ...`). Idempotente: si una tanda falla, lo subido se
queda y la siguiente carga sigue donde lo dejó. Un parquet vacío es válido.

```bash
uv run scripts/06_load/index.py --input /tmp/changes.parquet --dry-run   # catálogo + primera tanda, y lo deshace
uv run scripts/06_load/index.py --input /tmp/changes.parquet
uv run scripts/06_load/index.py --input /tmp/changes.parquet --retire /tmp/retired.parquet   # tras 05_diff --full
```

Con `--retire` los productos de la lista pasan a `status = 'retired'` (no se borran). Si vuelven a salir en cualquier carga,
se publican de nuevo.

## Tests

```bash
uv run --with pytest --with duckdb --with pyyaml pytest
```

La configuración de pytest está en `pyproject.toml`.

## Automatización (GitHub Actions)

Tres workflows en `.github/workflows/`, con los mismos pasos (conversor, `02_filter_products`, `03_map_stores`,
`04_map_brands`, `05_diff`, `06_load`; tras cada paso se muestra su informe) y el mismo grupo de concurrencia: nunca corren a la vez.

- **`daily-delta.yml`** (08:30 UTC): el último delta diario de OFF.
- **`weekly-delta.yml`** (domingo 10:30 UTC): repaso de los deltas de los últimos `days` días (8 por defecto).
- **`monthly-backup.yml`** (día 3, 03:15 UTC): `food.parquet` completo de Hugging Face (libera disco antes y borra el
  parquet en cuanto está convertido). `05_diff --full` calcula lo que hay que retirar (`max_retired_pct`).

Los lanzamientos manuales son *dry run* (todo, y la carga se deshace) salvo que se desmarque la casilla.

Secrets del repo (Settings > Secrets and variables > Actions):

- `SUPABASE_DB_URL`: conexión Postgres. En Actions usa el pooler en modo sesión (IPv4), p. ej.
  `postgresql://postgres.<ref>:<pass>@aws-0-<region>.pooler.supabase.com:5432/postgres`.
- `HF_TOKEN` (opcional): sube el límite de descargas de Hugging Face.

El esquema de las tablas (`public_open_food_facts`) vive en el repo de la base de datos, no aquí.

## Atribución

Contiene información de Open Food Facts (https://openfoodfacts.org), disponible bajo la ODbL.
