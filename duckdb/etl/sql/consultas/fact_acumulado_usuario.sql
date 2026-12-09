-- raw.fact_acumulado_usuario  (incremental, partición mensual)
-- Se agrega al grano del modelo (mes, bodega, producto, usuario) en el origen.
SELECT
    CAST(periodo / 100 AS int)    AS anio_mes,
    CAST(id_bodega AS bigint)     AS id_bodega,
    CAST(id_producto AS bigint)   AS id_producto,
    usuario_factura,
    CAST(SUM(venta_neta) AS float)          AS venta_neta,
    CAST(SUM(utilidad_bruta_neta) AS float) AS utilidad_bruta_neta,
    CAST(SUM(cantidad_vendida) AS float)    AS cantidad_vendida,
    CAST(SUM(descuento_neto) AS float)      AS descuento_neto,
    CAST(SUM(descuento_venta) AS float)     AS descuento_venta
FROM dbo.FACT_ACUMULADO_USUARIO
WHERE periodo BETWEEN ? AND ?
GROUP BY CAST(periodo / 100 AS int), id_bodega, id_producto, usuario_factura
