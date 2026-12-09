-- core.fact_ticket_lm  <- raw.fact_venta_detalle, solo lunes   (FACT_TICKET_LM del PBIX)
DELETE FROM core.fact_ticket_lm WHERE anio_mes IN (SELECT anio_mes FROM _meses_afectados);

INSERT INTO core.fact_ticket_lm
WITH por_ticket AS (
    SELECT
        d.id_venta_cab,
        d.periodo // 100                           AS anio_mes,
        d.id_bodega,
        etl.normalizar_usuario(d.usuario_factura)  AS usuario_factura,
        sum(d.subtotal - d.devolucion)             AS venta_neta_lm
    FROM raw.fact_venta_detalle AS d
    WHERE d.periodo // 100 IN (SELECT anio_mes FROM _meses_afectados)
      AND isodow(etl.periodo_a_fecha(d.periodo)) = 1          -- lunes
    GROUP BY ALL
)
SELECT
    t.anio_mes, make_date(t.anio_mes // 100, t.anio_mes % 100, 1),
    coalesce(b.id_bodega, -1), t.usuario_factura,
    sum(t.venta_neta_lm), count(*)
FROM por_ticket AS t
LEFT JOIN core.dim_bodega AS b ON b.id_bodega = t.id_bodega
WHERE t.usuario_factura NOT IN (SELECT usuario_factura FROM etl.cfg_usuario_auditoria)
GROUP BY ALL;
