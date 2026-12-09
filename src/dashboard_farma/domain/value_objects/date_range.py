"""Periodo de análisis: corte (mes) + alcance (acumulado del año o solo el mes)."""
from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import date
from enum import Enum

MESES = ["Ene", "Feb", "Mar", "Abr", "May", "Jun", "Jul", "Ago", "Sep", "Oct", "Nov", "Dic"]
MESES_LARGOS = ["Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio", "Julio", "Agosto",
                "Septiembre", "Octubre", "Noviembre", "Diciembre"]


class Alcance(str, Enum):
    ACUMULADO = "acumulado"   # enero .. mes de corte
    MES = "mes"               # solo el mes de corte


@dataclass(frozen=True, order=True)
class Corte:
    anio: int
    mes: int

    def __post_init__(self) -> None:
        if not 1 <= self.mes <= 12:
            raise ValueError(f"Mes inválido: {self.mes}")

    @classmethod
    def desde_anio_mes(cls, anio_mes: int) -> "Corte":
        return cls(anio_mes // 100, anio_mes % 100)

    @property
    def anio_mes(self) -> int:
        return self.anio * 100 + self.mes

    @property
    def etiqueta(self) -> str:
        return f"{MESES[self.mes - 1]} {self.anio}"

    @property
    def dias_del_mes(self) -> int:
        return calendar.monthrange(self.anio, self.mes)[1]

    def anterior(self) -> "Corte":
        """Mismo mes del año anterior."""
        return Corte(self.anio - 1, self.mes)

    def meses(self, alcance: Alcance) -> list[int]:
        """YYYYMM incluidos en el periodo."""
        if alcance is Alcance.MES:
            return [self.anio_mes]
        return [self.anio * 100 + m for m in range(1, self.mes + 1)]

    def contiene(self, d: date) -> bool:
        return d.year == self.anio and d.month == self.mes


def etiqueta_anio_mes(anio_mes: int) -> str:
    return Corte.desde_anio_mes(anio_mes).etiqueta
