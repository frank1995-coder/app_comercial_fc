-- core.dim_bodega: upsert desde raw (las filas que ya no vienen quedan activo=false).
INSERT INTO core.dim_bodega
SELECT id_bodega, codigo, nombre, zona_comercial,
       coalesce(etl.llave(empresa_general), '(SIN PDV)'),
       region, provincia, canton, supervisor_venta, true
FROM raw.dim_bodega
ON CONFLICT (id_bodega) DO UPDATE SET
    codigo = excluded.codigo, nombre = excluded.nombre, zona_comercial = excluded.zona_comercial,
    empresa_general = excluded.empresa_general, region = excluded.region,
    provincia = excluded.provincia, canton = excluded.canton,
    supervisor_venta = excluded.supervisor_venta, activo = true;

UPDATE core.dim_bodega SET activo = false
WHERE id_bodega <> -1 AND id_bodega NOT IN (SELECT id_bodega FROM raw.dim_bodega);
