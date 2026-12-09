-- raw.fact_pdv_mes  (incremental, partición mensual; parámetros: periodo desde, periodo hasta)
SELECT
    CAST(periodo AS int)       AS periodo,
    CAST(id_bodega AS bigint)  AS id_bodega,
    CAST(fecha AS date)        AS fecha,
    CAST(venta_comercial AS float)          AS venta_comercial,
    CAST(utilidad_bruta_comercial AS float) AS utilidad_bruta_comercial
FROM dbo.FACT_PDV_MES
WHERE periodo BETWEEN ? AND ?
