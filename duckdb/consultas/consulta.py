
from pathlib import Path

import duckdb
import pandas as pd

# duckdb/consultas/consulta.py -> duckdb/farmcorp.duckdb
RUTA_DB = Path(__file__).resolve().parents[1] / "farmcorp.duckdb"

def conectar() -> duckdb.DuckDBPyConnection:

    if not RUTA_DB.exists():
        raise FileNotFoundError(f"No existe {RUTA_DB}. Ejecuta primero: python duckdb/run_etl.py")
    return duckdb.connect(str(RUTA_DB), read_only=True)


def consultar(sql: str, params: list | None = None) -> pd.DataFrame:

    with conectar() as con:
        return con.execute(sql, params or []).df()


def listar_tablas() -> pd.DataFrame:
    """Tablas por esquema (raw = copia de origen, ref = SharePoint, core = modelo, etl = control)."""
    return consultar("""
        SELECT schema_name AS esquema, table_name AS tabla, estimated_size AS filas
        FROM duckdb_tables() ORDER BY 1, 2
    """)


if __name__ == "__main__":
    pd.set_option("display.width", 200)
    print(listar_tablas().to_string(index=False))

    # Ejemplo 1: consulta simple (siempre con el esquema delante: core.tabla)
    print(consultar("""
            SELECT * from core.dim_bodega 
    """))


    #print(consultar("""
    #    SELECT b.empresa_general, sum(f.venta_neta) AS venta_neta
    #    FROM core.fact_producto AS f
    #    JOIN core.dim_bodega AS b USING (id_bodega)
    #    WHERE f.anio_mes = ?
    #    GROUP BY b.empresa_general
    #    ORDER BY venta_neta DESC
    #    LIMIT ?
    #""", [202612, 10]))

    #with conectar() as con:
    #    productos = con.execute("SELECT count(*) FROM core.dim_producto").fetchone()[0]
    #    ultima_carga = con.execute("SELECT max(fin) FROM etl.bitacora").fetchone()[0]
    # aquí la conexión ya está cerrada
    #print(f"Productos: {productos:,} | Última carga ETL: {ultima_carga}")
