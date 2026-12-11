"""Sin exclusiones (configuración por defecto) los totales incluyen las bodegas, como el PBI."""
from dashboard_farma.config.container import crear_consultas
from dashboard_farma.config.settings import Settings
from dashboard_farma.domain.value_objects import Alcance, Corte


def test_total_incluye_bodegas_como_el_pbi(db_path):
    s = crear_consultas(Settings(duckdb_path=db_path, duckdb_memoria=None, duckdb_hilos=None,
                                 desde_anio_mes=202401, ttl_segundos=60, zonas_excluidas=None))
    total, zonas = s.resumen_zonas(Corte(2026, 3), Alcance.MES)
    assert total.venta.actual == 1100 + 900 + 500 + 300 + 7777
    bodega = next(z for z in zonas if z.nombre == "BODEGA ABASTECIMIENTO")
    assert bodega.venta.actual == 7777 and bodega.venta.presupuesto is None and bodega.n_pdv == 1
    assert total.venta.presupuesto == 2900                 # el presupuesto no cambia
