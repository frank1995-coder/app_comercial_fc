from datetime import date

import pytest

from dashboard_farma.domain.services.kpi_calculator import Banda
from dashboard_farma.domain.value_objects import Alcance, Corte

MAR26 = Corte(2026, 3)


def test_metadatos(consultas):
    m = consultas.metadatos()
    assert m.corte_defecto == 202602 and m.mes_parcial == 202603  # marzo va al día 15
    assert m.estado.fecha_datos == date(2026, 3, 15)
    assert m.estado.ultimo_mes_producto == 202601
    assert "BODEGA ABASTECIMIENTO" not in m.zonas
    assert m.zonas == ["DURAN", "SIERRA NORTE"]


def test_resumen_pdv_acumulado_y_mes(consultas):
    pdvs = {p.pdv: p for p in consultas.resumen_pdvs(MAR26, Alcance.ACUMULADO)}
    assert "FCBOD" not in pdvs
    fc1 = pdvs["FC001"]
    assert fc1.venta.actual == 3300 and fc1.venta.presupuesto == 3000 and fc1.venta.anterior == 3000
    assert fc1.venta.cumplimiento == pytest.approx(1.1)
    assert fc1.venta.crecimiento == pytest.approx(0.1)
    assert fc1.venta.banda is Banda.GE100
    assert fc1.ticket.actual == pytest.approx(11)
    assert pdvs["FC003"].venta.banda is Banda.LT90           # 1500 / 1800
    mes = {p.pdv: p for p in consultas.resumen_pdvs(MAR26, Alcance.MES)}
    assert mes["FC002"].venta.actual == 900 and mes["FC002"].venta.banda is Banda.B90


def test_zonas_y_distribucion(consultas):
    total, zonas = consultas.resumen_zonas(MAR26, Alcance.MES)
    assert total.venta.actual == 1100 + 900 + 500 + 300
    assert total.n_pdv == 4
    assert [z.nombre for z in zonas] == ["DURAN", "SIERRA NORTE"]
    assert total.distribucion[Banda.GE100] == 2 and total.distribucion[Banda.LT90] == 1


def test_cierre_proyecta_con_dias(consultas):
    c = consultas.cierre(MAR26)
    assert (c.dias_transcurridos, c.dias_totales, c.en_curso) == (15, 31, True)
    assert c.total.proyeccion == pytest.approx(2800 / 15 * 31)
    assert c.pdvs[0].pdv == "FC003"                           # peor proyección primero
    assert c.venta_diaria_requerida(c.pdvs[0]) == pytest.approx(100 / 16)


def test_nuevos(consultas):
    n = consultas.nuevos(MAR26, Alcance.ACUMULADO)
    assert [x.resumen.pdv for x in n] == ["FC004"]
    assert n[0].primer_mes == 202602 and n[0].meses_abierto == 2


def test_lineas(consultas):
    l = consultas.lineas(Corte(2026, 1), Alcance.MES)
    assert l.total.actual == 120 and l.total.presupuesto == 200
    assert [x.laboratorio for x in l.laboratorios] == ["CAPLIN", "LA SANTE"]
    assert l.laboratorios[0].mix == pytest.approx(100 / 120)
    assert l.matriz[0].total.actual is not None
    sola = consultas.lineas(Corte(2026, 1), Alcance.MES, zona="SIERRA NORTE")
    assert sola.total.actual is None and sola.total.presupuesto == 100  # FC003 + FC004 (con ppto aunque aún no abre)


def test_detalle_pdv(consultas):
    d = consultas.detalle_pdv("FC001", MAR26, Alcance.ACUMULADO)
    assert len(d.serie) == 12 and d.serie[0].venta == 1100 and d.serie[0].anterior == 1000
    assert d.serie[3].es_futuro and d.serie[3].ppto == 1000
    assert consultas.detalle_pdv("NOEXISTE", MAR26, Alcance.MES) is None
