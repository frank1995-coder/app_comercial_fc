"""Base DuckDB sintética con las columnas de `core` que usa la app."""
from __future__ import annotations

import sys
from pathlib import Path

import duckdb
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

DDL = """
CREATE SCHEMA core; CREATE SCHEMA etl;
CREATE TABLE core.dim_bodega(id_bodega BIGINT, codigo VARCHAR, nombre VARCHAR, zona_comercial VARCHAR,
  empresa_general VARCHAR, region VARCHAR, provincia VARCHAR, canton VARCHAR, supervisor_venta VARCHAR, activo BOOLEAN);
CREATE TABLE core.fact_pdv_mes(periodo INTEGER, id_bodega BIGINT, fecha DATE, venta_comercial DOUBLE,
  utilidad_bruta_comercial DOUBLE, anio_mes INTEGER, ticket_mes BIGINT);
CREATE TABLE core.psto(fecha_mes DATE, anio INTEGER, mes INTEGER, mes_nombre VARCHAR, empresa_general VARCHAR,
  tipo_presupuesto VARCHAR, presupuesto DOUBLE, laboratorio VARCHAR);
CREATE TABLE core.dim_le(campo_clave BIGINT, id_laboratorio BIGINT, categoria VARCHAR, id_producto BIGINT,
  periodo_inicio BIGINT, periodo_fin BIGINT, laboratorio_unificado VARCHAR);
CREATE TABLE core.fact_producto(anio_mes INTEGER, fecha_mes DATE, id_bodega BIGINT, id_producto BIGINT,
  usuario_factura VARCHAR, venta_neta DOUBLE, utilidad_bruta_neta DOUBLE, cantidad_vendida DOUBLE,
  descuento_neto DOUBLE, descuento_venta DOUBLE, campo_clave BIGINT);
CREATE TABLE core.fact_venta_detalle(fecha DATE, periodo INTEGER, id_bodega BIGINT, id_producto BIGINT,
  id_venta_cab BIGINT, usuario_factura VARCHAR, subtotal DOUBLE, devolucion DOUBLE, costo_venta DOUBLE,
  costo_devolucion DOUBLE, valor_recuperar DOUBLE, costo_bonificacion DOUBLE, cantidad_vendida DOUBLE);
CREATE TABLE core.fact_ticket(anio_mes INTEGER, fecha_mes DATE, id_bodega BIGINT, usuario_factura VARCHAR, ticket_mes BIGINT);
CREATE TABLE core.dim_usuario(usuario_factura VARCHAR, nombre VARCHAR, puesto VARCHAR, numero_identificacion VARCHAR);
CREATE TABLE core.psto_vendedor(usuario_factura VARCHAR, empresa_general VARCHAR, anio INTEGER, status VARCHAR, mes INTEGER,
  tipo_presupuesto VARCHAR, mes_nombre VARCHAR, fecha_mes DATE, laboratorio VARCHAR, presupuesto DOUBLE);
CREATE TABLE etl.bitacora(id INTEGER, id_corrida VARCHAR, tabla VARCHAR, particion VARCHAR, filas BIGINT,
  lotes INTEGER, estado VARCHAR, mensaje VARCHAR, inicio TIMESTAMP, fin TIMESTAMP);
"""


@pytest.fixture()
def db_path(tmp_path: Path) -> Path:
    ruta = tmp_path / "test.duckdb"
    c = duckdb.connect(str(ruta))
    c.execute(DDL)
    c.execute("""INSERT INTO core.dim_bodega VALUES
      (1,'B1','FARMACIA UNO','DURAN','FC001','COSTA',NULL,NULL,NULL,true),
      (2,'B2','FARMACIA DOS','DURAN','FC002','COSTA',NULL,NULL,NULL,true),
      (3,'B3','FARMACIA TRES','SIERRA NORTE','FC003','SIERRA',NULL,NULL,NULL,true),
      (4,'B4','FARMACIA NUEVA','SIERRA NORTE','FC004','SIERRA',NULL,NULL,NULL,true),
      (9,'B9','BODEGA CENTRAL','BODEGA ABASTECIMIENTO','FCBOD','COSTA',NULL,NULL,NULL,true)""")
    # venta: FC001 1000/mes en 2025 y 1100 en 2026; FC002 900; FC003 500; FC004 abre en 2026-02
    filas = []
    for anio, f1 in ((2025, 1000), (2026, 1100)):
        for mes in range(1, 13):
            if anio == 2026 and mes > 3:
                break
            am = anio * 100 + mes
            filas += [(1, f1, f1 * .25, am, 100), (2, 900, 225, am, 90), (3, 500, 100, am, 50), (9, 7777, 0, am, 1)]
            if am >= 202602:
                filas.append((4, 300, 60, am, 30))
    c.executemany("INSERT INTO core.fact_pdv_mes VALUES (?, ?, ?, ?, ?, ?, ?)",
                  [(am * 100 + 28, b, f"{am // 100}-{am % 100:02d}-01", v, u, am, t) for b, v, u, am, t in filas])
    c.execute("UPDATE core.fact_pdv_mes SET fecha = DATE '2026-03-15' WHERE anio_mes = 202603")
    for mes in range(1, 13):
        for pdv, p in (("FC001", 1000), ("FC002", 1000), ("FC003", 600), ("FC004", 300)):
            c.execute("INSERT INTO core.psto VALUES (make_date(2026,?,1), 2026, ?, '', ?, 'Venta', ?, NULL)", [mes, mes, pdv, p])
            c.execute("INSERT INTO core.psto VALUES (make_date(2026,?,1), 2026, ?, '', ?, 'Utilidad Bruta', ?, NULL)", [mes, mes, pdv, p * .25])
            c.execute("INSERT INTO core.psto VALUES (make_date(2026,?,1), 2026, ?, '', ?, 'LE', 50, 'CAPLIN')", [mes, mes, pdv])
    c.execute("INSERT INTO core.dim_le VALUES (10, 1, 'LE', 100, 0, 0, 'CAPLIN'), (11, 2, 'LE', 101, 0, 0, 'LA SANTE')")
    c.execute("""INSERT INTO core.fact_producto VALUES
      (202601, '2026-01-01', 1, 100, 'u', 40, 10, 1, 0, 0, 10),
      (202601, '2026-01-01', 1, 101, 'u', 20, 5, 1, 0, 0, 11),
      (202601, '2026-01-01', 2, 100, 'u', 60, 12, 1, 0, 0, 10),
      (202601, '2026-01-01', 1, 999, 'u', 500, 99, 1, 0, 0, NULL)""")
    # venta diaria LE de marzo 2026 (mes en curso, al día 15), producto 100 = CAPLIN
    c.execute("INSERT INTO core.dim_le VALUES (100202603, 1, 'LE', 100, 20260301, 20260331, 'CAPLIN')")
    for dia in range(1, 16):
        f = f"2026-03-{dia:02d}"
        filas_d = [(1, 2.0), (3, 1.0)] + ([(4, 2.0)] if dia >= 10 else [])
        for b, v in filas_d:
            c.execute("INSERT INTO core.fact_venta_detalle VALUES (?, ?, ?, 100, 1, 'u', ?, 0, ?, 0, 0, 0, 1)",
                      [f, 20260300 + dia, b, v, v * 0.7])
    # fact_producto y fact_ticket cuadran con fact_pdv_mes (las filas LE de enero ya son parte de la venta)
    c.execute("""INSERT INTO core.fact_producto
      SELECT p.anio_mes, make_date(p.anio_mes // 100, p.anio_mes % 100, 1), p.id_bodega, 1, 'u',
             p.venta_comercial - coalesce(x.v, 0), p.utilidad_bruta_comercial - coalesce(x.u, 0), 1, 0, 0, NULL
      FROM core.fact_pdv_mes p
      LEFT JOIN (SELECT anio_mes, id_bodega, sum(venta_neta) v, sum(utilidad_bruta_neta) u FROM core.fact_producto GROUP BY ALL) x
        USING (anio_mes, id_bodega)""")
    c.execute("""INSERT INTO core.fact_ticket SELECT anio_mes, make_date(anio_mes // 100, anio_mes % 100, 1), id_bodega, 'u', ticket_mes
                 FROM core.fact_pdv_mes""")
    # vendedores de enero 2026 en DURAN: ana (FIJO, FC001), beto (FIJO, FC002), caro (BACKUP en FC001 y FC002),
    # dani (BACKUP sin venta) y eva (vende sin PSTO_VENDEDOR)
    c.execute("""INSERT INTO core.dim_usuario VALUES ('ana','ANA A','VENDEDOR','0999'),('beto','BETO B','ADMINISTRADOR','0998'),
      ('caro','CARO C','VENDEDOR BACKUP','0997'),('dani','DANI D','VENDEDOR BACKUP','0996'),('eva','EVA E','VENDEDOR','0995')""")
    # se reparten las filas de enero 2026 entre vendedores (los totales por bodega no cambian)
    for usuario, bodega, producto in (("ana", 1, 1), ("caro", 1, 999), ("eva", 1, 100), ("beto", 2, 1),
                                      ("caro", 2, 100), ("ana", 3, 1)):
        c.execute("UPDATE core.fact_producto SET usuario_factura = ? WHERE anio_mes = 202601 AND id_bodega = ? "
                  "AND id_producto = ?", [usuario, bodega, producto])
    for u, pdv, st, vol, ub in (("ana", "FC001", "FIJO", 500, 100), ("beto", "FC002", "FIJO", 500, 100),
                                ("caro", "FC001", "BACKUP", 100, 25), ("caro", "FC002", "BACKUP", 100, 25),
                                ("dani", "FC001", "BACKUP", 80, 20), ("ana", "FC003", "FIJO", 1, 1)):
        for tipo, val in (("Volumen", vol), ("Utilidad", ub)):
            c.execute("INSERT INTO core.psto_vendedor VALUES (?, ?, 2026, ?, 1, ?, 'ENERO', '2026-01-01', NULL, ?)",
                      [u, pdv, st, tipo, val])
    c.execute("INSERT INTO etl.bitacora VALUES (1,'x','t','p',1,1,'OK',NULL,now(),TIMESTAMP '2026-03-16 06:00:00')")
    c.close()
    return ruta


@pytest.fixture()
def consultas(db_path: Path):
    from dashboard_farma.config.container import crear_consultas
    from dashboard_farma.config.settings import Settings

    return crear_consultas(Settings(duckdb_path=db_path, duckdb_memoria=None, duckdb_hilos=None,
                                    desde_anio_mes=202401, ttl_segundos=60, zonas_excluidas="(BODEGA|ADMIN).*",
                                    centinela_pdvs=("FC003", "FC004"), centinela_mes_inicio=2,
                                    minimos_le={"CAPLIN": 0.95}, pareto_dia_base=9, pareto_corte=0.8))
