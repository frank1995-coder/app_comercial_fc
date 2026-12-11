"""Capa de servicios de la UI: única puerta de Streamlit hacia el backend.

- `@st.cache_resource`: el puerto ConsultasComerciales (y con él la conexión DuckDB) se crea
  una vez por proceso y lo comparten todas las sesiones.
- `@st.cache_data`: cada consulta se cachea por (corte, alcance, ...) con caducidad; las
  entidades devueltas son dataclasses inmutables, listas para pintar.
- Errores: se traducen a ServicioNoDisponible con un mensaje legible; la UI nunca ve una
  excepción de DuckDB.
"""
from __future__ import annotations

import logging
from collections.abc import Callable
from functools import wraps
from typing import TypeVar

import streamlit as st

from dashboard_farma.config.container import crear_consultas
from dashboard_farma.domain.entities import (
    Cierre, DetallePdv, Lineas, Metadatos, ParetoLE, PdvNuevo, PlanCentinela, PresupuestoVendedores, ResumenGrupo, ResumenPdv, UbicacionBodega,
)
from dashboard_farma.domain.ports import ConsultasComerciales
from dashboard_farma.domain.value_objects import Alcance, Corte

log = logging.getLogger(__name__)
TTL = 600
T = TypeVar("T")


class ServicioNoDisponible(RuntimeError):
    """El backend no pudo responder (base no encontrada, bloqueada por el ETL, etc.)."""


@st.cache_resource(show_spinner=False)
def _puerto() -> ConsultasComerciales:
    return crear_consultas()


def _protegido(fn: Callable[..., T]) -> Callable[..., T]:
    @wraps(fn)
    def envoltura(*args, **kwargs) -> T:
        try:
            return fn(*args, **kwargs)
        except ServicioNoDisponible:
            raise
        except FileNotFoundError as e:
            raise ServicioNoDisponible(f"No se encontró la base de datos. {e}") from e
        except Exception as e:  # noqa: BLE001 — frontera con la UI
            log.exception("Error consultando el backend")
            msg = str(e)
            if "lock" in msg.lower() or "being used" in msg.lower():
                raise ServicioNoDisponible("La base está ocupada por el ETL. Intenta en unos minutos.") from e
            raise ServicioNoDisponible(f"No se pudieron obtener los datos: {msg}") from e
    return envoltura


# ---------------------------------------------------------------- consultas
@st.cache_data(ttl=TTL, show_spinner=False)
@_protegido
def get_metadatos() -> Metadatos:
    return _puerto().metadatos()


@st.cache_data(ttl=TTL, show_spinner=False)
@_protegido
def get_resumen_pdvs(corte: int, alcance: str) -> list[ResumenPdv]:
    return _puerto().resumen_pdvs(Corte.desde_anio_mes(corte), Alcance(alcance))


@st.cache_data(ttl=TTL, show_spinner=False)
@_protegido
def get_resumen_zonas(corte: int, alcance: str) -> tuple[ResumenGrupo, list[ResumenGrupo]]:
    return _puerto().resumen_zonas(Corte.desde_anio_mes(corte), Alcance(alcance))


@st.cache_data(ttl=TTL, show_spinner=False)
@_protegido
def get_detalle_pdv(pdv: str, corte: int, alcance: str) -> DetallePdv | None:
    return _puerto().detalle_pdv(pdv, Corte.desde_anio_mes(corte), Alcance(alcance))


@st.cache_data(ttl=TTL, show_spinner=False)
@_protegido
def get_cierre(corte: int) -> Cierre:
    return _puerto().cierre(Corte.desde_anio_mes(corte))


@st.cache_data(ttl=TTL, show_spinner=False)
@_protegido
def get_nuevos(corte: int, alcance: str) -> list[PdvNuevo]:
    return _puerto().nuevos(Corte.desde_anio_mes(corte), Alcance(alcance))


@st.cache_data(ttl=TTL, show_spinner=False)
@_protegido
def get_lineas(corte: int, alcance: str, zona: str | None = None) -> Lineas:
    return _puerto().lineas(Corte.desde_anio_mes(corte), Alcance(alcance), zona)


@st.cache_data(ttl=TTL, show_spinner=False)
@_protegido
def get_centinela(corte: int, inicio: int | None = None) -> PlanCentinela | None:
    return _puerto().centinela(Corte.desde_anio_mes(corte), inicio)


@st.cache_data(ttl=TTL, show_spinner=False)
@_protegido
def get_pareto(corte: int) -> ParetoLE | None:
    return _puerto().pareto_le(Corte.desde_anio_mes(corte))


@st.cache_data(ttl=TTL, show_spinner=False)
@_protegido
def get_presupuesto_vendedores(corte: int, zona: str | None = None, pdv: str | None = None) -> PresupuestoVendedores:
    return _puerto().presupuesto_vendedores(Corte.desde_anio_mes(corte), zona, pdv)


@st.cache_data(ttl=TTL, show_spinner=False)
@_protegido
def get_ubicaciones() -> list[UbicacionBodega]:
    return _puerto().ubicaciones()


def refrescar() -> None:
    """Botón Actualizar: vacía las cachés para leer lo último que cargó el ETL."""
    st.cache_data.clear()
    puerto = _puerto()
    recargar = getattr(puerto, "recargar", None)
    if callable(recargar):
        recargar()
