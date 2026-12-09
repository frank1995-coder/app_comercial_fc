WITH v AS (
  SELECT b.zona_comercial AS zona, sum(f.venta_comercial) AS venta
  FROM core.fact_pdv_mes f JOIN core.dim_bodega b USING (id_bodega)
  WHERE f.anio_mes = 202611 AND b.zona_comercial NOT LIKE 'BODEGA%'
  GROUP BY 1),
z AS (SELECT empresa_general, any_value(zona_comercial) AS zona FROM core.dim_bodega GROUP BY 1),
p AS (
  SELECT z.zona, sum(p.presupuesto) AS ppto
  FROM core.psto p JOIN z USING (empresa_general)
  WHERE p.tipo_presupuesto = 'Venta' AND p.anio = 2026 AND p.mes = 11
  GROUP BY 1)
SELECT zona, venta, ppto, venta / ppto AS cumplimiento
FROM v JOIN p USING (zona) ORDER BY cumplimiento;

-----
SELECT b.empresa_general AS pdv, min(b.nombre) AS nombre,
       sum(f.venta_comercial) FILTER (WHERE f.anio_mes BETWEEN 202601 AND 202611) AS venta_2026,
       sum(f.venta_comercial) FILTER (WHERE f.anio_mes BETWEEN 202501 AND 202511) AS venta_2025,
       venta_2026 / venta_2025 - 1 AS crecimiento
FROM core.fact_pdv_mes f JOIN core.dim_bodega b USING (id_bodega)
WHERE b.zona_comercial NOT LIKE 'BODEGA%'
GROUP BY 1 HAVING venta_2025 > 0
ORDER BY crecimiento DESC LIMIT 10;

-----
SELECT f.anio_mes, l.laboratorio_unificado, sum(f.venta_neta) AS venta_le
FROM core.fact_producto f JOIN core.dim_le l USING (campo_clave)
WHERE l.categoria = 'LE' AND f.anio_mes BETWEEN 202601 AND 202602
GROUP BY ALL ORDER BY 1, 2;

-----
SELECT u.nombre, sum(d.subtotal - d.devolucion) AS venta, count(DISTINCT d.id_venta_cab) AS tickets
FROM core.fact_venta_detalle d
JOIN core.dim_bodega b USING (id_bodega)
JOIN core.dim_usuario u USING (usuario_factura)
WHERE d.fecha = DATE '2026-12-05' AND b.empresa_general = 'FC020'
GROUP BY 1 ORDER BY venta DESC LIMIT 5;
