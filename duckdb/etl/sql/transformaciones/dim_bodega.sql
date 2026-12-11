-- core.dim_bodega: upsert desde raw (las filas que ya no vienen quedan activo=false).
INSERT INTO core.dim_bodega (id_bodega, codigo, nombre, zona_comercial, empresa_general,
                              region, provincia, canton, supervisor_venta, activo)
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

-- coordenadas (ref.coordenadas_bodega, cargadas con 'run_etl.py coordenadas')
UPDATE core.dim_bodega AS b SET latitud = r.latitud, longitud = r.longitud
FROM ref.coordenadas_bodega AS r
WHERE r.codigo = b.codigo
  AND (b.latitud IS DISTINCT FROM r.latitud OR b.longitud IS DISTINCT FROM r.longitud);
