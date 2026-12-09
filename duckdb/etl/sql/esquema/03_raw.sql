-- =====================================================================
-- raw: espejo de SQL Server (datamart.farmcorp.com.ec)
-- Solo las columnas que usa el modelo GESTION PRESUPUESTO.
-- Sin filtros de negocio (los usuarios de auditoría se excluyen en core).
-- _cargado_en: momento en que el ETL escribió la fila.
-- =====================================================================

-- ---------- Dimensiones (carga completa) ------------------------------
CREATE TABLE IF NOT EXISTS raw.dim_bodega (            -- DwFarmCorp.dbo.DIM_BODEGA
    id_bodega        BIGINT PRIMARY KEY,
    codigo           VARCHAR,
    nombre           VARCHAR,
    zona_comercial   VARCHAR,
    empresa_general  VARCHAR,
    region           VARCHAR,
    provincia        VARCHAR,
    canton           VARCHAR,
    supervisor_venta VARCHAR,
    _cargado_en      TIMESTAMP DEFAULT current_timestamp
);

CREATE TABLE IF NOT EXISTS raw.dim_producto (          -- dbo.DIM_PRODUCTO + dbo.DIM_LINEA
    id_producto   BIGINT PRIMARY KEY,
    nombre        VARCHAR,
    generico      VARCHAR,
    tipo_producto VARCHAR,
    aplica_iva    VARCHAR,
    linea_1       VARCHAR,
    linea_2       VARCHAR,
    _cargado_en   TIMESTAMP DEFAULT current_timestamp
);

CREATE TABLE IF NOT EXISTS raw.dim_usuario (           -- dbo.DIM_USUARIO
    id_usuario            BIGINT,
    login                 VARCHAR,
    nombre                VARCHAR,
    numero_identificacion VARCHAR,
    _cargado_en           TIMESTAMP DEFAULT current_timestamp
);

CREATE TABLE IF NOT EXISTS raw.dim_persona (           -- DwFarmCorpHR.dbo.DIM_PERSONA + DIM_PUESTO
    id_persona          BIGINT,
    documento_identidad VARCHAR,
    puesto              VARCHAR,
    _cargado_en         TIMESTAMP DEFAULT current_timestamp
);

CREATE TABLE IF NOT EXISTS raw.dim_le (                -- dbo.DIM_LE
    id_laboratorio        BIGINT,
    categoria             VARCHAR,
    id_producto           BIGINT,
    periodo_inicio        BIGINT,
    periodo_fin           BIGINT,
    campo_clave           BIGINT,
    laboratorio_unificado VARCHAR,
    _cargado_en           TIMESTAMP DEFAULT current_timestamp
);

-- ---------- Hechos (carga incremental por partición) ------------------
-- Partición mensual: se reemplaza el mes completo.
CREATE TABLE IF NOT EXISTS raw.fact_pdv_mes (          -- dbo.FACT_PDV_MES
    periodo                  INTEGER NOT NULL,         -- YYYYMMDD
    id_bodega                BIGINT  NOT NULL,
    fecha                    DATE,
    venta_comercial          DOUBLE,
    utilidad_bruta_comercial DOUBLE,
    _cargado_en              TIMESTAMP DEFAULT current_timestamp
);

-- Partición mensual. Ya viene agregada al grano del PBIX
-- (mes, bodega, producto, usuario) para no traer millones de filas extra.
CREATE TABLE IF NOT EXISTS raw.fact_acumulado_usuario (  -- dbo.FACT_ACUMULADO_USUARIO
    anio_mes            INTEGER NOT NULL,              -- YYYYMM
    id_bodega           BIGINT  NOT NULL,
    id_producto         BIGINT  NOT NULL,
    usuario_factura     VARCHAR,                       -- tal cual viene del origen
    venta_neta          DOUBLE,
    utilidad_bruta_neta DOUBLE,
    cantidad_vendida    DOUBLE,
    descuento_neto      DOUBLE,
    descuento_venta     DOUBLE,
    _cargado_en         TIMESTAMP DEFAULT current_timestamp
);

-- Partición diaria.
CREATE TABLE IF NOT EXISTS raw.fact_venta_cabecera (   -- dbo.FACT_VENTA_CABECERA
    id_venta_cab    BIGINT  NOT NULL,
    periodo         INTEGER NOT NULL,                  -- YYYYMMDD
    id_bodega       BIGINT,
    usuario_factura VARCHAR,
    _cargado_en     TIMESTAMP DEFAULT current_timestamp
);

-- Partición diaria. Nivel línea de factura (en el PBIX era DirectQuery).
CREATE TABLE IF NOT EXISTS raw.fact_venta_detalle (    -- dbo.FACT_VENTA_DETALLE (+ usuario de la cabecera)
    periodo            INTEGER NOT NULL,               -- YYYYMMDD
    fecha              DATE,
    id_venta_cab       BIGINT  NOT NULL,
    id_bodega          BIGINT,
    id_producto        BIGINT,
    usuario_factura    VARCHAR,
    subtotal           DOUBLE,
    devolucion         DOUBLE,
    costo_venta        DOUBLE,
    costo_devolucion   DOUBLE,
    valor_recuperar    DOUBLE,
    costo_bonificacion DOUBLE,
    cantidad_vendida   DOUBLE,
    _cargado_en        TIMESTAMP DEFAULT current_timestamp
);
