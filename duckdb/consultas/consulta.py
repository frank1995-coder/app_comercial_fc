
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
        WITH pdv_zona AS (
            SELECT empresa_general, any_value(zona_comercial) AS zona FROM core.dim_bodega GROUP BY empresa_general
            ), real_pdv AS (
            SELECT b.empresa_general, sum(f.venta_comercial) AS venta
            FROM core.fact_pdv_mes f JOIN core.dim_bodega b USING (id_bodega)
            WHERE f.anio_mes = 202612 AND b.zona_comercial NOT LIKE 'BODEGA%' AND b.zona_comercial NOT LIKE 'ADMIN%'
            GROUP BY b.empresa_general
            ), real_zona AS (
            SELECT z.zona, sum(r.venta) AS venta FROM real_pdv r JOIN pdv_zona z USING (empresa_general)
            WHERE z.zona NOT LIKE 'BODEGA%' AND z.zona NOT LIKE 'ADMIN%' GROUP BY z.zona
            ), ppto_zona AS (
            SELECT z.zona, sum(p.presupuesto) AS presupuesto FROM core.psto p JOIN pdv_zona z USING (empresa_general)
            WHERE p.tipo_presupuesto = 'Venta' AND p.anio = 2026 AND p.mes = 12
                AND z.zona NOT LIKE 'BODEGA%' AND z.zona NOT LIKE 'ADMIN%' GROUP BY z.zona
            )
            SELECT r.zona, round(r.venta, 2) AS venta_usd, round(p.presupuesto, 2) AS presupuesto_usd,
                round(100.0 * r.venta / nullif(p.presupuesto, 0), 1) AS cumplimiento_pct
            FROM real_zona r JOIN ppto_zona p USING (zona) ORDER BY cumplimiento_pct DESC, r.zona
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
