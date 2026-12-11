"""Adaptador de salida: ejecuta en DuckDB el SQL que propone el asistente.

Capas de seguridad:
1. validador_sql (dominio): solo SELECT/WITH, una sentencia, sin funciones de archivos.
2. duckdb.extract_statements: el parser de DuckDB confirma que es un SELECT.
3. Conexión read_only + enable_external_access=false + lock_configuration (ConexionDuckDB).
4. Límite de filas y tiempo máximo (se interrumpe la consulta).
"""
from __future__ import annotations

import datetime as dt
import decimal
import threading
import time
from typing import Any

import duckdb

from ....domain.entities.chat import ResultadoConsulta
from ....domain.services.validador_sql import SqlNoPermitido, validar
from .connection import ConexionDuckDB

TABLAS_HECHOS = {
    "fact_pdv_mes": "max(fecha)",
    "fact_producto": "max(anio_mes)",
    "fact_venta_detalle": "max(fecha)",
    "fact_ticket": "max(anio_mes)",
    "fact_ticket_le": "max(anio_mes)",
    "fact_ticket_lm": "max(anio_mes)",
    "fact_ticket_desct": "max(fecha)",
    "psto": "max(fecha_mes)",
    "psto_vendedor": "max(fecha_mes)",
}


def _valor(v: Any) -> Any:
    if isinstance(v, decimal.Decimal):
        return float(v)
    if isinstance(v, (dt.date, dt.datetime)):
        return v.isoformat()
    return v


class ConsultorSqlDuckDB:
    def __init__(self, conexion: ConexionDuckDB, *, timeout_segundos: float = 30.0) -> None:
        self._cx = conexion
        self._timeout = timeout_segundos

    def ejecutar(self, sql: str, limite_filas: int = 500) -> ResultadoConsulta:
        inicio = time.perf_counter()
        try:
            sql = validar(sql)
            sentencias = duckdb.extract_statements(sql)
            if len(sentencias) != 1 or sentencias[0].type != duckdb.StatementType.SELECT:
                raise SqlNoPermitido("Solo se permiten consultas SELECT.")
        except SqlNoPermitido as e:
            return ResultadoConsulta(sql=sql, error=str(e))
        except duckdb.Error as e:
            return ResultadoConsulta(sql=sql, error=f"SQL inválido: {e}")

        with self._cx.cursor() as cur:
            reloj = threading.Timer(self._timeout, cur.interrupt)
            reloj.start()
            try:
                rel = cur.execute(sql)
                columnas = [d[0] for d in rel.description or []]
                filas = rel.fetchmany(limite_filas + 1)
            except duckdb.InterruptException:
                return ResultadoConsulta(sql=sql, error=f"La consulta superó {self._timeout:.0f} s. Filtra por fecha o mes.",
                                         segundos=time.perf_counter() - inicio)
            except duckdb.Error as e:
                return ResultadoConsulta(sql=sql, error=str(e).split("\n")[0][:500],
                                         segundos=time.perf_counter() - inicio)
            finally:
                reloj.cancel()
        truncado = len(filas) > limite_filas
        return ResultadoConsulta(
            sql=sql, columnas=columnas, filas=[tuple(_valor(v) for v in f) for f in filas[:limite_filas]],
            truncado=truncado, segundos=time.perf_counter() - inicio,
        )

    def describir_tabla(self, tabla: str) -> str:
        tabla = tabla.strip().lower().removeprefix("core.")
        if not tabla.replace("_", "").isalnum():
            return "Nombre de tabla inválido."
        cols = self._cx.consultar(
            "SELECT column_name, data_type FROM information_schema.columns "
            "WHERE table_schema = 'core' AND table_name = ? ORDER BY ordinal_position", [tabla])
        if not cols:
            return f"No existe core.{tabla}."
        muestra = self.ejecutar(f"SELECT * FROM core.{tabla} LIMIT 3", 3)
        texto = f"core.{tabla}: " + ", ".join(f"{c} {t}" for c, t in cols)
        if muestra.ok and muestra.filas:
            texto += "\nEjemplo:\n" + "\n".join(str(dict(zip(muestra.columnas, f))) for f in muestra.filas)
        return texto

    BUSQUEDAS = {
        "pdv": ("SELECT empresa_general AS pdv, min(nombre) AS nombre, mode(zona_comercial) AS zona, min(canton) AS canton "
                "FROM core.dim_bodega WHERE empresa_general IS NOT NULL GROUP BY 1 "
                "HAVING max(strip_accents(lower(empresa_general || ' ' || coalesce(nombre,'') || ' ' || coalesce(canton,'') || ' ' || "
                "coalesce(provincia,'') || ' ' || coalesce(zona_comercial,'')))) LIKE ? ORDER BY 1"),
        "vendedor": ("SELECT usuario_factura, nombre, puesto FROM core.dim_usuario "
                     "WHERE strip_accents(lower(coalesce(nombre,'') || ' ' || usuario_factura)) LIKE ? ORDER BY nombre"),
        "zona": ("SELECT zona_comercial, region, count(DISTINCT empresa_general) AS pdv FROM core.dim_bodega "
                 "WHERE strip_accents(lower(coalesce(zona_comercial,''))) LIKE ? GROUP BY ALL ORDER BY 1"),
        "laboratorio": ("SELECT laboratorio_unificado FROM core.dim_laboratorio "
                        "WHERE strip_accents(lower(laboratorio_unificado)) LIKE ? ORDER BY 1"),
        "producto": ("SELECT id_producto, nombre, generico, linea_1 FROM core.dim_producto "
                     "WHERE strip_accents(lower(coalesce(nombre,'') || ' ' || coalesce(generico,''))) LIKE ? ORDER BY nombre"),
    }

    def buscar_valores(self, tipo: str, texto: str, limite: int = 15) -> list[tuple]:
        sql = self.BUSQUEDAS.get(tipo)
        if not sql:
            return []
        import unicodedata
        limpio = "".join(c for c in unicodedata.normalize("NFD", texto.lower()) if unicodedata.category(c) != "Mn")
        patron = "%" + "%".join(limpio.split()) + "%"
        return [tuple(_valor(v) for v in f) for f in self._cx.consultar(sql + f" LIMIT {int(limite)}", [patron])]

    def cobertura(self) -> str:
        partes = []
        for tabla, expr in TABLAS_HECHOS.items():
            try:
                valor = self._cx.consultar(f"SELECT {expr} FROM core.{tabla}")[0][0]
                partes.append(f"- core.{tabla}: hasta {_valor(valor)}")
            except duckdb.Error:
                continue
        return "\n".join(partes)
