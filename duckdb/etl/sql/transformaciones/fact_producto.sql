-- core.fact_producto  <- raw.fact_acumulado_usuario   (FACT_PRODUCTO del PBIX)
-- Requiere la tabla temporal _meses_afectados(anio_mes INTEGER).
DELETE FROM core.fact_producto WHERE anio_mes IN (SELECT anio_mes FROM _meses_afectados);

INSERT INTO core.fact_producto
SELECT
    f.anio_mes,
    make_date(f.anio_mes // 100, f.anio_mes % 100, 1),
    f.id_bodega,
    coalesce(p.id_producto, -1),                                -- huérfano -> SIN PRODUCTO
    etl.normalizar_usuario(f.usuario_factura),
    sum(f.venta_neta), sum(f.utilidad_bruta_neta), sum(f.cantidad_vendida),
    sum(f.descuento_neto), sum(f.descuento_venta),
    le.campo_clave                                              -- NULL si no es LE ese mes
FROM raw.fact_acumulado_usuario AS f
JOIN raw.dim_bodega            AS b  ON b.id_bodega = f.id_bodega          -- INNER JOIN del PBIX
LEFT JOIN core.dim_producto    AS p  ON p.id_producto = f.id_producto
LEFT JOIN core.dim_le          AS le ON le.campo_clave = f.id_producto * 1000000 + f.anio_mes
WHERE f.anio_mes IN (SELECT anio_mes FROM _meses_afectados)
  AND etl.normalizar_usuario(f.usuario_factura) NOT IN (SELECT usuario_factura FROM etl.cfg_usuario_auditoria)
GROUP BY ALL;
