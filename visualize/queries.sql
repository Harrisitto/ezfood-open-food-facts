-- Consultas de ejemplo para la UI de DuckDB (vistas: off = parquet crudo, off_clean = con nombre extraido).
-- Si importaste el parquet a mano en la UI, crea antes: CREATE VIEW off AS SELECT * FROM "Open food facts";

-- 1. Primera mirada: productos con alergenos y su nombre
SELECT code, name, brands, allergens_tags, traces_tags
FROM off_clean WHERE len(allergens_tags) > 0 LIMIT 100;

-- 2. Idiomas disponibles en product_name
SELECT x.lang, count(*) AS n FROM off, unnest(product_name) AS t(x) GROUP BY 1 ORDER BY n DESC LIMIT 15;

-- 3. Alergenos mas frecuentes en toda la base
SELECT a AS allergen, count(*) AS n FROM off, unnest(allergens_tags) AS t(a) GROUP BY 1 ORDER BY n DESC LIMIT 20;

-- 4. Buscar el tag de un ingrediente (cambia 'flour')
SELECT i, count(*) AS n FROM off, unnest(ingredients_tags) AS t(i)
WHERE i ILIKE '%flour%' GROUP BY i ORDER BY n DESC LIMIT 30;

-- 5. Alergenos de los productos con un ingrediente (% sobre los productos que lo contienen)
WITH p AS (SELECT allergens_tags FROM off WHERE list_contains(ingredients_tags, 'en:wheat-flour')),
     total AS (SELECT count(*) AS n FROM p)
SELECT a AS allergen, count(*) AS n, round(100.0 * count(*) / any_value(total.n), 1) AS pct
FROM p, total, unnest(p.allergens_tags) AS t(a) GROUP BY a ORDER BY n DESC;

-- 6. Marcas de un ingrediente, solo Espana
SELECT trim(split_part(brands, ',', 1)) AS brand, count(*) AS n
FROM off
WHERE list_contains(ingredients_tags, 'en:wheat-flour') AND list_contains(countries_tags, 'en:spain') AND brands IS NOT NULL
GROUP BY 1 ORDER BY n DESC LIMIT 30;

-- 7. Marcas por categoria (cambia el tag de categoria)
SELECT trim(split_part(brands, ',', 1)) AS brand, count(*) AS n
FROM off WHERE list_contains(categories_tags, 'en:wheat-flours') AND brands IS NOT NULL
GROUP BY 1 ORDER BY n DESC LIMIT 30;
