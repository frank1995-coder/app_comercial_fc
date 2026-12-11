"""Puerto de SALIDA (driven): de dónde salen los datos comerciales.

El dominio no sabe si detrás hay DuckDB, SQL Server o una API: solo conoce este contrato.
"""
from __future__ import annotations

from typing import Protocol

from ..entities import (
    EstadoDatos, RegistroLeDia, RegistroLeMes, RegistroPdvMes, RegistroPresupuestoVendedor, RegistroVentaVendedor, UbicacionBodega,
)


class RepositorioComercial(Protocol):
    def registros_pdv_mes(self, desde_anio_mes: int) -> list[RegistroPdvMes]:
        """Venta, UB, transacciones y presupuestos por PDV y mes."""
        ...

    def registros_le_mes(self, desde_anio_mes: int) -> list[RegistroLeMes]:
        """Venta, UB y presupuesto de Líneas Estratégicas por PDV, mes y laboratorio."""
        ...

    def registros_le_dia(self, anio_mes: int) -> list[RegistroLeDia]:
        """Venta LE diaria por PDV y laboratorio dentro de un mes (para el seguimiento del Pareto)."""
        ...

    def registros_vendedor_mes(
        self, anio_mes: int,
    ) -> tuple[list[RegistroVentaVendedor], list[RegistroPresupuestoVendedor]]:
        """Venta por vendedor × bodega y PSTO_VENDEDOR del mes (página Presp Vendedor)."""
        ...

    def ubicaciones_bodega(self) -> list[UbicacionBodega]:
        """Bodegas activas con latitud y longitud cargadas."""
        ...

    def estado_datos(self) -> EstadoDatos:
        """Hasta qué fecha hay datos y cuándo se cargaron."""
        ...
