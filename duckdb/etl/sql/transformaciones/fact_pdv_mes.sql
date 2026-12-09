-- core.fact_pdv_mes  <- raw.fact_pdv_mes + tickets del mes (raw.fact_venta_cabecera)
-- Igual que el PBIX: el conteo de tickets por PDV NO excluye usuarios de auditoría.
DELETE FROM core.fact_pdv_mes WHERE anio_mes IN (SELECT anio_mes FROM _meses_afectados);

INSERT INTO core.fact_pdv_mes
WITH t AS (
    SELECT periodo // 100 AS anio_mes, id_bodega, count(*) AS ticket_mes
    FROM raw.fact_venta_cabecera
    WHERE periodo // 100 IN (SELECT anio_mes FROM _meses_afectados)
    GROUP BY ALL
)
SELECT
    p.periodo, coalesce(b.id_bodega, -1), p.fecha, p.venta_comercial, p.utilidad_bruta_comercial,
    p.periodo // 100, coalesce(t.ticket_mes, 0)
FROM raw.fact_pdv_mes AS p
LEFT JOIN core.dim_bodega AS b ON b.id_bodega = p.id_bodega
LEFT JOIN t ON t.anio_mes = p.periodo // 100 AND t.id_bodega = p.id_bodega
WHERE p.periodo // 100 IN (SELECT anio_mes FROM _meses_afectados);
