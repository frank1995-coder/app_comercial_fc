"""Ubicaciones para el mapa 3D."""
from __future__ import annotations

import duckdb


def test_sin_columnas_devuelve_vacio(consultas):
    assert consultas.ubicaciones() == []


def test_ubicaciones_con_coordenadas(db_path):
    c = duckdb.connect(str(db_path))
    c.execute("ALTER TABLE core.dim_bodega ADD COLUMN latitud DOUBLE; ALTER TABLE core.dim_bodega ADD COLUMN longitud DOUBLE")
    c.execute("UPDATE core.dim_bodega SET latitud = -2.1, longitud = -79.9 WHERE codigo IN ('B1', 'B3')")
    c.close()
    from dashboard_farma.config.container import crear_consultas
    from dashboard_farma.config.settings import Settings
    cons = crear_consultas(Settings(duckdb_path=db_path, duckdb_memoria=None, duckdb_hilos=None, desde_anio_mes=202401,
                                    ttl_segundos=60, zonas_excluidas=None, centinela_pdvs=(), centinela_mes_inicio=2,
                                    minimos_le={}, pareto_dia_base=9, pareto_corte=0.8))
    u = cons.ubicaciones()
    assert [(x.codigo, x.pdv, x.zona) for x in u] == [("B1", "FC001", "DURAN"), ("B3", "FC003", "SIERRA NORTE")]
    assert u[0].latitud == -2.1 and u[0].longitud == -79.9
