"""Entidades del asistente conversacional (sin dependencias externas)."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class ResultadoConsulta:
    sql: str
    columnas: list[str] = field(default_factory=list)
    filas: list[tuple[Any, ...]] = field(default_factory=list)
    truncado: bool = False                 # había más filas que el límite
    error: str | None = None
    segundos: float = 0.0

    @property
    def ok(self) -> bool:
        return self.error is None


TIPOS_GRAFICO = ("linea", "barra", "barra_horizontal", "area", "torta", "dispersion")


@dataclass(frozen=True)
class GraficoChat:
    """Gráfico pedido por el usuario: qué columnas van en cada eje y los datos ya consultados."""

    tipo: str                              # uno de TIPOS_GRAFICO
    titulo: str
    eje_x: str
    columnas_y: list[str]
    datos: ResultadoConsulta
    color: str | None = None               # columna para separar series (opcional)


@dataclass(frozen=True)
class MensajeChat:
    rol: str                               # "usuario" | "asistente"
    texto: str
    consultas: list[ResultadoConsulta] = field(default_factory=list)
    graficos: list[GraficoChat] = field(default_factory=list)


@dataclass(frozen=True)
class RespuestaAsistente:
    texto: str
    consultas: list[ResultadoConsulta] = field(default_factory=list)
    graficos: list[GraficoChat] = field(default_factory=list)
