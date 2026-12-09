-- core.dim_usuario: todos los usuarios que aparecen en ventas, tickets o presupuestos
-- (así ningún hecho queda huérfano) + login y puesto de RRHH. Upsert.
INSERT INTO core.dim_usuario
WITH usuarios AS (
    SELECT DISTINCT etl.normalizar_usuario(usuario_factura) AS usuario_factura FROM raw.fact_acumulado_usuario
    UNION SELECT DISTINCT etl.normalizar_usuario(usuario_factura) FROM raw.fact_venta_cabecera
    UNION SELECT DISTINCT etl.normalizar_usuario(usuario_factura) FROM raw.fact_venta_detalle
    UNION SELECT DISTINCT etl.normalizar_usuario(usuario_factura) FROM ref.psto_vendedor
),
u AS (
    SELECT upper(trim(login)) AS login, nombre, id_usuario, trim(numero_identificacion) AS numero_identificacion
    FROM raw.dim_usuario
    WHERE login IS NOT NULL
    QUALIFY row_number() OVER (PARTITION BY upper(trim(login)) ORDER BY id_usuario) = 1
),
p AS (
    SELECT trim(documento_identidad) AS documento_identidad, id_persona, puesto
    FROM raw.dim_persona
    WHERE documento_identidad IS NOT NULL
    QUALIFY row_number() OVER (PARTITION BY trim(documento_identidad) ORDER BY id_persona) = 1
)
SELECT
    x.usuario_factura,
    CASE WHEN a.usuario_factura IS NULL THEN 'Operativo' ELSE 'Auditoría' END,
    u.nombre, u.login, u.id_usuario, u.numero_identificacion, p.id_persona, p.puesto
FROM usuarios AS x
LEFT JOIN etl.cfg_usuario_auditoria AS a ON a.usuario_factura = x.usuario_factura
LEFT JOIN u ON u.login = x.usuario_factura
LEFT JOIN p ON p.documento_identidad = u.numero_identificacion
ON CONFLICT (usuario_factura) DO UPDATE SET
    tipo_usuario = excluded.tipo_usuario, nombre = excluded.nombre, login = excluded.login,
    id_usuario = excluded.id_usuario, numero_identificacion = excluded.numero_identificacion,
    id_persona = excluded.id_persona, puesto = excluded.puesto;
