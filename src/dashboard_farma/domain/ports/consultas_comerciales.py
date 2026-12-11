"""Puerto de ENTRADA (driving): lo que el backend ofrece a cualquier interfaz.

Streamlit (o una API, o un CLI) solo depende de este contrato. Si cambia la base de datos o
la forma de calcular, los adaptadores de entrada no se enteran.
"""
from __future__ import annotations

from typing import Protocol

from ..entities import (
    Cierre, DetallePdv, Lineas, Metadatos, ParetoLE, PdvNuevo, PlanCentinela, PresupuestoVendedores, PuntoMensual, ResumenGrupo, ResumenPdv, UbicacionBodega,
)
from ..value_objects.date_range import Alcance, Corte


class ConsultasComerciales(Protocol):
    def metadatos(self) -> Metadatos: ...

    def resumen_pdvs(self, corte: Corte, alcance: Alcance) -> list[ResumenPdv]: ...

    def resumen_zonas(self, corte: Corte, alcance: Alcance) -> tuple[ResumenGrupo, list[ResumenGrupo]]:
        """(total, zonas)."""
        ...

    def detalle_pdv(self, pdv: str, corte: Corte, alcance: Alcance) -> DetallePdv | None: ...

    def cierre(self, corte: Corte) -> Cierre: ...

    def nuevos(self, corte: Corte, alcance: Alcance) -> list[PdvNuevo]: ...

    def lineas(self, corte: Corte, alcance: Alcance, zona: str | None = None) -> Lineas: ...

    def centinela(self, corte: Corte, inicio: int | None = None) -> PlanCentinela | None:
        """Antes vs después del descuento permanente del grupo Centinela (None si no hay grupo)."""
        ...

    def pareto_le(self, corte: Corte, zona: str | None = None) -> ParetoLE | None:
        """PDV que suman el 80 % de la brecha LE de su zona, fijos desde el día base."""
        ...

    def serie_mensual(self, anio: int, zona: str | None = None, pdv: str | None = None) -> list[PuntoMensual]:
        """Mes a mes del total, de una zona o de un PDV."""
        ...

    def presupuesto_vendedores(self, corte: Corte, zona: str | None = None,
                               pdv: str | None = None) -> PresupuestoVendedores:
        """Cumplimiento del presupuesto por vendedor (fijos y backups), igual a la página Presp Vendedor."""
        ...

    def ubicaciones(self) -> list[UbicacionBodega]:
        """Bodegas con coordenadas, para el mapa."""
        ...
