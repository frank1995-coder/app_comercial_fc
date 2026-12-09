"""Escritura en DuckDB: esquema, staging, publicación por partición, refresco de core y estado."""
from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path

import duckdb

from .config import DIR_SQL
from .particiones import COMPLETA, Particion, ResultadoCarga, Tabla

log = logging.getLogger("etl.duckdb")
DIR_ESQUEMA = DIR_SQL / "esquema"
DIR_TRANSFORMACIONES = DIR_SQL / "transformaciones"
STAGING = "_stg_carga"


def abrir_duckdb(ruta: Path, *, solo_lectura: bool = False, memoria: str = "4GB", hilos: int = 4) -> duckdb.DuckDBPyConnection:
    """DuckDB admite un solo proceso escritor: mientras el ETL corre, la app no
    puede abrir la base (ni en solo lectura). Para la app usa solo_lectura=True."""
    ruta.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(ruta), read_only=solo_lectura)
    con.execute(f"SET memory_limit = '{memoria}'")
    con.execute(f"SET threads = {int(hilos)}")
    con.execute("SET preserve_insertion_order = false")   # cargas más rápidas y con menos memoria
    return con


class AlmacenDuckDB:
    def __init__(self, con: duckdb.DuckDBPyConnection) -> None:
        self._con = con

    # ------------------------------------------------------------ esquema
    def inicializar(self, recrear_core: bool = False) -> None:
        """Crea lo que falte. recrear_core=True borra el esquema core (solo datos
        derivados: se reconstruye desde raw/ref con 'refrescar') para aplicar cambios
        de PK/FK, que DuckDB no permite con ALTER TABLE."""
        if recrear_core:
            self._con.execute("DROP SCHEMA IF EXISTS core CASCADE")
        for archivo in sorted(DIR_ESQUEMA.glob("*.sql")):
            self._con.execute(archivo.read_text(encoding="utf-8"))
        log.debug("Esquema verificado (%s)", DIR_ESQUEMA)

    # ------------------------------------------------------------ carga
    def preparar_staging(self, spec: Tabla) -> None:
        self._con.execute(
            f"CREATE OR REPLACE TEMP TABLE {STAGING} AS "
            f"SELECT * EXCLUDE (_cargado_en) FROM {spec.destino} LIMIT 0"
        )

    def cargar_lote(self, spec: Tabla, lote) -> int:
        self._con.register("_lote", lote)
        try:
            # BY NAME: las columnas se emparejan por nombre (no por posición) y se
            # convierten al tipo del destino. Una columna inesperada hace fallar la carga.
            self._con.execute(f"INSERT INTO {STAGING} BY NAME SELECT * FROM _lote")
        finally:
            self._con.unregister("_lote")
        return lote.num_rows

    def publicar(self, spec: Tabla, particion: Particion, marca_agua: int | None, filas: int) -> None:
        borrar, params = self._filtro_particion(spec, particion)
        con = self._con
        con.execute("BEGIN TRANSACTION")
        try:
            con.execute(f"DELETE FROM {spec.destino} {borrar}", params)
            con.execute(f"INSERT INTO {spec.destino} BY NAME SELECT * FROM {STAGING}")
            con.execute(
                "INSERT OR REPLACE INTO etl.control_carga VALUES (?, ?, ?, ?)",
                [spec.nombre, marca_agua, filas, datetime.now()],
            )
            con.execute("COMMIT")
        except Exception:
            con.execute("ROLLBACK")
            raise
        finally:
            con.execute(f"DROP TABLE IF EXISTS {STAGING}")

    @staticmethod
    def _filtro_particion(spec: Tabla, p: Particion) -> tuple[str, list]:
        if p is COMPLETA or not spec.es_incremental:
            return "", []
        col = spec.columna_particion
        if spec.granularidad_columna == "mes":
            return f"WHERE {col} = ?", [p.anio_mes]
        return f"WHERE {col} BETWEEN ? AND ?", [p.periodo_desde, p.periodo_hasta]

    # ------------------------------------------------------------ core
    def refrescar(self, transformacion: str, meses: set[int]) -> None:
        sql = (DIR_TRANSFORMACIONES / f"{transformacion}.sql").read_text(encoding="utf-8")
        con = self._con
        con.execute("BEGIN TRANSACTION")
        try:
            con.execute("CREATE OR REPLACE TEMP TABLE _meses_afectados (anio_mes INTEGER)")
            if meses:
                con.executemany("INSERT INTO _meses_afectados VALUES (?)", [[m] for m in sorted(meses)])
            con.execute(sql)
            con.execute("COMMIT")
        except Exception:
            con.execute("ROLLBACK")
            raise


class EstadoEtlDuckDB:
    def __init__(self, con: duckdb.DuckDBPyConnection) -> None:
        self._con = con

    def marca_agua(self, tabla: str) -> int | None:
        filas = self._con.execute(
            "SELECT ultima_particion FROM etl.control_carga WHERE tabla = ?", [tabla]
        ).fetchall()   # fetchall: DuckDB 2.x exige consumir el resultado antes de otra operación
        return filas[0][0] if filas else None

    def registrar(self, id_corrida: str, r: ResultadoCarga) -> None:
        self._con.execute(
            "INSERT INTO etl.bitacora (id_corrida, tabla, particion, filas, lotes, estado, mensaje, inicio, fin) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [id_corrida, r.tabla, r.particion, r.filas, r.lotes, "OK" if r.ok else "ERROR",
             r.mensaje, r.inicio, r.fin],
        )
