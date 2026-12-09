-- core.dim_desct: marca los días de descuento según el Excel (ref.fecha_descuento).
-- Si una fecha viene repetida en el Excel, gana la primera categoría en orden alfabético.
UPDATE core.dim_desct SET tipo = NULL, categoria = NULL WHERE categoria IS NOT NULL OR tipo IS NOT NULL;

UPDATE core.dim_desct AS d
SET tipo = r.tipo, categoria = r.categoria
FROM (
    SELECT fecha, tipo, upper(trim(categoria)) AS categoria
    FROM ref.fecha_descuento
    WHERE fecha IS NOT NULL
    QUALIFY row_number() OVER (PARTITION BY fecha ORDER BY categoria, tipo) = 1
) AS r
WHERE d.fecha = r.fecha;
