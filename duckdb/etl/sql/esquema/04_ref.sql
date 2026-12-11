-- =====================================================================
-- ref: bases de SharePoint (ICM_Farmcorp / Bases BI), ya normalizadas.
-- Se crean vacías ahora; las llenará el ETL de SharePoint (siguiente fase).
-- Carga completa (reemplazo) en cada corrida: son Excel de cientos/miles de filas.
-- =====================================================================

-- Coordenadas de cada bodega (archivo data/coordenadas_bodega.txt, comando: run_etl.py coordenadas).
-- Se guardan aquí para que sobrevivan a 'init --recrear-core'; dim_bodega las toma de esta tabla.
CREATE TABLE IF NOT EXISTS ref.coordenadas_bodega (
    codigo      VARCHAR PRIMARY KEY,         -- DIM_BODEGA[codigo]
    latitud     DOUBLE,
    longitud    DOUBLE,
    _cargado_en TIMESTAMP DEFAULT current_timestamp
);

-- BUDGETS PUNTO_VENTA.xlsx: BUD_VENTA, BUD_UTILIDAD, BUD_LE_PDV, BUD_LMED_PDV,
-- BUD_DESCTZ_PDV, BUD_DESCTZ_PDV8  (unpivot de meses)
CREATE TABLE IF NOT EXISTS ref.psto_pdv (
    empresa_general  VARCHAR NOT NULL,
    laboratorio      VARCHAR,                -- solo tipo 'LE'
    fecha_mes        DATE    NOT NULL,
    anio             INTEGER NOT NULL,
    mes              INTEGER NOT NULL,
    mes_nombre       VARCHAR NOT NULL,
    tipo_presupuesto VARCHAR NOT NULL,       -- Venta | Utilidad Bruta | LE | LMED | Descuento | Flash
    presupuesto      DOUBLE  NOT NULL,
    _cargado_en      TIMESTAMP DEFAULT current_timestamp
);

-- BUDGETS AUXILIARES.xlsx: BUDGET_VOLUMEN_UTILIDAD_AUX, BUDGET_LE_AUX,
-- BUDGETS_LUNES_MEDICINA_AUX, BUDGET­_DESCUENTAZO_AUX, BUDGET­_DESCUENTAZO_AUX2
CREATE TABLE IF NOT EXISTS ref.psto_vendedor (
    usuario_factura  VARCHAR NOT NULL,
    empresa_general  VARCHAR,
    laboratorio      VARCHAR,                -- solo tipo 'LE'
    fecha_mes        DATE    NOT NULL,
    anio             INTEGER NOT NULL,
    mes              INTEGER NOT NULL,
    mes_nombre       VARCHAR NOT NULL,
    status           VARCHAR,
    tipo_presupuesto VARCHAR NOT NULL,       -- Volumen | Utilidad | LE | Lunes Medicina | Descuentazo | FLASH
    presupuesto      DOUBLE  NOT NULL,
    _cargado_en      TIMESTAMP DEFAULT current_timestamp
);

-- BASE_ID_FECHA.xlsx: DIM_FECHA_DESCT
CREATE TABLE IF NOT EXISTS ref.fecha_descuento (
    fecha       DATE    NOT NULL,
    tipo        VARCHAR,                     -- DESCT ...
    categoria   VARCHAR,                     -- NORMAL | FLASH
    _cargado_en TIMESTAMP DEFAULT current_timestamp
);

-- PLANTILLA_GUIA COMERCIAL.xlsx: GUIA_COMERCIAL
CREATE TABLE IF NOT EXISTS ref.guia_comercial (
    codigo              VARCHAR,             -- CÓDIGO
    descripcion         VARCHAR,             -- DESCRIPCIÓN
    fracc               DOUBLE,              -- FRACC
    marca               VARCHAR,             -- MARCA
    laboratorio         VARCHAR,             -- LABORATORIO
    mecanica            VARCHAR,             -- MECÁNICA
    cantidad_a_comprar  DOUBLE,              -- CANTIDAD A COMPRAR
    unidad_fraccion     VARCHAR,             -- UNIDAD / FRACCIÓN
    asume_proveedor     DOUBLE,              -- ASUME PROVEEDOR
    asume_fc            DOUBLE,              -- ASUME FC
    pct_dscto_total     DOUBLE,              -- % DSCTO TOTAL
    inicio              DATE,                -- INICIO
    fin                 DATE,                -- FIN
    pvp_anterior_iva    DOUBLE,              -- PVP ANTERIOR + IVA
    valor_dscto         DOUBLE,              -- $ DSCTO
    pvp_promo_iva       DOUBLE,              -- PVP PROMO + IVA
    cantidad_comprar    DOUBLE,              -- CANTIDAD COMPRAR
    utilidad            DOUBLE,              -- UTILIDAD
    margen_bruto        DOUBLE,              -- MARGEN BRUTO
    legal               VARCHAR,             -- LEGAL
    campania            VARCHAR,             -- CAMPAÑA
    tipo_promocion      VARCHAR,             -- TIPO PROMOCIÓN
    fecha_guia          DATE,                -- FECHA_GUIA
    dia_promo           VARCHAR,             -- DIA PROMO (derivada de LEGAL)
    _cargado_en         TIMESTAMP DEFAULT current_timestamp
);
