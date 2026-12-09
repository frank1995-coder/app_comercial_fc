-- =====================================================================
-- Capas del almacén analítico (DuckDB)
--   raw  : copia fiel de SQL Server (sin reglas de negocio). La llena el ETL.
--   ref  : bases de SharePoint (Excel) ya normalizadas. La llena el ETL de SharePoint.
--   core : las tablas del modelo Power BI GESTION PRESUPUESTO. Se derivan de raw/ref.
--   etl  : control, bitácora y configuración del ETL.
-- Todo el DDL es idempotente (IF NOT EXISTS / OR REPLACE en vistas).
-- =====================================================================
CREATE SCHEMA IF NOT EXISTS raw;
CREATE SCHEMA IF NOT EXISTS ref;
CREATE SCHEMA IF NOT EXISTS core;
CREATE SCHEMA IF NOT EXISTS etl;
