-- core.dim_laboratorio: unión de DIM_LE + presupuestos (igual que la tabla calculada del PBIX). Solo agrega.
INSERT OR IGNORE INTO core.dim_laboratorio
SELECT DISTINCT k FROM (
    SELECT etl.llave(laboratorio_unificado) AS k FROM raw.dim_le
    UNION ALL SELECT etl.llave(laboratorio) FROM ref.psto_pdv
    UNION ALL SELECT etl.llave(laboratorio) FROM ref.psto_vendedor
) WHERE k IS NOT NULL;
