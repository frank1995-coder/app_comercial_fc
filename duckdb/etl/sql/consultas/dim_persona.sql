-- raw.dim_persona  (carga completa, base DwFarmCorpHR)
-- FK de puesto tomada del ETL anterior del proyecto: DIM_PERSONA.puesto -> DIM_PUESTO.id_puesto
SELECT
    CAST(PE.id_persona AS bigint)                 AS id_persona,
    CAST(PE.documento_identidad AS varchar(30))   AS documento_identidad,
    PU.nombre                                     AS puesto
FROM dbo.DIM_PERSONA AS PE
LEFT JOIN dbo.DIM_PUESTO AS PU ON PU.id_puesto = PE.puesto
