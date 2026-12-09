-- core.dim_le: upsert, una fila por campo_clave (Table.Distinct del PBIX).
-- laboratorio_unificado es FK -> dim_laboratorio: se fija al insertar y no se
-- actualiza (límite de DuckDB). Si un laboratorio se renombra en el origen:
--   run_etl.py init --recrear-core  y  run_etl.py refrescar
INSERT INTO core.dim_le
SELECT campo_clave, id_laboratorio, categoria, id_producto, periodo_inicio, periodo_fin,
       etl.llave(laboratorio_unificado)
FROM raw.dim_le
WHERE campo_clave IS NOT NULL
QUALIFY row_number() OVER (PARTITION BY campo_clave ORDER BY id_laboratorio) = 1
ON CONFLICT (campo_clave) DO UPDATE SET
    id_laboratorio = excluded.id_laboratorio, categoria = excluded.categoria,
    id_producto = excluded.id_producto, periodo_inicio = excluded.periodo_inicio,
    periodo_fin = excluded.periodo_fin;
