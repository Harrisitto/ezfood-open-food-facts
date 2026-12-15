"""Tablas y vistas temporales de DuckDB."""


def create_key_products(conn, kind: str) -> None:
    """Tabla temporal pk: una fila por (producto, clave) con paises, prefijo de barcode y nombre."""
    conn.execute(
        f"""
        CREATE OR REPLACE TEMP TABLE pk AS
        SELECT barcode, {'unnest(market_keys)' if kind == 'markets' else 'brand_key'} AS key,
               region_tags, left(barcode, 7) AS prefix, name
        FROM clean {'' if kind == 'markets' else 'WHERE brand_key IS NOT NULL'}
        """
    )


def create_entry_keys(conn, entries: dict) -> None:
    """Tabla temporal ek(key, products) con las entradas del yml."""
    conn.execute("CREATE OR REPLACE TEMP TABLE ek(key VARCHAR, products BIGINT)")
    conn.executemany("INSERT INTO ek VALUES (?, ?)", [(k, int(v.get("products") or 0)) for k, v in entries.items()])


def create_candidates(conn, min_sim: float) -> None:
    """Tabla temporal cand: pares de claves parecidas (misma letra inicial y Jaro-Winkler alto, o una contenida en
    la otra con >= 5 letras). La principal es la entrada con mas productos. Nunca todos contra todos."""
    conn.execute(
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


def create_key_regions(conn) -> None:
    """Tabla temporal kc(key, regions): paises por clave."""
    conn.execute(
        "CREATE OR REPLACE TEMP TABLE kc AS SELECT key, list_distinct(flatten(list(region_tags))) AS regions FROM pk GROUP BY key"
    )


def create_shared_products(conn) -> None:
    """Tabla temporal shared(main, other, n): productos que figuran en las dos tiendas (solo supermercados)."""
    conn.execute(
        """
        CREATE OR REPLACE TEMP TABLE shared AS
        SELECT x.key AS main, y.key AS other, count(*) AS n
        FROM pk x JOIN pk y ON x.barcode = y.barcode AND x.key < y.key GROUP BY ALL
        """
    )


def create_key_prefixes(conn) -> None:
    """Tabla temporal kp(key, prefixes): prefijos de barcode (fabricante) por marca."""
    conn.execute("CREATE OR REPLACE TEMP TABLE kp AS SELECT key, list_distinct(list(prefix)) AS prefixes FROM pk GROUP BY key")
