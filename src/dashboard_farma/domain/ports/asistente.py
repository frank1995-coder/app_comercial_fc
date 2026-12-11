"""Puertos del asistente de datos.

Entrada (driving): AsistenteDatos — lo que usa cualquier interfaz (Streamlit, API).
Salida (driven): ConsultorSQL (ejecuta SQL de solo lectura) y FuenteDiccionario (describe los datos).
"""
from __future__ import annotations

from typing import Protocol

from ..entities.chat import MensajeChat, RespuestaAsistente, ResultadoConsulta


class AsistenteDatos(Protocol):
    def preguntar(self, pregunta: str, historial: list[MensajeChat]) -> RespuestaAsistente: ...


class ConsultorSQL(Protocol):
    def ejecutar(self, sql: str, limite_filas: int = 500) -> ResultadoConsulta:
        """Ejecuta una consulta de solo lectura. Nunca lanza: los errores vuelven en ResultadoConsulta.error."""
        ...

    def describir_tabla(self, tabla: str) -> str:
        """Columnas reales y algunas filas de ejemplo de core.<tabla>."""
        ...

    def buscar_valores(self, tipo: str, texto: str, limite: int = 15) -> list[tuple]:
        """Busca PDV, vendedores, zonas, laboratorios o productos por texto aproximado."""
        ...

    def cobertura(self) -> str:
        """Hasta qué fecha llega cada tabla de hechos (texto para el LLM)."""
        ...


class FuenteDiccionario(Protocol):
    def leer(self) -> str: ...
