-- core.fact_venta_detalle  <- raw.fact_venta_detalle   (tabla DirectQuery del PBIX)
DELETE FROM core.fact_venta_detalle WHERE periodo // 100 IN (SELECT anio_mes FROM _meses_afectados);

INSERT INTO core.fact_venta_detalle
SELECT
    coalesce(d.fecha, etl.periodo_a_fecha(d.periodo)),
    d.periodo,
    coalesce(b.id_bodega, -1),
    coalesce(p.id_producto, -1),
    d.id_venta_cab,
    etl.normalizar_usuario(d.usuario_factura),
    d.subtotal, d.devolucion, d.costo_venta, d.costo_devolucion,
    d.valor_recuperar, d.costo_bonificacion, d.cantidad_vendida
FROM raw.fact_venta_detalle  AS d
LEFT JOIN core.dim_bodega    AS b ON b.id_bodega = d.id_bodega
LEFT JOIN core.dim_producto  AS p ON p.id_producto = d.id_producto
WHERE d.periodo // 100 IN (SELECT anio_mes FROM _meses_afectados)
  AND etl.normalizar_usuario(d.usuario_factura) NOT IN (SELECT usuario_factura FROM etl.cfg_usuario_auditoria);
