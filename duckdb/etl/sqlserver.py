"""Extracción desde SQL Server por lotes, con python-tds (pytds).

pytds implementa el protocolo TDS en Python puro: no necesita driver ODBC instalado.
"""
from __future__ import annotations

import logging
import re
from collections.abc import Iterator
from functools import lru_cache

import pyarrow as pa
import pytds

from .config import DIR_SQL, Config
from .particiones import Origen, Particion, Tabla

log = logging.getLogger("etl.sqlserver")
DIR_CONSULTAS = DIR_SQL / "consultas"


@lru_cache
def _consulta(nombre: str) -> str:
    """Lee sql/consultas/<nombre>.sql y adapta los parámetros al estilo de pytds.

    Los .sql usan '?' (estilo estándar, se pueden probar tal cual en SSMS/DBeaver);
    pytds usa '%s'. Se quitan los comentarios '--' (un '?' ahí no es un parámetro),
    se escapan los '%' literales y se cambia '?' por '%s'.
    """
    sql = (DIR_CONSULTAS / f"{nombre}.sql").read_text(encoding="utf-8")
    sql = re.sub(r"--[^\n]*", "", sql).strip().rstrip(";")
    return sql.replace("%", "%%").replace("?", "%s")


class ExtractorSqlServer:

    def __init__(self, cfg: Config) -> None:
        self._cfg = cfg
        self._conexiones: dict[Origen, pytds.Connection] = {}

    def _conexion(self, origen: Origen) -> pytds.Connection:
        if origen not in self._conexiones:
            self._conexiones[origen] = self._abrir(origen)
        return self._conexiones[origen]

    def _abrir(self, origen: Origen) -> pytds.Connection:
        c = self._cfg
        if origen is Origen.RRHH:
            base, usuario, clave = c.db_base_rrhh, c.db_usuario_rrhh or c.db_usuario, c.db_clave_rrhh or c.db_clave
        else:
            base, usuario, clave = c.db_base, c.db_usuario, c.db_clave
        return pytds.connect(
            server=c.db_servidor,
            database=base,
            user=usuario,
            password=clave,
            port=c.db_puerto,
            login_timeout=30,
            timeout=c.db_timeout, 
            autocommit=True,
            appname="appComercial-ETL",
        )

    def _descartar(self, origen: Origen) -> None:
        con = self._conexiones.pop(origen, None)
        if con is not None:
            try:
                con.close()
            except Exception:  
                pass

    def extraer(self, spec: Tabla, particion: Particion, tamano_lote: int) -> Iterator[pa.Table]:
        sql = _consulta(spec.nombre)
        params = (particion.periodo_desde, particion.periodo_hasta) if spec.es_incremental else None
        try:
            cur = self._conexion(spec.origen).cursor()
            cur.execute(sql, params)
            columnas = [d[0] for d in cur.description]
            while True:
                filas = cur.fetchmany(tamano_lote)
                if not filas:
                    break
                yield pa.table({c: [f[i] for f in filas] for i, c in enumerate(columnas)})
            cur.close()
        except pytds.Error:
            self._descartar(spec.origen)
            raise

    def validar(self, spec: Tabla) -> list[str]:
        sql = f"SELECT TOP 0 * FROM (\n{_consulta(spec.nombre)}\n) AS q"
        params = (0, 0) if spec.es_incremental else None
        try:
            cur = self._conexion(spec.origen).cursor()
            cur.execute(sql, params)
            columnas = [d[0] for d in cur.description]
            cur.close()
            return columnas
        except pytds.Error:
            self._descartar(spec.origen)
            raise

    def cerrar(self) -> None:
        for origen in list(self._conexiones):
            self._descartar(origen)
