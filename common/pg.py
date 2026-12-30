"""Ayudas para los scripts que hablan con Postgres (05_diff, 06_load). No importa psycopg: recibe el cursor."""
import os


def name_session(cur) -> None:
    """Pone application_name = ezfood-off-<GITHUB_RUN_ID> a la sesion (solo en GitHub Actions). Cancelar un run no
    cancela lo que ya ejecuta Postgres: la sesion sigue y bloquea la siguiente carga. El paso `if: cancelled()` de los
    workflows la termina por este nombre. Hay que confirmar la transaccion despues: un rollback deshace el SET."""
    run_id = os.environ.get("GITHUB_RUN_ID")
    if run_id:
        cur.execute("SELECT set_config('application_name', %s, false)", (f"ezfood-off-{run_id}",))
