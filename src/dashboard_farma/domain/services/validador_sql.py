"""Reglas para aceptar SQL generado por el LLM: solo lectura, una sentencia, sin acceso a archivos."""
from __future__ import annotations

import re

PROHIBIDAS = (
    "insert", "update", "delete", "merge", "create", "drop", "alter", "truncate", "copy", "attach",
    "detach", "install", "load", "pragma", "set", "reset", "call", "export", "import", "checkpoint",
    "vacuum", "grant", "revoke", "begin", "commit", "rollback", "use",
)
FUNCIONES_PROHIBIDAS = (
    "read_csv", "read_csv_auto", "read_parquet", "read_json", "read_json_auto", "read_text", "read_blob",
    "read_ndjson", "glob", "parquet_scan", "csv_scan", "sniff_csv", "duckdb_secrets", "getenv",
    "query_table", "query",
)
_COMENTARIOS = re.compile(r"--[^\n]*|/\*.*?\*/", re.S)
_TEXTO = re.compile(r"'(?:[^']|'')*'")


class SqlNoPermitido(ValueError):
    pass


def limpiar(sql: str) -> str:
    sql = sql.strip().strip("`")
    if sql.lower().startswith("sql\n"):
        sql = sql[4:]
    return sql.strip().rstrip(";").strip()


def validar(sql: str) -> str:
    """Devuelve el SQL limpio o lanza SqlNoPermitido con el motivo."""
    sql = limpiar(sql)
    if not sql:
        raise SqlNoPermitido("La consulta está vacía.")
    sin_comentarios = _COMENTARIOS.sub(" ", sql)
    sin_textos = _TEXTO.sub("''", sin_comentarios).lower()
    if ";" in sin_textos:
        raise SqlNoPermitido("Solo se permite una sentencia por consulta.")
    primera = re.match(r"\s*\(?\s*(\w+)", sin_textos)
    if not primera or primera.group(1) not in ("select", "with", "from", "values"):
        raise SqlNoPermitido("Solo se permiten consultas de lectura (SELECT / WITH).")
    palabras = set(re.findall(r"[a-z_]+", sin_textos))
    malas = sorted(palabras & set(PROHIBIDAS))
    if malas:
        raise SqlNoPermitido(f"Palabras no permitidas en la consulta: {', '.join(malas)}.")
    for f in FUNCIONES_PROHIBIDAS:
        if re.search(rf"\b{f}\s*\(", sin_textos):
            raise SqlNoPermitido(f"La función {f}() no está permitida.")
    if re.search(r"'(?:[a-z0-9]+://|/|[a-z]:\\)", sin_comentarios.lower()):
        raise SqlNoPermitido("No se permite leer archivos ni URLs.")
    return sql
