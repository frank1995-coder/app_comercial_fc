-- core.psto  <- ref.psto_pdv  (reconstrucción completa)
DELETE FROM core.psto;
INSERT INTO core.psto
SELECT fecha_mes, anio, mes, mes_nombre,
       coalesce(etl.llave(empresa_general), '(SIN PDV)'),
       tipo_presupuesto, presupuesto, etl.llave(laboratorio)
FROM ref.psto_pdv;
