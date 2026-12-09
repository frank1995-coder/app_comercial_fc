-- raw.dim_producto  (carga completa)
-- En el PBIX: navegación DIM_LINEA(id_linea1) / DIM_LINEA(id_linea2).
-- VERIFICAR el nombre de la PK de DIM_LINEA (se asume id_linea) con: python duckdb\run_etl.py validar
SELECT
    CAST(P.id_producto AS bigint) AS id_producto,
    P.nombre,
    P.generico,
    P.tipo_producto,
    P.aplica_iva,
    L1.nombre AS linea_1,
    L2.nombre AS linea_2
FROM dbo.DIM_PRODUCTO AS P
LEFT JOIN dbo.DIM_LINEA AS L1 ON L1.id_linea = P.id_linea1
LEFT JOIN dbo.DIM_LINEA AS L2 ON L2.id_linea = P.id_linea2
