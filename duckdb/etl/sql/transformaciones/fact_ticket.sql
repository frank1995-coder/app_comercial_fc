-- core.fact_ticket  <- raw.fact_venta_cabecera   (FACT_TICKET del PBIX)
DELETE FROM core.fact_ticket WHERE anio_mes IN (SELECT anio_mes FROM _meses_afectados);

INSERT INTO core.fact_ticket
SELECT
    c.periodo // 100,
    make_date(c.periodo // 10000, c.periodo // 100 % 100, 1),
    coalesce(b.id_bodega, -1),
    etl.normalizar_usuario(c.usuario_factura),
    count(*)
FROM raw.fact_venta_cabecera AS c
LEFT JOIN core.dim_bodega AS b ON b.id_bodega = c.id_bodega
WHERE c.periodo // 100 IN (SELECT anio_mes FROM _meses_afectados)
  AND etl.normalizar_usuario(c.usuario_factura) NOT IN (SELECT usuario_factura FROM etl.cfg_usuario_auditoria)
GROUP BY ALL;
