-- raw.dim_le  (carga completa)
SELECT
    CAST(id_laboratorio AS bigint)               AS id_laboratorio,
    categoria,
    CAST(id_producto AS bigint)                  AS id_producto,
    TRY_CONVERT(bigint, periodo_inicio)          AS periodo_inicio,
    TRY_CONVERT(bigint, periodo_fin)             AS periodo_fin,
    CAST(campo_clave AS bigint)                  AS campo_clave,
    laboratorio_unificado
FROM dbo.DIM_LE
