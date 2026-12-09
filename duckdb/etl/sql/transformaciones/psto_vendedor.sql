-- core.psto_vendedor  <- ref.psto_vendedor  (reconstrucción completa)
DELETE FROM core.psto_vendedor;
INSERT INTO core.psto_vendedor
SELECT etl.normalizar_usuario(usuario_factura),
       coalesce(etl.llave(empresa_general), '(SIN PDV)'),
       anio, status, mes, tipo_presupuesto, mes_nombre, fecha_mes,
       etl.llave(laboratorio), presupuesto
FROM ref.psto_vendedor;
