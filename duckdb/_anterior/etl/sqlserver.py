"""Extracción desde SQL Server -> DuckDB."""
import logging
import time
import pandas as pd
from sqlalchemy import create_engine, text, URL
from . import config as c

log = logging.getLogger("etl.sqlserver")
PAUSA_SEG = 3


def _engine(database, user=None, password=None):
    return create_engine(URL.create("mssql+pytds", username=user or c.DB_USER,
                                    password=password or c.DB_PASSWORD,
                                    host=c.DB_SERVER, database=database))


def _meses_a_procesar(engine, con):
    """Meses nuevos + el último ya cargado (se recarga por si cambió)."""
    existe = con.execute("SELECT count(*) FROM information_schema.tables "
                         "WHERE table_name='fact_ventas_usuario'").fetchone()[0]
    ultimo = con.execute("SELECT max(AnioMes) FROM fact_ventas_usuario").fetchone()[0] if existe else None
    minimo = ultimo or 0
    q = text("""SELECT DISTINCT CAST(periodo / 100 AS int) AS AnioMes
                FROM dbo.FACT_ACUMULADO_USUARIO
                WHERE periodo >= :ini AND CAST(periodo / 100 AS int) >= :min
                ORDER BY AnioMes""")
    with engine.connect() as conn:
        return bool(existe), [r[0] for r in conn.execute(q, {"ini": c.PERIODO_INICIAL, "min": minimo})]


def _extraer_mes(engine, mes):
    excl = ",".join(f"'{u}'" for u in c.USUARIOS_AUDITORIA)
    q = f"""
    SELECT
        CAST(F.periodo / 100 AS int)  AS AnioMes,
        DATEFROMPARTS(F.periodo / 10000, (F.periodo / 100) % 100, 1) AS FechaMes,
        CAST(F.id_bodega AS bigint)   AS id_bodega,
        CAST(F.id_producto AS bigint) AS id_producto,
        COALESCE(NULLIF(UPPER(LTRIM(RTRIM(F.usuario_factura))), ''), '(SIN USUARIO)') AS usuario_factura,
        SUM(F.venta_neta) AS venta_neta, SUM(F.utilidad_bruta_neta) AS utilidad_bruta_neta,
        SUM(F.cantidad_vendida) AS cantidad_vendida, SUM(F.descuento_neto) AS descuento_neto,
        SUM(F.descuento_venta) AS descuento_venta,
        CAST(F.id_producto AS bigint) * 1000000 + CAST(F.periodo / 100 AS int) AS campo_clave
    FROM dbo.FACT_ACUMULADO_USUARIO AS F
    INNER JOIN dbo.DIM_BODEGA AS B ON B.id_bodega = F.id_bodega
    WHERE CAST(F.periodo / 100 AS int) = {int(mes)}
      AND COALESCE(NULLIF(UPPER(LTRIM(RTRIM(F.usuario_factura))), ''), '(SIN USUARIO)') NOT IN ({excl})
    GROUP BY CAST(F.periodo / 100 AS int),
             DATEFROMPARTS(F.periodo / 10000, (F.periodo / 100) % 100, 1),
             F.id_bodega, F.id_producto,
             COALESCE(NULLIF(UPPER(LTRIM(RTRIM(F.usuario_factura))), ''), '(SIN USUARIO)')
    """
    with engine.connect() as conn:
        return pd.read_sql(text(q), conn)


def cargar_ventas(con):
    """Incremental por mes: borra e inserta cada mes en una transacción."""
    engine = _engine(c.DB_NAME)
    existe, meses = _meses_a_procesar(engine, con)
    log.info("fact_ventas_usuario: meses a procesar %s", meses)
    for i, mes in enumerate(meses):
        df = _extraer_mes(engine, mes)
        if df.empty:
            continue
        con.execute("BEGIN")
        try:
            if not existe:
                con.execute("CREATE TABLE fact_ventas_usuario AS SELECT * FROM df")
                existe = True
            else:
                con.execute("DELETE FROM fact_ventas_usuario WHERE AnioMes = ?", [mes])
                con.execute("INSERT INTO fact_ventas_usuario SELECT * FROM df")
            con.execute("COMMIT")
        except Exception:
            con.execute("ROLLBACK")
            raise
        log.info("  mes %s: %s filas", mes, f"{len(df):,}")
        if i < len(meses) - 1:
            time.sleep(PAUSA_SEG)


def cargar_usuarios(con):
    """Dimensión usuario + puesto (SQL Server principal + RRHH), reemplazo completo."""
    excl = ",".join(f"'{u}'" for u in c.USUARIOS_AUDITORIA)
    with _engine(c.DB_NAME).connect() as conn:
        df_main = pd.read_sql(text(f"""
            SELECT DISTINCT F.usuario_factura,
                   CASE WHEN F.usuario_factura IN ({excl}) THEN 'Auditoría' ELSE 'Operativo' END AS Tipo_usuario,
                   S.nombre, S.login, S.id_usuario,
                   LTRIM(RTRIM(CAST(S.numero_identificacion AS varchar(30)))) AS numero_identificacion
            FROM (SELECT DISTINCT COALESCE(NULLIF(UPPER(LTRIM(RTRIM(usuario_factura))), ''), '(SIN USUARIO)') AS usuario_factura
                  FROM dbo.FACT_ACUMULADO_USUARIO WHERE periodo >= {c.PERIODO_INICIAL}) AS F
            LEFT JOIN dbo.DIM_USUARIO AS S ON UPPER(LTRIM(RTRIM(S.login))) = F.usuario_factura"""), conn)
    import os
    hr = _engine("DwFarmCorpHR", os.getenv("DB_USER2"), os.getenv("DB_PASSWORD2"))
    with hr.connect() as conn:
        df_hr = pd.read_sql(text("""
            SELECT LTRIM(RTRIM(CAST(PE.documento_identidad AS varchar(30)))) AS documento_identidad,
                   PE.id_persona, PU.nombre AS puesto
            FROM dbo.DIM_PERSONA AS PE LEFT JOIN dbo.DIM_PUESTO AS PU ON PU.id_puesto = PE.puesto"""), conn)
    df = (df_main.merge(df_hr, left_on="numero_identificacion", right_on="documento_identidad", how="left")
                 .drop(columns=["documento_identidad"]))
    con.execute("CREATE OR REPLACE TABLE dim_usuario AS SELECT * FROM df")
    log.info("dim_usuario: %s filas", f"{len(df):,}")
