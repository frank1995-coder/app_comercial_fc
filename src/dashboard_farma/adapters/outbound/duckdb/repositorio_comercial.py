"""Adaptador de salida: implementa RepositorioComercial con SQL sobre el esquema `core`.

Fuentes (mismas medidas del PBIX GESTION PRESUPUESTO):
- Venta, UB y transacciones: core.fact_pdv_mes (venta_comercial, utilidad_bruta_comercial,
  ticket_mes). Se refresca a diario y cuadra con SUM(fact_producto) con diferencias < 0,03 %.
- Presupuestos: core.psto (tipo 'Venta', 'Utilidad Bruta', 'LE' por laboratorio).
- Líneas Estratégicas: core.fact_producto ⨝ core.dim_le (categoria = 'LE'), por laboratorio.
  Los meses que fact_producto aún no tiene se completan con core.fact_venta_detalle
  (subtotal − devolución; cuadra al centavo con fact_producto en venta, la UB es aproximada).
- Seguimiento diario LE (Pareto): core.fact_venta_detalle por día.
- PDV = dim_bodega.empresa_general (FC004…); zona_comercial y región salen de dim_bodega.
"""
from __future__ import annotations

from datetime import date, timedelta

from ....domain.entities import EstadoDatos, RegistroLeDia, RegistroLeMes, RegistroPdvMes
from .connection import ConexionDuckDB

# Una fila por bodega física; varias bodegas pueden compartir empresa_general.
_PDV = """
pdv AS (
    SELECT empresa_general AS pdv,
           min(nombre) AS nombre,
           mode(zona_comercial) AS zona,
           mode(region) AS region
    FROM core.dim_bodega
    WHERE empresa_general IS NOT NULL
    GROUP BY empresa_general
)"""

SQL_PDV_MES = f"""
WITH {_PDV},
venta AS (
    SELECT b.empresa_general AS pdv, f.anio_mes,
           sum(f.venta_comercial) AS venta,
           sum(f.utilidad_bruta_comercial) AS ub,
           sum(f.ticket_mes) AS transacciones
    FROM core.fact_pdv_mes f
    JOIN core.dim_bodega b USING (id_bodega)
    WHERE f.anio_mes >= ?
    GROUP BY ALL
),
ppto AS (
    SELECT empresa_general AS pdv, anio * 100 + mes AS anio_mes,
           sum(presupuesto) FILTER (WHERE tipo_presupuesto = 'Venta') AS ppto_venta,
           sum(presupuesto) FILTER (WHERE tipo_presupuesto = 'Utilidad Bruta') AS ppto_ub
    FROM core.psto
    WHERE anio * 100 + mes >= ?
      AND tipo_presupuesto IN ('Venta', 'Utilidad Bruta')
    GROUP BY ALL
)
SELECT coalesce(v.pdv, p.pdv) AS pdv,
       coalesce(d.nombre, coalesce(v.pdv, p.pdv)) AS nombre,
       d.zona, d.region,
       coalesce(v.anio_mes, p.anio_mes) AS anio_mes,
       v.venta, v.ub, v.transacciones, p.ppto_venta, p.ppto_ub
FROM venta v
FULL JOIN ppto p ON p.pdv = v.pdv AND p.anio_mes = v.anio_mes
LEFT JOIN pdv d ON d.pdv = coalesce(v.pdv, p.pdv)
WHERE coalesce(d.zona, '') NOT SIMILAR TO ?
ORDER BY 1, 5
"""

SQL_LE_MES = f"""
WITH {_PDV},
limite AS (SELECT coalesce(max(anio_mes), 0) AS ultimo FROM core.fact_producto),
venta_producto AS (
    SELECT f.id_bodega, f.anio_mes, l.laboratorio_unificado AS laboratorio,
           sum(f.venta_neta) AS venta, sum(f.utilidad_bruta_neta) AS ub
    FROM core.fact_producto f
    JOIN core.dim_le l USING (campo_clave)
    WHERE l.categoria = 'LE' AND f.anio_mes >= ?
    GROUP BY ALL
),
venta_detalle AS (                     -- meses que fact_producto todavía no tiene
    SELECT d.id_bodega, d.periodo // 100 AS anio_mes, l.laboratorio_unificado AS laboratorio,
           sum(d.subtotal - d.devolucion) AS venta,
           sum(d.subtotal - d.devolucion - (d.costo_venta - d.costo_devolucion)) AS ub
    FROM core.fact_venta_detalle d
    JOIN core.dim_le l ON l.campo_clave = d.id_producto * 1000000 + d.periodo // 100
    WHERE l.categoria = 'LE'
      AND d.fecha >= make_date((SELECT ultimo FROM limite) // 100, (SELECT ultimo FROM limite) % 100, 1) + INTERVAL 1 MONTH
    GROUP BY ALL
),
venta AS (
    SELECT b.empresa_general AS pdv, v.anio_mes, v.laboratorio, sum(v.venta) AS venta, sum(v.ub) AS ub
    FROM (SELECT * FROM venta_producto UNION ALL SELECT * FROM venta_detalle) v
    JOIN core.dim_bodega b USING (id_bodega)
    GROUP BY ALL
),
ppto AS (
    SELECT empresa_general AS pdv, anio * 100 + mes AS anio_mes, laboratorio,
           sum(presupuesto) AS ppto
    FROM core.psto
    WHERE tipo_presupuesto = 'LE' AND anio * 100 + mes >= ?
    GROUP BY ALL
)
SELECT coalesce(v.pdv, p.pdv), coalesce(v.anio_mes, p.anio_mes), coalesce(v.laboratorio, p.laboratorio),
       v.venta, v.ub, p.ppto
FROM venta v
FULL JOIN ppto p ON p.pdv = v.pdv AND p.anio_mes = v.anio_mes AND p.laboratorio = v.laboratorio
LEFT JOIN pdv d ON d.pdv = coalesce(v.pdv, p.pdv)
WHERE coalesce(d.zona, '') NOT SIMILAR TO ?
"""

SQL_LE_DIA = """
SELECT b.empresa_general AS pdv, l.laboratorio_unificado AS laboratorio, day(d.fecha) AS dia,
       sum(d.subtotal - d.devolucion) AS venta
FROM core.fact_venta_detalle d
JOIN core.dim_le l ON l.campo_clave = d.id_producto * 1000000 + d.periodo // 100
JOIN core.dim_bodega b USING (id_bodega)
WHERE l.categoria = 'LE' AND d.fecha >= ? AND d.fecha < ?
GROUP BY ALL
"""

SQL_ESTADO = """
SELECT (SELECT max(fecha) FROM core.fact_pdv_mes),
       (SELECT max(anio_mes) FROM core.fact_producto),
       (SELECT strftime(max(fin), '%Y-%m-%d %H:%M') FROM etl.bitacora WHERE estado = 'OK')
"""


class RepositorioComercialDuckDB:
    def __init__(self, conexion: ConexionDuckDB, *, zonas_excluidas: str = "(BODEGA|ADMIN).*") -> None:
        self._cx = conexion
        self._excluir = zonas_excluidas  # regex SIMILAR TO sobre zona_comercial

    def registros_pdv_mes(self, desde_anio_mes: int) -> list[RegistroPdvMes]:
        filas = self._cx.consultar(SQL_PDV_MES, [desde_anio_mes, desde_anio_mes, self._excluir])
        return [RegistroPdvMes(*f) for f in filas]

    def registros_le_mes(self, desde_anio_mes: int) -> list[RegistroLeMes]:
        filas = self._cx.consultar(SQL_LE_MES, [desde_anio_mes, desde_anio_mes, self._excluir])
        return [RegistroLeMes(*f) for f in filas]

    def registros_le_dia(self, anio_mes: int) -> list[RegistroLeDia]:
        inicio = date(anio_mes // 100, anio_mes % 100, 1)
        fin = (inicio + timedelta(days=32)).replace(day=1)
        return [RegistroLeDia(*f) for f in self._cx.consultar(SQL_LE_DIA, [inicio, fin])]

    def estado_datos(self) -> EstadoDatos:
        fecha, ultimo_mes, carga = self._cx.consultar(SQL_ESTADO)[0]
        if fecha is not None and not isinstance(fecha, date):
            fecha = date.fromisoformat(str(fecha)[:10])
        return EstadoDatos(fecha_datos=fecha, ultimo_mes_producto=ultimo_mes, ultima_carga=carga)
