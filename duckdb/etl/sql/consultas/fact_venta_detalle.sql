-- raw.fact_venta_detalle  (incremental, partición diaria)
-- Igual que la tabla DirectQuery del PBIX, sin excluir auditoría (eso va en core).
SELECT
    CAST(D.periodo AS int)          AS periodo,
    CAST(D.fecha AS date)           AS fecha,
    CAST(D.id_venta_cab AS bigint)  AS id_venta_cab,
    CAST(D.id_bodega AS bigint)     AS id_bodega,
    CAST(D.id_producto AS bigint)   AS id_producto,
    C.usuario_factura,
    CAST(D.subtotal AS float)           AS subtotal,
    CAST(D.devolucion AS float)         AS devolucion,
    CAST(D.costo_venta AS float)        AS costo_venta,
    CAST(D.costo_devolucion AS float)   AS costo_devolucion,
    CAST(D.valor_recuperar AS float)    AS valor_recuperar,
    CAST(D.costo_bonificacion AS float) AS costo_bonificacion,
    CAST(D.cantidad_vendida AS float)   AS cantidad_vendida
FROM dbo.FACT_VENTA_DETALLE AS D
INNER JOIN dbo.FACT_VENTA_CABECERA AS C ON C.id_venta_cab = D.id_venta_cab
WHERE D.periodo BETWEEN ? AND ?
