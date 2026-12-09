-- raw.fact_venta_cabecera  (incremental, partición diaria)
SELECT
    CAST(id_venta_cab AS bigint) AS id_venta_cab,
    CAST(periodo AS int)         AS periodo,
    CAST(id_bodega AS bigint)    AS id_bodega,
    usuario_factura
FROM dbo.FACT_VENTA_CABECERA
WHERE periodo BETWEEN ? AND ?
