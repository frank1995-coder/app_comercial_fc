import pandas as pd
from sqlalchemy import create_engine, text, URL
import os
from dotenv import load_dotenv

load_dotenv()

USER = os.getenv("DB_USER")
PASSWORD = os.getenv("DB_PASSWORD")
SERVER = os.getenv("DB_SERVER")

USER2 = os.getenv("DB_USER2")
PASSWORD2 = os.getenv("DB_PASSWORD2")

url_main = URL.create("mssql+pytds", username=USER, password=PASSWORD, host=SERVER, database="DwFarmCorp")
url_hr = URL.create("mssql+pytds", username=USER2, password=PASSWORD2, host=SERVER, database="DwFarmCorpHR")

engine_main = create_engine(url_main)
engine_hr = create_engine(url_hr)

try:
    print("Extrayendo datos de DwFarmCorp...")

    query_main = """
    WITH Usuarios AS (
       
    )
    SELECT
        U.usuario_factura,
        CASE WHEN U.usuario_factura IN ('ACRUZC','AVERAA','DTANDALLAL','EBARZOLAC','GPARADAV','JBARENA','JRODRIGUEZM','JVINANC','LCERCADOV','LCHIQUINL','MRIZOM','MVALENCIAR','ECALDERONM','PDAINV','FACTAUDI','EMOREIRAM','VVELAP','CBAJANAM','CMACHADOD','JMORENOV','JRUIZM')
             THEN 'Auditoría' ELSE 'Operativo' END AS Tipo_usuario,
        S.nombre, 
        S.login, 
        S.id_usuario,
        LTRIM(RTRIM(CAST(S.numero_identificacion AS varchar(30)))) AS numero_identificacion
    FROM Usuarios AS U
    LEFT JOIN dbo.DIM_USUARIO AS S ON UPPER(LTRIM(RTRIM(S.login))) = U.usuario_factura
    """
    
    with engine_main.connect() as conn:
        df_main = pd.read_sql(text(query_main), conn)
    print(f"Se extrajeron {len(df_main)} registros de la base principal.")

    print("Extrayendo datos de DwFarmCorpHR...")
    
    query_hr = """
    SELECT
        LTRIM(RTRIM(CAST(PE.documento_identidad AS varchar(30)))) AS documento_identidad,
        PE.id_persona,
        PU.nombre AS puesto
    FROM dbo.DIM_PERSONA AS PE
    LEFT JOIN dbo.DIM_PUESTO AS PU ON PU.id_puesto = PE.puesto 
    """
    
    with engine_hr.connect() as conn:
        df_hr = pd.read_sql(text(query_hr), conn)
    print(f" Se extrajeron {len(df_hr)} registros de la base de RRHH.")

    print("Uniendo los datos en Python (Pandas)...")
    df_resultado = pd.merge(
        df_main, 
        df_hr, 
        left_on='numero_identificacion', 
        right_on='documento_identidad', 
        how='left'
    )

    df_resultado = df_resultado.drop(columns=['documento_identidad'])

    print(f"\n¡Proceso completado! Total de registros finales: {len(df_resultado)}")
    print(df_resultado.head())
except Exception as e:
    print(f" Error: {e}")