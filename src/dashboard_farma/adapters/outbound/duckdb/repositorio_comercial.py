"""Adaptador de salida: implementa RepositorioComercial con SQL sobre el esquema `core`.

Fuentes (mismas medidas del PBIX GESTION PRESUPUESTO):
- Venta y UB: core.fact_producto; transacciones: core.fact_ticket (igual que el PBI).
- Presupuestos: core.psto (tipo 'Venta', 'Utilidad Bruta', 'LE' por laboratorio).
- Líneas Estratégicas: core.fact_producto ⨝ core.dim_le (categoria = 'LE'), por laboratorio.
  Los meses que fact_producto aún no tiene se completan con core.fact_venta_detalle
  (subtotal − devolución; cuadra al centavo con fact_producto en venta, la UB es aproximada).
- Seguimiento diario LE (Pareto): core.fact_venta_detalle por día.
- PDV = dim_bodega.empresa_general (FC004…); zona_comercial y región salen de dim_bodega.
"""
from __future__ import annotations

from datetime import date, timedelta

from ....domain.entities import (
    EstadoDatos, RegistroLeDia, RegistroLeMes, RegistroPdvMes, RegistroPresupuestoVendedor, RegistroVentaVendedor, UbicacionBodega,
)
from .connection import ConexionDuckDB

# PDV = empresa_general. Una farmacia puede tener bodegas en otra zona (ej. FC002 tiene su
# "BD DUR DURAN" en BODEGA ABASTECIMIENTO): la venta se reporta en la zona de la bodega
# (como DIM_BODEGA[zona_comercial] en el PBI) y el PDV conserva su zona principal.
_PDV = """
pdv AS (
    SELECT empresa_general AS pdv,
           coalesce(min(nombre) FILTER (WHERE zona_comercial NOT SIMILAR TO '(BODEGA|ADMIN).*'), min(nombre)) AS nombre,
           coalesce(mode(zona_comercial) FILTER (WHERE zona_comercial NOT SIMILAR TO '(BODEGA|ADMIN).*'),
                    mode(zona_comercial)) AS zona,
           coalesce(mode(region) FILTER (WHERE zona_comercial NOT SIMILAR TO '(BODEGA|ADMIN).*'), mode(region)) AS region
    FROM core.dim_bodega
    WHERE empresa_general IS NOT NULL
    GROUP BY empresa_general
)"""

# Mismas medidas que el PBI GESTION PRESUPUESTO:
#   [Venta Neta Producto Actual] = SUM(FACT_PRODUCTO[venta_neta])
#   [UB Producto]                = SUM(FACT_PRODUCTO[utilidad_bruta_neta])
#   [Transacciones]              = SUM(FACT_TICKET[ticket_mes])
#   [Psto Venta] / [Psto UB]     = SUM(PSTO[presupuesto]) por tipo
SQL_PDV_MES = f"""
WITH {_PDV},
bod AS (SELECT id_bodega, empresa_general AS pdv, zona_comercial AS zona FROM core.dim_bodega
        WHERE empresa_general IS NOT NULL),
venta AS (
    SELECT b.pdv, b.zona, f.anio_mes,
           sum(f.venta_neta) AS venta, sum(f.utilidad_bruta_neta) AS ub
    FROM core.fact_producto f JOIN bod b USING (id_bodega)
    WHERE f.anio_mes >= ?
    GROUP BY ALL
),
tx AS (
    SELECT b.pdv, b.zona, t.anio_mes, sum(t.ticket_mes) AS transacciones
    FROM core.fact_ticket t JOIN bod b USING (id_bodega)
    WHERE t.anio_mes >= ?
    GROUP BY ALL
),
real AS (
    SELECT coalesce(v.pdv, t.pdv) AS pdv, coalesce(v.zona, t.zona) AS zona,
           coalesce(v.anio_mes, t.anio_mes) AS anio_mes, v.venta, v.ub, t.transacciones
    FROM venta v FULL JOIN tx t ON t.pdv = v.pdv AND t.zona IS NOT DISTINCT FROM v.zona AND t.anio_mes = v.anio_mes
),
ppto AS (
    SELECT empresa_general AS pdv, anio * 100 + mes AS anio_mes,
           sum(presupuesto) FILTER (WHERE tipo_presupuesto = 'Venta') AS ppto_venta,
           sum(presupuesto) FILTER (WHERE tipo_presupuesto = 'Utilidad Bruta') AS ppto_ub
    FROM core.psto
    WHERE anio * 100 + mes >= ? AND tipo_presupuesto IN ('Venta', 'Utilidad Bruta')
    GROUP BY ALL
),
filas AS (                              -- el presupuesto va en una fila propia, en la zona principal
    SELECT pdv, zona, anio_mes, venta, ub, transacciones, NULL::DOUBLE AS ppto_venta, NULL::DOUBLE AS ppto_ub FROM real
    UNION ALL
    SELECT p.pdv, d.zona, p.anio_mes, NULL, NULL, NULL, p.ppto_venta, p.ppto_ub FROM ppto p LEFT JOIN pdv d USING (pdv)
)
SELECT f.pdv, coalesce(d.nombre, f.pdv) AS nombre, f.zona, d.region, f.anio_mes,
       f.venta, f.ub, f.transacciones, f.ppto_venta, f.ppto_ub, d.zona AS zona_pdv
FROM filas f LEFT JOIN pdv d USING (pdv)
WHERE ?::VARCHAR IS NULL OR coalesce(f.zona, '') NOT SIMILAR TO ?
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
WHERE ?::VARCHAR IS NULL OR coalesce(d.zona, '') NOT SIMILAR TO ?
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

# Página Presp Vendedor: [Venta Neta Producto Actual] y [UB Producto] por usuario_factura,
# [Psto Venta Vendedor] = PSTO_VENDEDOR 'Volumen', [Psto UB Vendedor] = PSTO_VENDEDOR 'Utilidad'.
_USUARIO = """usr AS (SELECT usuario_factura, any_value(nombre) AS nombre, any_value(puesto) AS puesto
            FROM core.dim_usuario GROUP BY 1)"""

SQL_VENDEDOR_VENTA = f"""
WITH {_USUARIO}
SELECT f.usuario_factura, u.nombre, u.puesto, b.empresa_general, b.zona_comercial,
       sum(f.venta_neta), sum(f.utilidad_bruta_neta)
FROM core.fact_producto f
JOIN core.dim_bodega b USING (id_bodega)
LEFT JOIN usr u USING (usuario_factura)
WHERE f.anio_mes = ? AND f.usuario_factura IS NOT NULL
GROUP BY ALL
"""

SQL_VENDEDOR_PPTO = f"""
WITH {_USUARIO},
zonas AS (SELECT empresa_general, list(DISTINCT zona_comercial ORDER BY zona_comercial) AS zonas
          FROM core.dim_bodega WHERE empresa_general IS NOT NULL AND zona_comercial IS NOT NULL GROUP BY 1),
p AS (
    SELECT usuario_factura, empresa_general, status,
           sum(presupuesto) FILTER (WHERE tipo_presupuesto = 'Volumen') AS ppto_venta,
           sum(presupuesto) FILTER (WHERE tipo_presupuesto = 'Utilidad') AS ppto_ub
    FROM core.psto_vendedor
    WHERE anio * 100 + mes = ?
    GROUP BY ALL
)
SELECT p.usuario_factura, u.nombre, u.puesto, p.empresa_general, p.status, p.ppto_venta, p.ppto_ub,
       coalesce(z.zonas, [])
FROM p LEFT JOIN usr u USING (usuario_factura) LEFT JOIN zonas z USING (empresa_general)
"""

SQL_HAY_COORDENADAS = """
SELECT count(*) = 2 FROM information_schema.columns
WHERE table_schema = 'core' AND table_name = 'dim_bodega' AND column_name IN ('latitud', 'longitud')
"""

SQL_UBICACIONES = """
SELECT codigo, nombre, empresa_general, zona_comercial, latitud, longitud
FROM core.dim_bodega
WHERE activo AND latitud IS NOT NULL AND longitud IS NOT NULL AND empresa_general IS NOT NULL
ORDER BY codigo
"""

SQL_ESTADO = """
SELECT (SELECT max(fecha) FROM core.fact_pdv_mes),
       (SELECT max(anio_mes) FROM core.fact_producto),
       (SELECT strftime(max(fin), '%Y-%m-%d %H:%M') FROM etl.bitacora WHERE estado = 'OK')
"""


class RepositorioComercialDuckDB:
    def __init__(self, conexion: ConexionDuckDB, *, zonas_excluidas: str | None = None) -> None:
        self._cx = conexion
        self._excluir = zonas_excluidas or None  # regex SIMILAR TO sobre zona_comercial; None = no excluir (como el PBI)

    def registros_pdv_mes(self, desde_anio_mes: int) -> list[RegistroPdvMes]:
        filas = self._cx.consultar(SQL_PDV_MES, [desde_anio_mes] * 3 + [self._excluir] * 2)
        return [RegistroPdvMes(*f) for f in filas]

    def registros_le_mes(self, desde_anio_mes: int) -> list[RegistroLeMes]:
        filas = self._cx.consultar(SQL_LE_MES, [desde_anio_mes, desde_anio_mes, self._excluir, self._excluir])
        return [RegistroLeMes(*f) for f in filas]

    def registros_le_dia(self, anio_mes: int) -> list[RegistroLeDia]:
        inicio = date(anio_mes // 100, anio_mes % 100, 1)
        fin = (inicio + timedelta(days=32)).replace(day=1)
        return [RegistroLeDia(*f) for f in self._cx.consultar(SQL_LE_DIA, [inicio, fin])]

    def registros_vendedor_mes(
        self, anio_mes: int,
    ) -> tuple[list[RegistroVentaVendedor], list[RegistroPresupuestoVendedor]]:
        ventas = [RegistroVentaVendedor(*f) for f in self._cx.consultar(SQL_VENDEDOR_VENTA, [anio_mes])]
        pptos = [RegistroPresupuestoVendedor(*f[:7], tuple(f[7] or ()))
                 for f in self._cx.consultar(SQL_VENDEDOR_PPTO, [anio_mes])]
        return ventas, pptos

    def ubicaciones_bodega(self) -> list[UbicacionBodega]:
        """Vacío si la base aún no tiene las columnas (corre `run_etl.py coordenadas`)."""
        if not self._cx.consultar(SQL_HAY_COORDENADAS)[0][0]:
            return []
        return [UbicacionBodega(*f) for f in self._cx.consultar(SQL_UBICACIONES)]

    def estado_datos(self) -> EstadoDatos:
        fecha, ultimo_mes, carga = self._cx.consultar(SQL_ESTADO)[0]
        if fecha is not None and not isinstance(fecha, date):
            fecha = date.fromisoformat(str(fecha)[:10])
        return EstadoDatos(fecha_datos=fecha, ultimo_mes_producto=ultimo_mes, ultima_carga=carga)
