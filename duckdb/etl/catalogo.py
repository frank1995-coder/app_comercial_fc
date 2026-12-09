"""Catálogo de tablas que el ETL trae de SQL Server y cómo se sincroniza cada una.

Para agregar una tabla nueva:
  1. crear sql/consultas/<nombre>.sql (con  WHERE <col> BETWEEN ? AND ?  si es incremental)
  2. crear su tabla en sql/esquema/03_raw.sql
  3. registrarla aquí
"""
from __future__ import annotations

from .config import Config
from .particiones import Estrategia, Origen, Tabla

# Transformaciones de core. Las dimensiones van primero porque los hechos tienen
# FK hacia ellas (un hecho no puede insertarse si su dimensión no existe).
DIMENSIONES = ["dim_pdv", "dim_bodega", "dim_producto", "dim_laboratorio",
               "dim_le", "dim_usuario", "dim_desct"]
HECHOS = ["fact_producto", "fact_pdv_mes", "fact_ticket", "fact_ticket_desct",
          "fact_ticket_le", "fact_ticket_lm", "fact_venta_detalle"]
SHAREPOINT = ["psto", "psto_vendedor", "guia_comercial"]

ORDEN_TRANSFORMACIONES = DIMENSIONES + HECHOS + SHAREPOINT
# Se reconstruyen completas (no por mes).
TRANSFORMACIONES_COMPLETAS = set(DIMENSIONES) | set(SHAREPOINT)
# Se ejecutan en todas las corridas (son baratas y los hechos dependen de ellas).
TRANSFORMACIONES_SIEMPRE = set(DIMENSIONES)


def construir_catalogo(cfg: Config) -> list[Tabla]:
    D, M = cfg.reproceso_dias, cfg.reproceso_meses
    return [
        # ---- dimensiones: snapshot completo en cada corrida ----------------
        Tabla("dim_bodega", "raw.dim_bodega", Estrategia.COMPLETA),
        Tabla("dim_producto", "raw.dim_producto", Estrategia.COMPLETA),
        Tabla("dim_le", "raw.dim_le", Estrategia.COMPLETA,
                            refresca=("fact_producto", "fact_ticket_le")),
        Tabla("dim_usuario", "raw.dim_usuario", Estrategia.COMPLETA),
        Tabla("dim_persona", "raw.dim_persona", Estrategia.COMPLETA,
                            origen=Origen.RRHH),
        # ---- hechos: incrementales por partición --------------------------
        Tabla("fact_pdv_mes", "raw.fact_pdv_mes", Estrategia.MENSUAL,
                            columna_particion="periodo", granularidad_columna="dia",
                            reproceso=M, refresca=("fact_pdv_mes",)),
        Tabla("fact_acumulado_usuario", "raw.fact_acumulado_usuario", Estrategia.MENSUAL,
                            columna_particion="anio_mes", granularidad_columna="mes",
                            reproceso=M, refresca=("fact_producto",)),
        Tabla("fact_venta_cabecera", "raw.fact_venta_cabecera", Estrategia.DIARIA,
                            columna_particion="periodo", reproceso=D,
                            refresca=("fact_pdv_mes", "fact_ticket", "fact_ticket_desct")),
        Tabla("fact_venta_detalle", "raw.fact_venta_detalle", Estrategia.DIARIA,
                            columna_particion="periodo", reproceso=D,
                            refresca=("fact_ticket_le", "fact_ticket_lm", "fact_venta_detalle")),
    ]
