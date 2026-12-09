-- core.fact_ticket_desct  <- raw.fact_venta_cabecera en los días marcados en core.dim_desct
DELETE FROM core.fact_ticket_desct WHERE anio_mes IN (SELECT anio_mes FROM _meses_afectados);

INSERT INTO core.fact_ticket_desct
SELECT
    c.periodo,
    d.fecha,
    c.periodo // 100,
    coalesce(b.id_bodega, -1),
    etl.normalizar_usuario(c.usuario_factura),
    count(*),
    date_trunc('month', d.fecha)::DATE,
    d.tipo,
    d.categoria
FROM raw.fact_venta_cabecera AS c
JOIN core.dim_desct          AS d ON d.periodo = c.periodo AND d.categoria IS NOT NULL
LEFT JOIN core.dim_bodega    AS b ON b.id_bodega = c.id_bodega
WHERE c.periodo // 100 IN (SELECT anio_mes FROM _meses_afectados)
  AND etl.normalizar_usuario(c.usuario_factura) NOT IN (SELECT usuario_factura FROM etl.cfg_usuario_auditoria)
GROUP BY ALL;
