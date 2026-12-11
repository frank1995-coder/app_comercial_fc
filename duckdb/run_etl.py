"""ETL SQL Server -> DuckDB (GESTION PRESUPUESTO).

Uso, desde la raíz del proyecto con el .venv:
    .venv\\Scripts\\python duckdb\\run_etl.py init        crea la base y todas las tablas
    .venv\\Scripts\\python duckdb\\run_etl.py validar     compila cada consulta en SQL Server (sin traer datos)
    .venv\\Scripts\\python duckdb\\run_etl.py cargar      corrida incremental + refresco de core
    .venv\\Scripts\\python duckdb\\run_etl.py cargar --tablas dim_bodega fact_venta_cabecera
    .venv\\Scripts\\python duckdb\\run_etl.py cargar --tablas fact_venta_detalle --desde 20251101
    .venv\\Scripts\\python duckdb\\run_etl.py sharepoint  carga los Excel de data/sharepoint (--forzar recarga aunque no cambiaron)
    .venv\\Scripts\\python duckdb\\run_etl.py coordenadas carga data/coordenadas_bodega.txt en dim_bodega (--archivo otro)
    .venv\\Scripts\\python duckdb\\run_etl.py refrescar   recalcula core sin extraer
    .venv\\Scripts\\python duckdb\\run_etl.py estado      filas por tabla, marcas de agua y última corrida
    .venv\\Scripts\\python duckdb\\run_etl.py relaciones  PK/FK del modelo core
"""
from __future__ import annotations

import argparse
import logging
import sys
from datetime import date, datetime

from etl.almacen import AlmacenDuckDB, EstadoEtlDuckDB, abrir_duckdb
from etl.catalogo import (ORDEN_TRANSFORMACIONES, TRANSFORMACIONES_COMPLETAS, TRANSFORMACIONES_SIEMPRE,
                          construir_catalogo)
from etl.config import Config
from etl.pipeline import EjecutarEtl, Regulador, SincronizarTabla, _meses_entre

log = logging.getLogger("etl")


def _logs(cfg: Config, detalle: bool) -> None:
    cfg.dir_logs.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.DEBUG if detalle else logging.INFO,
        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
        handlers=[logging.FileHandler(cfg.dir_logs / f"etl_{datetime.now():%Y%m%d}.log", encoding="utf-8"),
                  logging.StreamHandler(sys.stdout)],
    )
    logging.getLogger("pytds").setLevel(logging.WARNING)   # pytds registra cada paquete en INFO


def _fecha(txt: str) -> date:
    return datetime.strptime(txt, "%Y%m%d").date()


def _argumentos(argv):
    ap = argparse.ArgumentParser(prog="run_etl", description=__doc__.splitlines()[0])
    ap.add_argument("-v", "--detalle", action="store_true", help="log DEBUG (cada lote)")
    sub = ap.add_subparsers(dest="comando", required=True)
    sub.add_parser("init").add_argument("--recrear-core", action="store_true",
                                        help="borra y recrea core (para cambios de PK/FK); luego ejecutar refrescar")
    sub.add_parser("validar").add_argument("--tablas", nargs="+")
    p = sub.add_parser("cargar")
    p.add_argument("--tablas", nargs="+", help="solo estas tablas del catálogo")
    p.add_argument("--desde", type=_fecha, help="recargar desde YYYYMMDD (ignora la marca de agua)")
    p.add_argument("--refrescar-todo", action="store_true", help="recalcular core completo al final")
    sub.add_parser("refrescar").add_argument("--desde", type=_fecha)
    sub.add_parser("sharepoint", help="carga los Excel de data/sharepoint a ref y refresca core").add_argument(
        "--forzar", action="store_true", help="descargar aunque el archivo no haya cambiado")
    sub.add_parser("coordenadas", help="carga latitud/longitud de las bodegas en core.dim_bodega").add_argument(
        "--archivo", default=None, help="por defecto data/coordenadas_bodega.txt")
    sub.add_parser("estado")
    sub.add_parser("relaciones")
    return ap.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _argumentos(argv)
    cfg = Config.desde_entorno()
    _logs(cfg, args.detalle)
    con = abrir_duckdb(cfg.ruta_duckdb, memoria=cfg.memoria_duckdb, hilos=cfg.hilos_duckdb)
    almacen, estado = AlmacenDuckDB(con), EstadoEtlDuckDB(con)
    catalogo = construir_catalogo(cfg)
    extractor = None
    try:
        if args.comando == "init":
            almacen.inicializar(recrear_core=args.recrear_core)
            log.info("Base lista: %s", cfg.ruta_duckdb)
            return 0

        if args.comando in ("validar", "cargar"):
            #se importa esta libreria para no depender del driver de sqlserver
            from etl.sqlserver import ExtractorSqlServer  
            extractor = ExtractorSqlServer(cfg)

        if args.comando == "validar":
            errores = 0
            for t in catalogo:
                if args.tablas and t.nombre not in args.tablas:
                    continue
                try:
                    log.info("OK    %-24s %s", t.nombre, ", ".join(extractor.validar(t)))
                except Exception as exc:  # noqa: BLE001
                    errores += 1
                    log.error("ERROR %-24s %s", t.nombre, exc)
            return 1 if errores else 0

        if args.comando == "cargar":
            sincronizar = SincronizarTabla(
                extractor, almacen, estado, Regulador(cfg.pausa_segundos),
                tamano_lote=cfg.tamano_lote, inicio=cfg.inicio,
                reintentos=cfg.reintentos, espera_reintento=cfg.espera_reintento,
            )
            corrida = EjecutarEtl(sincronizar, almacen, catalogo, ORDEN_TRANSFORMACIONES,
                                  TRANSFORMACIONES_COMPLETAS, cfg.inicio, TRANSFORMACIONES_SIEMPRE)
            r = corrida.ejecutar(tablas=args.tablas, desde=args.desde, refrescar_todo=args.refrescar_todo)
            log.info("Corrida %s: %s filas, %d error(es), meses %s, core: %s", r.id_corrida, f"{r.filas:,}",
                     len(r.errores), sorted(r.meses_afectados), ", ".join(r.transformaciones) or "-")
            for e in r.errores:
                log.error("  %s %s: %s", e.tabla, e.particion, e.mensaje)
            return 1 if r.errores else 0

        if args.comando == "sharepoint":
            return _cargar_sharepoint(cfg, con, almacen, estado, forzar=args.forzar)

        if args.comando == "coordenadas":
            from pathlib import Path
            from etl.coordenadas import cargar
            almacen.inicializar()
            archivo = Path(args.archivo) if args.archivo else cfg.ruta_duckdb.parent.parent / "data" / "coordenadas_bodega.txt"
            r = cargar(con, archivo)
            log.info("Coordenadas desde %s: %s", archivo, r)
            return 0

        if args.comando == "refrescar":
            almacen.inicializar()
            meses = _meses_entre(args.desde or cfg.inicio, date.today())
            for nombre in ORDEN_TRANSFORMACIONES:
                almacen.refrescar(nombre, set() if nombre in TRANSFORMACIONES_COMPLETAS else meses)
                log.info("core.%s refrescada", nombre)
            return 0

        if args.comando == "relaciones":
            almacen.inicializar()
            print(con.sql("SELECT * FROM etl.relaciones"))
            return 0

        if args.comando == "estado":
            tablas = con.execute(
                "SELECT schema_name, table_name FROM duckdb_tables() "
                "WHERE schema_name IN ('raw', 'ref', 'core', 'etl') ORDER BY 1, 2"
            ).fetchall()
            conteo = " UNION ALL ".join(
                f"SELECT '{s}' AS esquema, '{t}' AS tabla, count(*) AS filas FROM {s}.{t}" for s, t in tablas
            )
            print(con.sql(f"SELECT * FROM ({conteo}) ORDER BY esquema, tabla").show(max_rows=200) or "")
            print(con.sql("SELECT * FROM etl.control_carga ORDER BY tabla"))
            print(con.sql("""
                SELECT tabla, count(*) AS particiones, sum(filas) AS filas,
                       count(*) FILTER (estado = 'ERROR') AS errores, min(inicio) AS inicio, max(fin) AS fin
                FROM etl.bitacora
                WHERE id_corrida = (SELECT max(id_corrida) FROM etl.bitacora)
                GROUP BY ALL ORDER BY inicio"""))
            return 0
        return 2
    finally:
        if extractor is not None:
            extractor.cerrar()
        con.close()


def _cargar_sharepoint(cfg, con, almacen, estado, *, forzar: bool) -> int:
    from etl.catalogo import DIMENSIONES
    from etl.sharepoint import ARCHIVOS, FuenteLocal, cargar_archivo

    almacen.inicializar()
    cliente = FuenteLocal(cfg.sharepoint_dir)
    log.info("Excel de SharePoint desde: %s", cfg.sharepoint_dir)
    id_corrida = datetime.now().strftime("%Y%m%d_%H%M%S_sp")
    errores, refrescar = 0, set()
    for a in ARCHIVOS:
        try:
            res, cambio = cargar_archivo(cliente, con, a, forzar=forzar)
            if cambio:
                refrescar.update(a.refresca)
        except Exception as exc:  # noqa: BLE001 - un archivo que falla no detiene a los demás
            errores += 1
            log.exception("Falló %s", a.nombre)
            from etl.particiones import ResultadoCarga
            res = ResultadoCarga(a.destino, "COMPLETA", ok=False, mensaje=f"{type(exc).__name__}: {exc}"[:2000],
                                 fin=datetime.now())
        estado.registrar(id_corrida, res)

    if refrescar:
        meses = _meses_entre(cfg.inicio, date.today())
        for nombre in [*DIMENSIONES, *[t for t in ORDEN_TRANSFORMACIONES if t in refrescar]]:
            almacen.refrescar(nombre, set() if nombre in TRANSFORMACIONES_COMPLETAS else meses)
            log.info("core.%s refrescada", nombre)
    else:
        log.info("Ningún archivo cambió: core no se recalcula")
    log.info("SharePoint terminado con %d error(es)", errores)
    return 1 if errores else 0


if __name__ == "__main__":
    sys.exit(main())
