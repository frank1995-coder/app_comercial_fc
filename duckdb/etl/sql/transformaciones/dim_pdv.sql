-- core.dim_pdv: todos los empresa_general (bodegas + presupuestos). Solo agrega.
INSERT OR IGNORE INTO core.dim_pdv (empresa_general)
SELECT DISTINCT k FROM (
    SELECT etl.llave(empresa_general) AS k FROM raw.dim_bodega
    UNION ALL SELECT etl.llave(empresa_general) FROM ref.psto_pdv
    UNION ALL SELECT etl.llave(empresa_general) FROM ref.psto_vendedor
) WHERE k IS NOT NULL;

UPDATE core.dim_pdv AS p
SET tiene_bodega = p.empresa_general IN (SELECT etl.llave(empresa_general) FROM raw.dim_bodega);
