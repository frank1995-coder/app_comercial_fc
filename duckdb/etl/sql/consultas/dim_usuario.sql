-- raw.dim_usuario  (carga completa)
SELECT
    CAST(id_usuario AS bigint) AS id_usuario,
    login,
    nombre,
    CAST(numero_identificacion AS varchar(30)) AS numero_identificacion
FROM dbo.DIM_USUARIO
