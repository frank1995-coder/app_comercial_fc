import pandas as pd
from sqlalchemy import create_engine, text, URL
import duckdb
import os
import json
import time
from dotenv import load_dotenv
from datetime import datetime

# ==========================================
# 1. CONFIGURACIÓN INICIAL
# ==========================================
load_dotenv()

USER = os.getenv("DB_USER")
PASSWORD = os.getenv("DB_PASSWORD")
SERVER = os.getenv("DB_SERVER")

RUTA_DUCKDB = r"C:\Users\franklin.canadas\OneDrive - FARMCORP S.A\Escritorio\DesarrolosBI\appComercial\ETL_DUCKDB\ventas_historico_farmcorp.duckdb"
RUTA_ESTADO = r"C:\Users\franklin.canadas\OneDrive - FARMCORP S.A\Escritorio\DesarrolosBI\appComercial\ETL_DUCKDB\estado_etl.json"

#  CONFIGURACIÓN DE BATCH PROCESSING
BATCH_SIZE = 10000  # Registros por lote (opcional, para control fino)
PAUSE_SECONDS = 3   # Segundos de pausa entre lotes

# ==========================================
# 2. FUNCIONES AUXILIARES
# ==========================================
def cargar_estado():
    if os.path.exists(RUTA_ESTADO):
        with open(RUTA_ESTADO, 'r') as f:
            return json.load(f).get("ultimo_anio_mes", 0)
    return 0

def guardar_estado(ultimo_anio_mes):
    with open(RUTA_ESTADO, 'w') as f:
        json.dump({
            "ultimo_anio_mes": ultimo_anio_mes,
            "ultima_ejecucion": datetime.now().isoformat()
        }, f, indent=2)

# ==========================================
# 3. OBTENER LISTA DE MESES A PROCESAR
# ==========================================
def obtener_meses_a_procesar(engine, watermark):
    """Obtiene la lista de meses que necesitan ser procesados."""
    query_meses = f"""
    SELECT DISTINCT CAST(periodo / 100 AS int) AS AnioMes
    FROM dbo.FACT_ACUMULADO_USUARIO
    WHERE periodo >= 20250101
      AND CAST(periodo / 100 AS int) > {watermark}
    ORDER BY AnioMes
    """
    with engine.connect() as conn:
        result = conn.execute(text(query_meses))
        return [row[0] for row in result]

# ==========================================
# 4. EXTRACCIÓN POR MES (BATCH)
# ==========================================
def extraer_datos_por_mes(engine, mes):
    """Extrae los datos de un mes específico."""
    query_extract = f"""
    SELECT
        CAST(F.periodo / 100 AS int)  AS AnioMes,
        DATEFROMPARTS(F.periodo / 10000, (F.periodo / 100) % 100, 1) AS FechaMes,
        CAST(F.id_bodega AS bigint)   AS id_bodega,
        CAST(F.id_producto AS bigint) AS id_producto,
        COALESCE(NULLIF(UPPER(LTRIM(RTRIM(F.usuario_factura))), ''), '(SIN USUARIO)') AS usuario_factura,
        SUM(F.venta_neta)          AS venta_neta,
        SUM(F.utilidad_bruta_neta) AS utilidad_bruta_neta,
        SUM(F.cantidad_vendida)    AS cantidad_vendida,
        SUM(F.descuento_neto)      AS descuento_neto,
        SUM(F.descuento_venta)     AS descuento_venta,
        CAST(F.id_producto AS bigint) * 1000000 + CAST(F.periodo / 100 AS int) AS campo_clave
    FROM dbo.FACT_ACUMULADO_USUARIO AS F
    INNER JOIN dbo.DIM_BODEGA AS B ON B.id_bodega = F.id_bodega
    WHERE CAST(F.periodo / 100 AS int) = {mes}
      AND COALESCE(NULLIF(UPPER(LTRIM(RTRIM(F.usuario_factura))), ''), '(SIN USUARIO)') NOT IN (
            'ACRUZC','AVERAA','DTANDALLAL','EBARZOLAC','GPARADAV','JBARENA','JRODRIGUEZM',
            'JVINANC','LCERCADOV','LCHIQUINL','MRIZOM','MVALENCIAR','ECALDERONM','PDAINV',
            'FACTAUDI','EMOREIRAM','VVELAP','CBAJANAM','CMACHADOD','JMORENOV','JRUIZM')
    GROUP BY
        CAST(F.periodo / 100 AS int),
        DATEFROMPARTS(F.periodo / 10000, (F.periodo / 100) % 100, 1),
        F.id_bodega,
        F.id_producto,
        COALESCE(NULLIF(UPPER(LTRIM(RTRIM(F.usuario_factura))), ''), '(SIN USUARIO)')
    """
    with engine.connect() as conn:
        return pd.read_sql(text(query_extract), conn)

# ==========================================
# 5. CARGA EN DUCKDB (MEJORADA)
# ==========================================
def cargar_en_duckdb(con, df_datos, es_primera_carga):
    """Carga los datos en DuckDB de forma segura."""
    if df_datos.empty:
        return 0
    
    if es_primera_carga:
        con.execute("CREATE TABLE fact_ventas_usuario AS SELECT * FROM df_datos")
    else:
        columnas = ", ".join(df_datos.columns)
        con.execute(f"INSERT INTO fact_ventas_usuario ({columnas}) SELECT {columnas} FROM df_datos")
    
    return len(df_datos)

# ==========================================
# 6. PIPELINE PRINCIPAL CON BATCH PROCESSING
# ==========================================
def ejecutar_etl():
    print("=" * 60)
    print(f" INICIANDO ETL INCREMENTAL CON BATCH PROCESSING")
    print(f" {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"  Configuración: Pausa de {PAUSE_SECONDS}s entre lotes")
    print("=" * 60)
    
    watermark = cargar_estado()
    print(f" Watermark actual: {watermark}")
    
    url_main = URL.create("mssql+pytds", username=USER, password=PASSWORD, host=SERVER, database="DwFarmCorp")
    engine_sqlserver = create_engine(url_main)
    
    # Obtener lista de meses a procesar
    print("\n Obteniendo lista de meses a procesar...")
    meses_a_procesar = obtener_meses_a_procesar(engine_sqlserver, watermark)
    
    if not meses_a_procesar:
        print(" No hay meses nuevos para procesar. ETL finalizado.")
        return
    
    print(f" Meses encontrados: {meses_a_procesar}")
    print(f" Total de lotes: {len(meses_a_procesar)}")
    
    con = None
    try:
        print(f"\n Conectando a DuckDB: {os.path.abspath(RUTA_DUCKDB)}")
        con = duckdb.connect(RUTA_DUCKDB)
        
        es_primera_carga = (watermark == 0)
        total_registros_procesados = 0
        
        # PROCESAR MES POR MES CON PAUSAS
        for i, mes in enumerate(meses_a_procesar, 1):
            print(f"\n{'─' * 60}")
            print(f" Lote {i}/{len(meses_a_procesar)}: Procesando mes {mes}")
            print(f"{'─' * 60}")
            
            # Extraer datos del mes
            print(f"   Extrayendo datos del mes {mes}...")
            df_mes = extraer_datos_por_mes(engine_sqlserver, mes)
            print(f"   Extracción completada: {len(df_mes):,} registros")
            
            if df_mes.empty:
                print(f"    Mes {mes} sin datos. Saltando...")
                continue
            
            # Cargar en DuckDB
            print(f"   Cargando en DuckDB...")
            registros_cargados = cargar_en_duckdb(con, df_mes, es_primera_carga and i == 1)
            total_registros_procesados += registros_cargados
            print(f"   {registros_cargados:,} registros cargados")
            
            # Actualizar watermark después de cada mes
            guardar_estado(mes)
            print(f"   Watermark actualizado a: {mes}")
            
            # ⏸ PAUSA ENTRE LOTES (excepto en el último)
            if i < len(meses_a_procesar):
                print(f"    Pausa de {PAUSE_SECONDS} segundos antes del siguiente lote...")
                time.sleep(PAUSE_SECONDS)
        
        # Resumen final
        print(f"\n{'=' * 60}")
        print(f"RESUMEN FINAL DEL DESTINO (DuckDB):")
        print(f"{'=' * 60}")
        resumen = con.execute("""
            SELECT 
                COUNT(*) as total_registros,
                MIN(AnioMes) as mes_min,
                MAX(AnioMes) as mes_max,
                COUNT(DISTINCT AnioMes) as meses_procesados
            FROM fact_ventas_usuario
        """).df()
        print(resumen)
        
        print(f"\nETL INCREMENTAL FINALIZADO EXITOSAMENTE")
        print(f"Total de registros procesados en esta ejecución: {total_registros_procesados:,}")
        
    except Exception as e:
        print(f"\nERROR durante el ETL: {e}")
        print(" El watermark se actualizó hasta el último mes procesado correctamente.")
        print("Puedes reintentar y continuará desde donde quedó.")
        raise
    finally:
        if con:
            con.close()
            print("\nConexión a DuckDB cerrada.")
    
    print("=" * 60)

# ==========================================
# 7. EJECUTAR
# ==========================================
if __name__ == "__main__":
    ejecutar_etl()