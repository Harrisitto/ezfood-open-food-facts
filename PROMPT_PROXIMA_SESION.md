# Prompt para la próxima sesión

Copia el bloque de abajo como primer mensaje. Fecha de la sesión anterior: 2026-12-14.

---

Retomamos el mapeo ingrediente genérico → productos de Open Food Facts. Los alérgenos quedan para otro día.

## Objetivo
Prototipar en `visualize/` (sin tocar `scripts/match_ingredients` todavía) un algoritmo en dos fases para UN ingrediente
y revisar el resultado a mano antes de generalizar:

1. **Semilla (solo nombre)**: el producto más cercano al ingrediente por nombre (embeddings + reranker, como hace
   `scripts/match_ingredients`). Sin tags ni grupos.
2. **Expansión (con categorías)**: de la semilla se sacan su categoría hoja, su `food_groups_tags` y sus
   `ingredients_tags`. Los candidatos son los productos que comparten la hoja o el grupo con la semilla.
3. **Filtro por la semilla**: un candidato entra solo si su puntuación respecto a la SEMILLA (nombre + macros) supera
   un umbral. Evita la deriva de una cadena de vecinos (harina → pan integral → galletas...).
4. **Parada**: cuando no entra ningún candidato nuevo o se llega a un máximo de saltos. Ahí se «cierra el círculo».

Variante a comparar: cadena pura (cada nuevo producto elige al siguiente), siempre con el filtro del punto 3.

## Datos y hallazgos de la sesión anterior
- `visualize/index.py` abre la UI de DuckDB sobre `.open_food_facts/food.parquet` (vistas `off` y `off_clean`) y
  tiene `--find-ingredient`, `--allergens`, `--brands`. Consultas de ejemplo en `visualize/queries.sql`.
- Cobertura en España (355.669 productos, sin filtro de calidad): `categories_tags` 39,6 %, `food_groups_tags` 34,1 %,
  `ingredients_tags` 13,7 %. Todo producto con grupo tiene también categorías (grupo ⊂ categorías), así que la
  columna base es `categories_tags`. 214.884 productos (60,4 %) no tienen ni categoría ni grupo: solo se pueden
  enlazar por nombre.
- Ojo con `len(NULL)`: da NULL, no 0; usar `coalesce(len(x), 0)`.
- Las categorías van de general a específica, así que `categories_tags[-1]` es la hoja (heurística: comprobarla).
  Las hojas más comunes incluyen ruido que no es ingrediente (`en:groceries`, `en:Groceries`,
  `en:dietary-supplements`, `fr:tissue-paper-and-tissue-products`, `en:appetizers`, `en:beverages`) y hojas
  demasiado específicas (`en:mussels-with-escabeche`, `es:atun-claro-en-aceite-de-oliva`). Hay mezcla de idiomas
  (`en:`, `es:`, `fr:`) y de mayúsculas.
- `scripts/match_ingredients` ya concatena las 3 últimas categorías al nombre del producto antes del embedding, y
  filtra por macros (`--max-macro-dist`).
- `ingredients_tags` es lo que lleva el producto por dentro, no lo que es: sirve poco como clave de mapeo.

## Pendiente de resolver al empezar
- **Lista de `public_recipes.all_ingredients`** (no está en el repo; no hay `SUPABASE_DB_URL` en este entorno).
  Pedirme el resultado de:
  ```sql
  SELECT column_name, data_type FROM information_schema.columns
  WHERE table_schema = 'public_recipes' AND table_name = 'all_ingredients' ORDER BY ordinal_position;
  SELECT id, name->>'es' AS es, name->>'en' AS en FROM public_recipes.all_ingredients ORDER BY id;
  ```
  Lo que se pegó el 2026-12-14 NO era esa tabla: era `all_ingredient_tags` (ids 13-45, etiquetas de dieta y
  alergia). Se queda para la sesión de alérgenos.
- Confirmar que en los pasos de expansión los nodos son **productos de OFF** (supuesto actual) y no otros ingredientes.
- Ver si `all_ingredients` tiene alguna columna de categoría o grupo; si no, plantear una tabla de equivalencias
  hoja de OFF → ingrediente (p. ej. `en:honeys` → Miel) para acotar candidatos.
- Elegir un ingrediente de prueba con buena cobertura (p. ej. harina, miel, arroz, huevos) y medir: productos que añade
  la expansión, y cuántos de una muestra revisada a mano son correctos.

## Reglas del proyecto
Ver `README.md` (convenciones) y `CLAUDE.md`: textos sin tildes en el código, `index.py` solo con argparse y orden de
pasos, dependencias en la cabecera `# /// script`. Antes de buscar en el código, `graphify query` si existe
`graphify-out/graph.json`.

## Fuera de alcance hoy
- Alérgenos (hay lista de los 14 de la UE y notas de normalización en la conversación anterior: tags `de:`/`fr:` y
  duplicados, y `en:lupin` falta en `all_ingredient_tags`).
- Reorganización pausada de `TODO.md` (puntos 2, 3, 4, 5 y 7).
