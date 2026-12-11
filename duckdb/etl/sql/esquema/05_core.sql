-- =====================================================================
-- core: modelo estrella del Power BI GESTION PRESUPUESTO, con PK y FK.
--
-- Mismas relaciones que el PBIX, declaradas como restricciones:
--   * un hecho no puede tener una llave que no exista en su dimensión;
--   * las dimensiones no se borran: se actualizan (upsert) y se marcan activo=false.
-- Huérfanos: van al miembro "desconocido" (-1 / '(SIN PDV)') en vez de perderse.
-- Una FK nula no se valida (ej. laboratorio vacío en presupuestos que no son LE).
-- Límite de DuckDB: en una dimensión ya referenciada por hechos no se puede
-- actualizar una columna que a su vez es FK (la trata como borrar+insertar).
-- Por eso las dimensiones referenciadas solo tienen FK donde el valor no cambia.
--
-- DuckDB no permite ALTER TABLE ... ADD FOREIGN KEY: si cambia una relación,
-- se recrea core con  run_etl.py init --recrear-core  y se reconstruye desde raw.
-- Orden: primero dimensiones (padres), luego hechos (hijos).
-- =====================================================================

-- ---------------------------------------------------------------------
-- DIMENSIONES
-- ---------------------------------------------------------------------

-- DIM_TIEMPO (2024-01-01 .. 2030-12-31)
CREATE TABLE IF NOT EXISTS core.dim_tiempo (
    fecha             DATE PRIMARY KEY,
    fecha_id          INTEGER NOT NULL UNIQUE,      -- YYYYMMDD
    periodo           INTEGER NOT NULL,             -- YYYYMM
    anio_mes_txt      VARCHAR,
    anio              INTEGER,
    numero_trimestre  INTEGER,
    trimestre         VARCHAR,
    anio_trimestre    VARCHAR,
    numero_mes        INTEGER,
    mes               VARCHAR,
    mes_corto         VARCHAR,
    anio_mes_texto    VARCHAR,
    dia_max           INTEGER,
    semana_anio       INTEGER,
    anio_semana       INTEGER,
    dia               INTEGER,
    numero_dia_semana INTEGER,                      -- 1 = lunes
    dia_semana        VARCHAR,
    dia_semana_corto  VARCHAR,
    dia_anio          INTEGER,
    es_fin_de_semana  VARCHAR,
    inicio_de_mes     DATE,
    fin_de_mes        DATE,
    inicio_de_anio    DATE,
    fin_de_anio       DATE
);

INSERT OR IGNORE INTO core.dim_tiempo
WITH d AS (
    SELECT CAST(x AS DATE) AS fecha
    FROM range(DATE '2024-01-01', DATE '2031-01-01', INTERVAL 1 DAY) t(x)
),
n AS (
    SELECT ['ENERO','FEBRERO','MARZO','ABRIL','MAYO','JUNIO','JULIO','AGOSTO',
            'SEPTIEMBRE','OCTUBRE','NOVIEMBRE','DICIEMBRE'] AS meses,
           ['LUNES','MARTES','MIÉRCOLES','JUEVES','VIERNES','SÁBADO','DOMINGO'] AS dias
)
SELECT
    fecha,
    CAST(strftime(fecha, '%Y%m%d') AS INTEGER),
    year(fecha) * 100 + month(fecha),
    strftime(fecha, '%Y-%m'),
    year(fecha),
    quarter(fecha),
    'T' || quarter(fecha),
    year(fecha) || '-T' || quarter(fecha),
    month(fecha),
    n.meses[month(fecha)],
    left(n.meses[month(fecha)], 3),
    left(n.meses[month(fecha)], 3) || '-' || year(fecha),
    day(last_day(fecha)),
    weekofyear(fecha),                               -- WEEKNUM(fecha, 21) = semana ISO
    year(fecha) * 100 + weekofyear(fecha),
    day(fecha),
    isodow(fecha),
    n.dias[isodow(fecha)],
    left(n.dias[isodow(fecha)], 3),
    dayofyear(fecha),
    CASE WHEN isodow(fecha) >= 6 THEN 'SÍ' ELSE 'NO' END,
    date_trunc('month', fecha)::DATE,
    last_day(fecha),
    make_date(year(fecha), 1, 1),
    make_date(year(fecha), 12, 31)
FROM d, n;

-- DIM_DESCT: un registro por DÍA (no solo los días de descuento) para que
-- fact_venta_detalle.periodo y fact_ticket_desct.fecha puedan tener FK.
-- tipo/categoria quedan NULL los días sin descuento (mismo efecto de filtro del PBIX).
CREATE TABLE IF NOT EXISTS core.dim_desct (
    fecha     DATE    PRIMARY KEY REFERENCES core.dim_tiempo (fecha),
    periodo   INTEGER NOT NULL UNIQUE,              -- YYYYMMDD
    tipo      VARCHAR,
    categoria VARCHAR                               -- NORMAL | FLASH | NULL
);
INSERT OR IGNORE INTO core.dim_desct (fecha, periodo)
SELECT fecha, fecha_id FROM core.dim_tiempo;

-- PDV de negocio (empresa_general). En el PBIX, PSTO/PSTO_VENDEDOR se unían a
-- DIM_BODEGA por empresa_general en una relación muchos-a-muchos. Esta tabla
-- es el lado "uno" que la resuelve: los presupuestos tienen FK aquí y
-- dim_bodega se une por empresa_general (sin FK: una bodega puede cambiar de PDV).
CREATE TABLE IF NOT EXISTS core.dim_pdv (
    empresa_general VARCHAR PRIMARY KEY,
    tiene_bodega    BOOLEAN NOT NULL DEFAULT false
);
INSERT OR IGNORE INTO core.dim_pdv VALUES ('(SIN PDV)', false);

CREATE TABLE IF NOT EXISTS core.dim_bodega (
    id_bodega        BIGINT  PRIMARY KEY,
    codigo           VARCHAR,
    nombre           VARCHAR,
    zona_comercial   VARCHAR,
    empresa_general  VARCHAR NOT NULL,                 -- -> core.dim_pdv (join)
    region           VARCHAR,
    provincia        VARCHAR,
    canton           VARCHAR,
    supervisor_venta VARCHAR,
    activo           BOOLEAN NOT NULL DEFAULT true,
    latitud          DOUBLE,                           -- de ref.coordenadas_bodega
    longitud         DOUBLE
);
-- bases creadas antes de las coordenadas
ALTER TABLE core.dim_bodega ADD COLUMN IF NOT EXISTS latitud DOUBLE;
ALTER TABLE core.dim_bodega ADD COLUMN IF NOT EXISTS longitud DOUBLE;
INSERT OR IGNORE INTO core.dim_bodega (id_bodega, codigo, nombre, empresa_general, activo)
VALUES (-1, '-1', 'SIN BODEGA', '(SIN PDV)', false);

CREATE TABLE IF NOT EXISTS core.dim_producto (
    id_producto             BIGINT PRIMARY KEY,
    nombre                  VARCHAR,
    generico                VARCHAR,
    tipo_producto           VARCHAR,
    tipo_producto_des       VARCHAR,
    clasificacion_productos VARCHAR,
    linea_1                 VARCHAR,
    linea_2                 VARCHAR,
    producto_pareto         VARCHAR,
    activo                  BOOLEAN NOT NULL DEFAULT true
);
INSERT OR IGNORE INTO core.dim_producto (id_producto, nombre, tipo_producto_des, clasificacion_productos, producto_pareto, activo)
VALUES (-1, 'SIN PRODUCTO', 'Otros', 'Otros', 'SIN PRODUCTO | -1', false);

CREATE TABLE IF NOT EXISTS core.dim_laboratorio (
    laboratorio_unificado VARCHAR PRIMARY KEY
);

CREATE TABLE IF NOT EXISTS core.dim_le (
    campo_clave           BIGINT PRIMARY KEY,       -- id_producto * 1000000 + YYYYMM
    id_laboratorio        BIGINT,
    categoria             VARCHAR,
    id_producto           BIGINT,
    periodo_inicio        BIGINT,
    periodo_fin           BIGINT,
    laboratorio_unificado VARCHAR REFERENCES core.dim_laboratorio (laboratorio_unificado)
);

CREATE TABLE IF NOT EXISTS core.dim_usuario (
    usuario_factura       VARCHAR PRIMARY KEY,
    tipo_usuario          VARCHAR,
    nombre                VARCHAR,
    login                 VARCHAR,
    id_usuario            BIGINT,
    numero_identificacion VARCHAR,
    id_persona            BIGINT,
    puesto                VARCHAR
);
INSERT OR IGNORE INTO core.dim_usuario (usuario_factura, tipo_usuario) VALUES ('(SIN USUARIO)', 'Operativo');


-- ---------------------------------------------------------------------
-- HECHOS (se refrescan por mes afectado)
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS core.fact_pdv_mes (
    periodo                  INTEGER NOT NULL,
    id_bodega                BIGINT  NOT NULL REFERENCES core.dim_bodega (id_bodega),
    fecha                    DATE    REFERENCES core.dim_tiempo (fecha),
    venta_comercial          DOUBLE,
    utilidad_bruta_comercial DOUBLE,
    anio_mes                 INTEGER NOT NULL,
    ticket_mes               BIGINT
);

CREATE TABLE IF NOT EXISTS core.fact_producto (
    anio_mes            INTEGER NOT NULL,
    fecha_mes           DATE    NOT NULL REFERENCES core.dim_tiempo (fecha),
    id_bodega           BIGINT  NOT NULL REFERENCES core.dim_bodega (id_bodega),
    id_producto         BIGINT  NOT NULL REFERENCES core.dim_producto (id_producto),
    usuario_factura     VARCHAR NOT NULL REFERENCES core.dim_usuario (usuario_factura),
    venta_neta          DOUBLE,
    utilidad_bruta_neta DOUBLE,
    cantidad_vendida    DOUBLE,
    descuento_neto      DOUBLE,
    descuento_venta     DOUBLE,
    -- Relación con DIM_LE: NULL cuando el producto no es LE ese mes
    -- (en el PBIX simplemente no encontraba pareja).
    campo_clave         BIGINT  REFERENCES core.dim_le (campo_clave)
);

CREATE TABLE IF NOT EXISTS core.fact_ticket (
    anio_mes        INTEGER NOT NULL,
    fecha_mes       DATE    NOT NULL REFERENCES core.dim_tiempo (fecha),
    id_bodega       BIGINT  NOT NULL REFERENCES core.dim_bodega (id_bodega),
    usuario_factura VARCHAR NOT NULL REFERENCES core.dim_usuario (usuario_factura),
    ticket_mes      BIGINT  NOT NULL
);

CREATE TABLE IF NOT EXISTS core.fact_ticket_le (
    anio_mes        INTEGER NOT NULL,
    fecha_mes       DATE    NOT NULL REFERENCES core.dim_tiempo (fecha),
    id_bodega       BIGINT  NOT NULL REFERENCES core.dim_bodega (id_bodega),
    usuario_factura VARCHAR NOT NULL REFERENCES core.dim_usuario (usuario_factura),
    venta_neta_le   DOUBLE,
    tickets_le      BIGINT  NOT NULL
);

CREATE TABLE IF NOT EXISTS core.fact_ticket_lm (
    anio_mes        INTEGER NOT NULL,
    fecha_mes       DATE    NOT NULL REFERENCES core.dim_tiempo (fecha),
    id_bodega       BIGINT  NOT NULL REFERENCES core.dim_bodega (id_bodega),
    usuario_factura VARCHAR NOT NULL REFERENCES core.dim_usuario (usuario_factura),
    venta_neta_lm   DOUBLE,
    tickets_lm      BIGINT  NOT NULL
);

-- Tickets de los días con descuento (días de DIM_DESCT con categoría).
CREATE TABLE IF NOT EXISTS core.fact_ticket_desct (
    periodo           INTEGER NOT NULL,
    fecha             DATE    NOT NULL REFERENCES core.dim_tiempo (fecha),
    anio_mes          INTEGER NOT NULL,
    id_bodega         BIGINT  NOT NULL REFERENCES core.dim_bodega (id_bodega),
    usuario_factura   VARCHAR NOT NULL REFERENCES core.dim_usuario (usuario_factura),
    tickets_descuento BIGINT  NOT NULL,
    fecha_mes         DATE    NOT NULL,
    tipo              VARCHAR,
    categoria         VARCHAR,
    -- en el PBIX esta relación iba por FechaMes (error); aquí va por el día
    FOREIGN KEY (fecha) REFERENCES core.dim_desct (fecha)
);

-- Nivel línea de factura (DirectQuery en el PBIX), sin usuarios de auditoría.
CREATE TABLE IF NOT EXISTS core.fact_venta_detalle (
    fecha              DATE    REFERENCES core.dim_tiempo (fecha),
    periodo            INTEGER NOT NULL REFERENCES core.dim_desct (periodo),
    id_bodega          BIGINT  NOT NULL REFERENCES core.dim_bodega (id_bodega),
    id_producto        BIGINT  NOT NULL REFERENCES core.dim_producto (id_producto),
    id_venta_cab       BIGINT  NOT NULL,
    usuario_factura    VARCHAR NOT NULL REFERENCES core.dim_usuario (usuario_factura),
    subtotal           DOUBLE,
    devolucion         DOUBLE,
    costo_venta        DOUBLE,
    costo_devolucion   DOUBLE,
    valor_recuperar    DOUBLE,
    costo_bonificacion DOUBLE,
    cantidad_vendida   DOUBLE
);

-- ---------- SharePoint (se reconstruyen completas desde ref) ----------
CREATE TABLE IF NOT EXISTS core.psto (
    fecha_mes        DATE    NOT NULL REFERENCES core.dim_tiempo (fecha),
    anio             INTEGER NOT NULL,
    mes              INTEGER NOT NULL,
    mes_nombre       VARCHAR NOT NULL,
    empresa_general  VARCHAR NOT NULL REFERENCES core.dim_pdv (empresa_general),
    tipo_presupuesto VARCHAR NOT NULL,
    presupuesto      DOUBLE  NOT NULL,
    laboratorio      VARCHAR REFERENCES core.dim_laboratorio (laboratorio_unificado)
);

CREATE TABLE IF NOT EXISTS core.psto_vendedor (
    usuario_factura  VARCHAR NOT NULL REFERENCES core.dim_usuario (usuario_factura),
    empresa_general  VARCHAR NOT NULL REFERENCES core.dim_pdv (empresa_general),
    anio             INTEGER NOT NULL,
    status           VARCHAR,
    mes              INTEGER NOT NULL,
    tipo_presupuesto VARCHAR NOT NULL,
    mes_nombre       VARCHAR NOT NULL,
    fecha_mes        DATE    NOT NULL REFERENCES core.dim_tiempo (fecha),
    laboratorio      VARCHAR REFERENCES core.dim_laboratorio (laboratorio_unificado),
    presupuesto      DOUBLE  NOT NULL
);

CREATE TABLE IF NOT EXISTS core.guia_comercial (
    codigo             VARCHAR,
    descripcion        VARCHAR,
    fracc              DOUBLE,
    marca              VARCHAR,
    laboratorio        VARCHAR,
    mecanica           VARCHAR,
    cantidad_a_comprar DOUBLE,
    unidad_fraccion    VARCHAR,
    asume_proveedor    DOUBLE,
    asume_fc           DOUBLE,
    pct_dscto_total    DOUBLE,
    inicio             DATE,
    fin                DATE,
    pvp_anterior_iva   DOUBLE,
    valor_dscto        DOUBLE,
    pvp_promo_iva      DOUBLE,
    cantidad_comprar   DOUBLE,
    utilidad           DOUBLE,
    margen_bruto       DOUBLE,
    legal              VARCHAR,
    campania           VARCHAR,
    tipo_promocion     VARCHAR,
    fecha_guia         DATE REFERENCES core.dim_tiempo (fecha),
    dia_promo          VARCHAR
);

-- ---------------------------------------------------------------------
-- Catálogo de relaciones (documentación consultable, igual que la vista
-- de modelo del PBIX):  SELECT * FROM etl.relaciones;
-- ---------------------------------------------------------------------
CREATE OR REPLACE VIEW etl.relaciones AS
SELECT
    table_name                                       AS tabla_hija,
    constraint_column_names                          AS columnas,
    referenced_table                                 AS tabla_padre,
    referenced_column_names                          AS columnas_padre
FROM duckdb_constraints()
WHERE schema_name = 'core' AND constraint_type = 'FOREIGN KEY'
ORDER BY tabla_hija, tabla_padre;
