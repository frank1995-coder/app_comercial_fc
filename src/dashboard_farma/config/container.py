"""Raíz de composición: el único lugar que conoce las implementaciones concretas.

Los adaptadores de entrada piden `crear_consultas()` y reciben el puerto ConsultasComerciales.
Cambiar DuckDB por SQL Server/PostgreSQL = otro adaptador de salida aquí, nada más.
"""
from __future__ import annotations

from ..adapters.outbound.duckdb.connection import ConexionDuckDB
from ..adapters.outbound.duckdb.repositorio_comercial import RepositorioComercialDuckDB
from ..domain.ports import ConsultasComerciales
from ..domain.ports.asistente import AsistenteDatos
from ..domain.services.sales_service import ServicioComercial
from .settings import Settings


_conexiones: dict[str, ConexionDuckDB] = {}


def _conexion(s: Settings) -> ConexionDuckDB:
    """Una sola conexión por archivo: la comparten el tablero y el asistente."""
    clave = str(s.duckdb_path)
    if clave not in _conexiones:
        _conexiones[clave] = ConexionDuckDB(s.duckdb_path, memoria=s.duckdb_memoria, hilos=s.duckdb_hilos)
    return _conexiones[clave]


def crear_asistente(settings: Settings | None = None) -> AsistenteDatos:
    """Asistente de datos (LangChain + OpenAI). Lanza ValueError si falta la API key."""
    s = settings or Settings.desde_entorno()
    if not s.openai_api_key:
        raise ValueError("Falta OPENAI_API_KEY en el archivo .env")
    from ..adapters.outbound.archivos.diccionario import DiccionarioArchivo
    from ..adapters.outbound.duckdb.consultor_sql import ConsultorSqlDuckDB
    from ..adapters.outbound.llm.asistente_langchain import AsistenteLangChain  # import perezoso: langchain es opcional

    return AsistenteLangChain(
        ConsultorSqlDuckDB(_conexion(s), timeout_segundos=s.sql_timeout_segundos),
        DiccionarioArchivo(s.diccionario_path),
        modelo=s.llm_modelo, api_key=s.openai_api_key, temperatura=s.llm_temperatura,
        base_url=s.llm_base_url, razonamiento=None if s.llm_razonamiento in (None, "none") else s.llm_razonamiento,
        consultas=crear_consultas(s),                # métricas certificadas: mismas cifras que el tablero
    )


def crear_consultas(settings: Settings | None = None) -> ConsultasComerciales:
    s = settings or Settings.desde_entorno()
    conexion = _conexion(s)
    repositorio = RepositorioComercialDuckDB(conexion, zonas_excluidas=s.zonas_excluidas)
    return ServicioComercial(
        repositorio, desde_anio_mes=s.desde_anio_mes, ttl_segundos=s.ttl_segundos,
        grupo_centinela=s.centinela_pdvs, mes_inicio_centinela=s.centinela_mes_inicio,
        minimos_le=s.minimos_le, dia_base_pareto=s.pareto_dia_base, corte_pareto=s.pareto_corte,
    )
