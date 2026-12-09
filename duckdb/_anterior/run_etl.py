"""ETL nocturno: SQL Server + SharePoint -> DuckDB.  Uso: python duckdb/run_etl.py [--solo sqlserver|sharepoint]"""
import argparse
import logging
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import duckdb
from etl import config as c, sqlserver, sharepoint


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--solo", choices=["sqlserver", "sharepoint"])
    args = ap.parse_args()

    c.LOG_DIR.mkdir(exist_ok=True)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s",
                        handlers=[logging.FileHandler(c.LOG_DIR / f"etl_{datetime.now():%Y%m%d}.log", encoding="utf-8"),
                                  logging.StreamHandler()])
    log = logging.getLogger("etl")
    pasos = {"sqlserver": [sqlserver.cargar_ventas, sqlserver.cargar_usuarios],
             "sharepoint": [sharepoint.cargar_presupuestos]}
    if args.solo:
        pasos = {args.solo: pasos[args.solo]}

    con = duckdb.connect(str(c.RUTA_DUCKDB))
    errores = 0
    try:
        for origen, funcs in pasos.items():
            for f in funcs:  # un origen que falla no detiene a los demás
                try:
                    f(con)
                except Exception:
                    errores += 1
                    log.exception("Falló %s.%s", origen, f.__name__)
        con.execute("CREATE OR REPLACE TABLE etl_control AS SELECT now() AS ultima_ejecucion, ? AS errores", [errores])
    finally:
        con.close()
    log.info("ETL terminado con %s error(es)", errores)
    sys.exit(1 if errores else 0)


if __name__ == "__main__":
    main()
