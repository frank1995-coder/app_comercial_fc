import pytest

from dashboard_farma.domain.value_objects import Alcance, Corte

MAR26 = Corte(2026, 3)


def test_lineas_completa_meses_desde_detalle(db_path):
    """Si fact_producto llega solo a enero, marzo sale de fact_venta_detalle."""
    import duckdb

    from dashboard_farma.config.container import crear_consultas
    from dashboard_farma.config.settings import Settings

    con = duckdb.connect(str(db_path))
    con.execute("DELETE FROM core.fact_producto WHERE anio_mes > 202601")
    con.close()
    consultas = crear_consultas(Settings(duckdb_path=db_path, duckdb_memoria=None, duckdb_hilos=None,
                                         desde_anio_mes=202401, ttl_segundos=60, zonas_excluidas=None))
    l = consultas.lineas(MAR26, Alcance.MES)
    assert l.total.actual == pytest.approx(15 * 2 + 15 * 1 + 6 * 2)
    assert l.total.presupuesto == 200


def test_centinela(consultas):
    c = consultas.centinela(MAR26)
    assert c.inicio == 202602 and c.meses_antes == [202601] and c.meses_despues == [202602]
    assert c.antes.crec_venta == pytest.approx(0.0)          # FC003 vende igual; FC004 no tiene 2025
    assert c.mes_curso == 202603 and c.dia_curso == 15
    assert c.venta_proyectada == pytest.approx((500 + 300) / 15 * 31)
    assert c.ppto_mes_curso == 900 and c.bajo_95 == 0
    assert [f.pdv for f in c.filas][0] in {"FC003", "FC004"}
    assert len(c.serie) == 12 and c.serie[2].es_parcial


def test_pareto(consultas):
    p = consultas.pareto_le(MAR26)
    assert (p.dia_base, p.dia_actual, p.dias_mes) == (9, 15, 31)
    grupos = {(g.zona, g.laboratorio): g for g in p.grupos}
    duran = grupos[("DURAN", "CAPLIN")]
    assert duran.pdvs == ["FC002"] and duran.minimo == 0.95
    assert duran.zona_hoy == pytest.approx(62 / 100)
    sierra = grupos[("SIERRA NORTE", "CAPLIN")]
    assert sierra.pdvs == ["FC004", "FC003"]                  # brecha 47.5 y 16.5 → 80 % necesita ambos
    assert sierra.mejoraron == 1 and sierra.cumplen == 0
    assert sierra.grupo_base == pytest.approx(31 / 100)
    assert len(sierra.tendencia) == 7
    fila = next(f for f in p.filas if f.pdv == "FC004")
    assert fila.falta == pytest.approx(0.95 * 50 - 12 / 15 * 31)
    assert consultas.pareto_le(Corte(2025, 5)) is None


def test_lineas_incluye_pdv_solo_con_ppto_le(db_path):
    """Como [Psto LE] del PBI: un PDV con meta LE pero sin venta ni ppto general ese mes también suma."""
    import duckdb

    from dashboard_farma.config.container import crear_consultas
    from dashboard_farma.config.settings import Settings

    con = duckdb.connect(str(db_path))
    con.execute("INSERT INTO core.dim_bodega VALUES (5,'B5','FARMACIA FUTURA','DURAN','FC005','COSTA',NULL,NULL,NULL,true)")
    con.execute("INSERT INTO core.psto VALUES ('2026-01-01', 2026, 1, '', 'FC005', 'LE', 40, 'CAPLIN')")
    con.close()
    s = crear_consultas(Settings(duckdb_path=db_path, duckdb_memoria=None, duckdb_hilos=None,
                                 desde_anio_mes=202401, ttl_segundos=60, zonas_excluidas=None))
    l = s.lineas(Corte(2026, 1), Alcance.MES)
    assert l.total.presupuesto == 200 + 40
    assert any(f.pdv == "FC005" for f in l.matriz)
