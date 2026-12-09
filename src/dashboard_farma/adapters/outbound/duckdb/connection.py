"""Conexión de solo lectura a DuckDB.

El ETL escribe en el mismo archivo; la app solo lee. Cada consulta abre un cursor propio
(los cursores de DuckDB son seguros entre hilos, la conexión compartida no).
"""
from __future__ import annotations

import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

import duckdb


class ConexionDuckDB:
    def __init__(self, ruta: str | Path, *, memoria: str | None = None, hilos: int | None = None) -> None:
        self._ruta = Path(ruta)
        self._memoria = memoria
        self._hilos = hilos
        self._con: duckdb.DuckDBPyConnection | None = None
        self._lock = threading.Lock()

    def _conexion(self) -> duckdb.DuckDBPyConnection:
        with self._lock:
            if self._con is None:
                if not self._ruta.exists():
                    raise FileNotFoundError(f"No existe la base DuckDB: {self._ruta}")
                # La app solo lee core.*: sin acceso a archivos/URLs y configuración bloqueada
                # (protege también las consultas que genera el asistente).
                config: dict[str, Any] = {"enable_external_access": False}
                if self._memoria:
                    config["memory_limit"] = self._memoria
                if self._hilos:
                    config["threads"] = self._hilos
                self._con = duckdb.connect(str(self._ruta), read_only=True, config=config)
                try:
                    self._con.execute("SET lock_configuration = true")
                except duckdb.Error:
                    pass  # DuckDB reutiliza la instancia del archivo en el mismo proceso: ya estaba bloqueada
            return self._con

    @contextmanager
    def cursor(self) -> Iterator[duckdb.DuckDBPyConnection]:
        cur = self._conexion().cursor()
        try:
            yield cur
        finally:
            cur.close()

    def consultar(self, sql: str, parametros: list[Any] | None = None) -> list[tuple]:
        with self.cursor() as cur:
            return cur.execute(sql, parametros or []).fetchall()

    def cerrar(self) -> None:
        """Libera el archivo (p. ej. antes de que corra el ETL en el mismo equipo)."""
        with self._lock:
            if self._con is not None:
                self._con.close()
                self._con = None
