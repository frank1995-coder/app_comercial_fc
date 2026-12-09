-- core.fact_ticket_le  <- raw.fact_venta_detalle + raw.dim_le   (FACT_TICKET_LE del PBIX)
-- Ticket LE = factura con al menos un producto LE vigente en ese mes.
DELETE FROM core.fact_ticket_le WHERE anio_mes IN (SELECT anio_mes FROM _meses_afectados);

INSERT INTO core.fact_ticket_le
WITH le AS (
    SELECT DISTINCT id_producto, CAST(periodo_inicio // 100 AS INTEGER) AS anio_mes
    FROM raw.dim_le
    WHERE upper(trim(categoria)) = 'LE' AND periodo_inicio IS NOT NULL
),
por_ticket AS (
    SELECT
        d.id_venta_cab,
        d.periodo // 100                           AS anio_mes,
        d.id_bodega,
        etl.normalizar_usuario(d.usuario_factura)  AS usuario_factura,
        sum(d.subtotal - d.devolucion)             AS venta_neta_le
    FROM raw.fact_venta_detalle AS d
    JOIN le ON le.id_producto = d.id_producto AND le.anio_mes = d.periodo // 100
    WHERE d.periodo // 100 IN (SELECT anio_mes FROM _meses_afectados)
    GROUP BY ALL
)
SELECT
    t.anio_mes, make_date(t.anio_mes // 100, t.anio_mes % 100, 1),
    coalesce(b.id_bodega, -1), t.usuario_factura,
    sum(t.venta_neta_le), count(*)
FROM por_ticket AS t
LEFT JOIN core.dim_bodega AS b ON b.id_bodega = t.id_bodega
WHERE t.usuario_factura NOT IN (SELECT usuario_factura FROM etl.cfg_usuario_auditoria)
GROUP BY ALL;
