"""Reglas de negocio de los indicadores (puras, sin I/O). Equivalen a las medidas DAX del PBIX."""
from __future__ import annotations

from collections.abc import Iterable
from enum import Enum


class Banda(str, Enum):
    """Semáforo de cumplimiento (igual al diseño Ruta PDV)."""

    GE100 = "ge100"   # >= 100 %
    B95 = "b95"       # 95 – 100 %
    B90 = "b90"       # 90 – 95 %
    LT90 = "lt90"     # < 90 %


def dividir(a: float | None, b: float | None) -> float | None:
    """DIVIDE de DAX: None si el denominador es 0 o falta."""
    if a is None or not b:
        return None
    return a / b


def cumplimiento(actual: float | None, presupuesto: float | None) -> float | None:
    return dividir(actual, presupuesto)


def crecimiento(actual: float | None, anterior: float | None) -> float | None:
    """Var % vs año anterior: actual / anterior - 1."""
    r = dividir(actual, anterior)
    return None if r is None else r - 1


def banda(cumpl: float | None) -> Banda | None:
    if cumpl is None:
        return None
    if cumpl >= 1:
        return Banda.GE100
    if cumpl >= 0.95:
        return Banda.B95
    if cumpl >= 0.90:
        return Banda.B90
    return Banda.LT90


def proyectar(valor: float | None, dias_transcurridos: int, dias_totales: int) -> float | None:
    """[Venta proy] = venta / días transcurridos * días del periodo."""
    if valor is None or dias_transcurridos <= 0:
        return None
    return valor / dias_transcurridos * dias_totales


def sumar(valores: Iterable[float | None]) -> float | None:
    """SUM de DAX: None si no hay ningún valor."""
    total, hay = 0.0, False
    for v in valores:
        if v is not None:
            total += v
            hay = True
    return total if hay else None
