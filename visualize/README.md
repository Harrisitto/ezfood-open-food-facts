# visualize

Explorar `.open_food_facts/food.parquet` (OFF completo, ~4,8 M de productos) sin cargarlo en Postgres. Sirve para ver
qué alérgenos y marcas tienen los productos de un ingrediente.

## Requisitos

[uv](https://docs.astral.sh/uv/) y el parquet descargado (ver el README de la raíz). Todo se lanza desde la raíz del repo.

## 1. Interfaz web (DuckDB UI)

```bash
uv run visualize/index.py
```

Abre `http://localhost:4213` y deja dos vistas listas (no copian datos):

- `off`: el parquet tal cual (100+ columnas).
- `off_clean`: una fila por producto con `name` ya extraído, más marcas, alérgenos, ingredientes, categorías y países.

En la UI pulsa «empty notebook» y pega consultas de `visualize/queries.sql`. `Ctrl+Enter` ejecuta. `Ctrl+C` en la
terminal cierra el servidor.

Si prefieres importar el parquet a mano en la UI, crea antes `CREATE VIEW off AS SELECT * FROM "Open food facts";`.

## 2. Desde la terminal

```bash
uv run visualize/index.py --find-ingredient flour                       # tags de ingredientes que contienen "flour"
uv run visualize/index.py --allergens en:wheat-flour                    # alérgenos y % sobre los productos con ese ingrediente
uv run visualize/index.py --brands en:wheat-flour --country en:spain    # marcas más frecuentes en España
uv run visualize/index.py --allergens en:milk --limit 10
```

Cada consulta tarda ~20 s (lee el parquet entero). `--input` cambia el parquet; `--country` y `--limit` son opcionales.

## Cómo leer los resultados

- Los ingredientes son tags de la taxonomía de OFF (`en:wheat-flour`, `en:olive-oil`). Búscalos con `--find-ingredient`.
- **Alérgenos**: el % es sobre los productos que contienen el ingrediente. Cerca de 100 % significa que el ingrediente
  genérico lo lleva (p. ej. `en:gluten` en la harina de trigo). Un 49 % de `en:milk` no es del ingrediente, sino de los
  otros ingredientes de esos productos (galletas, pan...). Por eso conviene mirar el % y no solo la presencia.
- `allergens_tags` son alérgenos declarados; `traces_tags` son «puede contener» (trazas). No se mezclan.
- **Marcas**: se toma la primera de `brands`. Los nombres vienen sin normalizar (`Dia` / `dia`); la normalización
  está en `mappings/brands.yml` y la aplica `build_clean`, no esta herramienta.
- Los productos sin ingredientes cargados no aparecen en las consultas por ingrediente.

## Columnas útiles de `off`

| Columna | Tipo | Contenido |
|---|---|---|
| `code` | VARCHAR | código de barras |
| `product_name` | STRUCT(lang, text)[] | nombres por idioma (usar `off_clean.name`) |
| `brands`, `brands_tags` | VARCHAR, VARCHAR[] | marca en texto y normalizada por OFF |
| `allergens_tags`, `traces_tags` | VARCHAR[] | `en:milk`, `en:gluten`... |
| `ingredients_tags` | VARCHAR[] | ingredientes de la taxonomía |
| `categories_tags`, `countries_tags` | VARCHAR[] | `en:wheat-flours`, `en:spain` |
