-- raw.dim_bodega  (carga completa)
SELECT
    CAST(id_bodega AS bigint) AS id_bodega,
    codigo, nombre, zona_comercial, empresa_general,
    region, provincia, canton, supervisor_venta
FROM dbo.DIM_BODEGA
