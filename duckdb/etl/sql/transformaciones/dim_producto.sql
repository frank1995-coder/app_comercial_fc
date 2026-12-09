-- core.dim_producto: upsert desde raw (mismas columnas derivadas del PBIX).
INSERT INTO core.dim_producto
SELECT
    id_producto, nombre, generico, tipo_producto,
    CASE tipo_producto WHEN 'P' THEN 'Inventario Fisico' WHEN 'S' THEN 'Servicio' ELSE 'Otros' END,
    CASE WHEN tipo_producto = 'P' AND aplica_iva = 'S' THEN 'Productos Exhibicion'
         WHEN tipo_producto = 'P' AND aplica_iva = 'N' THEN 'Medicina'
         WHEN tipo_producto = 'S' THEN 'Servicio' ELSE 'Otros' END,
    linea_1, linea_2,
    nombre || ' | ' || CAST(id_producto AS VARCHAR),
    true
FROM raw.dim_producto
ON CONFLICT (id_producto) DO UPDATE SET
    nombre = excluded.nombre, generico = excluded.generico, tipo_producto = excluded.tipo_producto,
    tipo_producto_des = excluded.tipo_producto_des, clasificacion_productos = excluded.clasificacion_productos,
    linea_1 = excluded.linea_1, linea_2 = excluded.linea_2, producto_pareto = excluded.producto_pareto,
    activo = true;

UPDATE core.dim_producto SET activo = false
WHERE id_producto <> -1 AND id_producto NOT IN (SELECT id_producto FROM raw.dim_producto);
