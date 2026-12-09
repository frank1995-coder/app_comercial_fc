-- =====================================================================
-- etl: estado incremental, bitácora y configuración
-- =====================================================================

-- Marca de agua por tabla: última partición publicada con éxito.
CREATE TABLE IF NOT EXISTS etl.control_carga (
    tabla               VARCHAR PRIMARY KEY,
    ultima_particion    INTEGER,            -- YYYYMMDD (día) o YYYYMM (mes); NULL en cargas completas
    filas_ultima_carga  BIGINT,
    actualizado_en      TIMESTAMP NOT NULL
);

-- Una fila por partición procesada (auditoría y diagnóstico).
CREATE SEQUENCE IF NOT EXISTS etl.seq_bitacora START 1;
CREATE TABLE IF NOT EXISTS etl.bitacora (
    id            BIGINT PRIMARY KEY DEFAULT nextval('etl.seq_bitacora'),
    id_corrida    VARCHAR   NOT NULL,
    tabla         VARCHAR   NOT NULL,
    particion     VARCHAR   NOT NULL,       -- 'COMPLETA', '20251203', '202512'
    filas         BIGINT,
    lotes         INTEGER,
    estado        VARCHAR   NOT NULL,       -- OK | ERROR
    mensaje       VARCHAR,
    inicio        TIMESTAMP NOT NULL,
    fin           TIMESTAMP
);

-- Usuarios de auditoría: en el PBIX estaban repetidos en 5 consultas M.
-- Aquí son datos: se agregan/quitan con un INSERT/DELETE, sin tocar código.
CREATE TABLE IF NOT EXISTS etl.cfg_usuario_auditoria (
    usuario_factura VARCHAR PRIMARY KEY
);
INSERT OR IGNORE INTO etl.cfg_usuario_auditoria VALUES
    ('ACRUZC'), ('AVERAA'), ('DTANDALLAL'), ('EBARZOLAC'), ('GPARADAV'),
    ('JBARENA'), ('JRODRIGUEZM'), ('JVINANC'), ('LCERCADOV'), ('LCHIQUINL'),
    ('MRIZOM'), ('MVALENCIAR'), ('ECALDERONM'), ('PDAINV'), ('FACTAUDI'),
    ('EMOREIRAM'), ('VVELAP'), ('CBAJANAM'), ('CMACHADOD'), ('JMORENOV'),
    ('JRUIZM');

-- Normalización de usuario usada en todo el modelo (en el PBIX se repetía en cada query):
-- COALESCE(NULLIF(UPPER(LTRIM(RTRIM(usuario_factura))), ''), '(SIN USUARIO)')
CREATE OR REPLACE MACRO etl.normalizar_usuario(u) AS
    coalesce(nullif(upper(trim(u)), ''), '(SIN USUARIO)');

-- periodo YYYYMMDD -> DATE
CREATE OR REPLACE MACRO etl.periodo_a_fecha(p) AS
    make_date(CAST(p // 10000 AS INTEGER), CAST(p // 100 % 100 AS INTEGER), CAST(p % 100 AS INTEGER));

-- Llave de texto normalizada (las relaciones del PBIX no distinguen mayúsculas
-- ni espacios; las FK de DuckDB sí, por eso se normaliza antes de relacionar).
CREATE OR REPLACE MACRO etl.llave(t) AS nullif(upper(trim(t)), '');

-- Archivos de SharePoint cargados: si el eTag no cambió, no se vuelve a descargar.
CREATE TABLE IF NOT EXISTS etl.control_archivo (
    archivo        VARCHAR PRIMARY KEY,
    item_id        VARCHAR,
    etag           VARCHAR,
    modificado     VARCHAR,       -- lastModifiedDateTime de SharePoint
    filas          BIGINT,
    actualizado_en TIMESTAMP NOT NULL
);
