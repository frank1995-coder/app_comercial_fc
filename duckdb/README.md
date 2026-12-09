# Almacén DuckDB + ETL (GESTION PRESUPUESTO)

Réplica local del modelo Power BI **GESTION PRESUPUESTO** para la app Streamlit.
Base: `duckdb/farmcorp.duckdb` (configurable con `DUCKDB_PATH` en `.env`).

## Capas de la base

| Esquema | Qué tiene | Quién lo llena |
|---|---|---|
| `raw`  | Copia fiel de SQL Server (solo columnas usadas, sin reglas de negocio) | ETL SQL Server |
| `ref`  | Excel de SharePoint ya normalizados (presupuestos, días descuento, guía) | ETL SharePoint (siguiente fase) |
| `core` | **Las tablas del Power BI** (dim_*, fact_*, psto, ...) con **PK y FK** como en PostgreSQL. Es lo que lee la app | Transformaciones SQL desde raw/ref |
| `etl`  | Marcas de agua, bitácora y usuarios de auditoría | ETL |

Correspondencia con el PBIX: `FACT_PRODUCTO` → `core.fact_producto`, `FACT_TICKET_DESCT` → `core.fact_ticket_desct`, etc.
Las columnas usan snake_case (`AnioMes` → `anio_mes`, `Ticket Mes` → `ticket_mes`).
No se replican `01. Medidas`, `Referencia Geogràfica`, `Variante Medida` ni `Tabla_Metricas`: son medidas o selectores del reporte.

### Relaciones (PK / FK)

`core` es un modelo estrella con las mismas relaciones del PBIX declaradas como restricciones
(35 FK). Verlas: `run_etl.py relaciones`  o  `SELECT * FROM etl.relaciones`.

- Un hecho no puede tener una llave que no exista en su dimensión (DuckDB lo rechaza).
- Huérfanos del origen → miembro desconocido: `id_bodega = -1`, `id_producto = -1`, `'(SIN PDV)'`.
- Las dimensiones no se borran: upsert + `activo = false` cuando dejan de venir del origen.
- `dim_pdv` resuelve la relación muchos-a-muchos PSTO ↔ DIM_BODEGA del PBIX (por `empresa_general`).
- `dim_desct` tiene un registro por día (categoría NULL si no hay descuento) para poder relacionarse por FK.
- `fact_producto.campo_clave` es NULL cuando el producto no es LE ese mes.
- Llaves de texto normalizadas (mayúsculas, sin espacios): Power BI no distingue mayúsculas en las relaciones, DuckDB sí.
- DuckDB no permite agregar FK con ALTER TABLE: si cambia una relación, `init --recrear-core` y luego `refrescar`.

Los tickets (`fact_ticket*`, `ticket_mes`) se calculan **en DuckDB** a partir de la cabecera y el detalle,
en lugar de lanzar cinco consultas agregadas distintas contra SQL Server como hacía el PBIX.

## Cómo carga (incremental)

- **Dimensiones**: snapshot completo en cada corrida.
- **Hechos diarios** (`fact_venta_cabecera`, `fact_venta_detalle`): una partición por día.
- **Hechos mensuales** (`fact_pdv_mes`, `fact_acumulado_usuario`): una partición por mes.
- Cada partición se lee en **lotes de 50.000 filas con 3 s de pausa** entre lotes y entre consultas.
- Los lotes se acumulan en un staging temporal; al terminar la partición se **publica en una sola transacción**
  (borrar partición + insertar + mover la marca de agua). Si algo falla, el destino queda intacto.
- Cada corrida vuelve a cargar los últimos `ETL_REPROCESO_DIAS` días y `ETL_REPROCESO_MESES` meses (ajustes tardíos).
- Si una partición falla tras los reintentos, esa tabla se detiene ahí (sin huecos); la siguiente corrida retoma.
- Al final se refresca `core` solo para los meses afectados.

## SharePoint

Los Excel se descargan a mano desde SharePoint a `SHAREPOINT_DIR` (por defecto `data/sharepoint/`)
y `run_etl.py sharepoint` los carga. Se recarga un archivo solo si cambió su fecha de modificación o su tamaño.

Plan: cuando TI cree estas tablas en SQL Server, pasan a ser consultas más del ETL de SQL Server
y se llenan las mismas tablas `ref`; `core` y la app no cambian.

Archivos de `ICM_Farmcorp / Bases BI` que se cargan (`etl/sharepoint.py`):

| Archivo | Tablas del Excel | → ref | → core |
|---|---|---|---|
| BUDGETS PUNTO_VENTA.xlsx | BUD_VENTA, BUD_UTILIDAD, BUD_LE_PDV, BUD_LMED_PDV, BUD_DESCTZ_PDV, BUD_DESCTZ_PDV8 | psto_pdv | psto |
| BUDGETS AUXILIARES.xlsx | BUDGET_VOLUMEN_UTILIDAD_AUX, BUDGET_LE_AUX, BUDGETS_LUNES_MEDICINA_AUX, BUDGET­_DESCUENTAZO_AUX, BUDGET­_DESCUENTAZO_AUX2 | psto_vendedor | psto_vendedor |
| BASE_ID_FECHA.xlsx | DIM_FECHA_DESCT | fecha_descuento | dim_desct, fact_ticket_desct |
| PLANTILLA_GUIA COMERCIAL.xlsx | GUIA_COMERCIAL | guia_comercial | guia_comercial |

- Cada tabla ref se reemplaza en una transacción (no duplica). Si cambió algo, se recalculan las
  dimensiones y las tablas de core que dependen de ese archivo.
- Columnas faltantes o tablas renombradas en el Excel → error claro con las columnas que sí encontró.

## Comandos

```powershell
.venv\Scripts\python duckdb\run_etl.py init                     # crea la base y las tablas
.venv\Scripts\python duckdb\run_etl.py validar                  # compila las consultas en SQL Server (no trae datos)
.venv\Scripts\python duckdb\run_etl.py cargar                   # corrida incremental
.venv\Scripts\python duckdb\run_etl.py cargar --tablas dim_bodega dim_producto
.venv\Scripts\python duckdb\run_etl.py cargar --tablas fact_venta_detalle --desde 20251101
.venv\Scripts\python duckdb\run_etl.py sharepoint               # carga los Excel de data/sharepoint
.venv\Scripts\python duckdb\run_etl.py refrescar                # recalcula core sin extraer
.venv\Scripts\python duckdb\run_etl.py estado                   # marcas de agua y última corrida
.venv\Scripts\python duckdb\run_etl.py relaciones               # PK/FK del modelo core
.venv\Scripts\python duckdb\run_etl.py init --recrear-core       # aplicar cambios de PK/FK (luego: refrescar)
.venv\Scripts\python -m pytest duckdb\tests                     # pruebas
```

## Variables de `.env`

| Variable | Defecto | |
|---|---|---|
| `DUCKDB_PATH` | `duckdb/farmcorp.duckdb` | Ruta de la base |
| `ETL_PERIODO_INICIAL` | `20250101` | Desde cuándo se carga el histórico |
| `ETL_TAMANO_LOTE` | `50000` | Filas por lote |
| `ETL_PAUSA_SEGUNDOS` | `3` | Pausa entre lotes / consultas |
| `ETL_REPROCESO_DIAS` | `7` | Días que se recargan en tablas diarias |
| `ETL_REPROCESO_MESES` | `1` | Meses anteriores que se recargan en tablas mensuales |
| `ETL_REINTENTOS` | `3` | Intentos por partición |
| `DB_PORT` | `1433` | Puerto de SQL Server (conexión con python-tds, sin driver ODBC) |
| `DB_USER2` / `DB_PASSWORD2` | (las principales) | Credenciales de DwFarmCorpHR |
| `SHAREPOINT_DIR` | `data/sharepoint` | Carpeta con los 4 Excel descargados |

## Estructura

El ETL es un proceso aparte de la app: escribe en DuckDB y la app (src/, hexagonal) solo lee `core`.

```
duckdb/
  run_etl.py            línea de comandos
  etl/
    config.py           variables de .env
    catalogo.py         qué tablas se cargan y con qué estrategia
    particiones.py      modelo (Tabla, Particion) y cálculo de particiones pendientes
    sqlserver.py        extracción por lotes con python-tds (sin driver ODBC)
    sharepoint.py       lectura de los Excel y transformaciones (PSTO, PSTO_VENDEDOR, DIM_DESCT, GUÍA)
    almacen.py          DuckDB: esquema, staging, publicación transaccional, refresco de core, bitácora
    pipeline.py         Regulador (pausas), SincronizarTabla, EjecutarEtl
    sql/esquema/        DDL de raw, ref, core y etl
    sql/consultas/      una consulta de SQL Server por tabla
    sql/transformaciones/  raw/ref -> core
  tests/                pruebas (dobles en memoria + DuckDB real)
  farmcorp.duckdb       la base
  logs/
```

Agregar una tabla: `sql/consultas/<nombre>.sql` + DDL en `sql/esquema/03_raw.sql` + una línea en `etl/catalogo.py`.
