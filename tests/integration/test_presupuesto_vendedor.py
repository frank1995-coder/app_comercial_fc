"""Página Presp Vendedor: mismas reglas que el PBI."""
from __future__ import annotations

from datetime import date

import pytest

from dashboard_farma.domain.services import presupuesto_vendedor as pv
from dashboard_farma.domain.value_objects import Corte


def test_tablas_fijos_backups_y_sin_presupuesto(consultas):
    r = consultas.presupuesto_vendedores(Corte.desde_anio_mes(202601), zona="DURAN")
    fijos = {f.usuario: f for f in r.fijos.filas}
    assert list(fijos) == ["beto", "ana"]                       # ordenado por venta
    assert fijos["ana"].venta == 540 and fijos["ana"].ppto_venta == 500   # la venta de FC003 (otra zona) no entra
    assert fijos["ana"].cumpl_venta == pytest.approx(1.08)
    assert r.fijos.total.venta == 1380 and r.fijos.total.ppto_venta == 1000
    # backup: suma sus dos PDV; dani (sin venta) no aparece
    assert [f.usuario for f in r.backups.filas] == ["caro"]
    assert r.backups.total.venta == 560 and r.backups.total.ppto_venta == 200 and r.backups.filas[0].n_pdv == 2
    assert [f.usuario for f in r.sin_presupuesto.filas] == ["eva", "u"]
    # mes cerrado: la proyección es la venta
    # fijos + backups + sin presupuesto = venta de la zona (1100 + 900 del enero sintético)
    assert r.fijos.total.venta + r.backups.total.venta + r.sin_presupuesto.total.venta == pytest.approx(2000)
    assert r.dias_transcurridos == r.dias_totales == 31 and fijos["ana"].venta_proy == pytest.approx(540)


def test_filtro_por_pdv(consultas):
    r = consultas.presupuesto_vendedores(Corte.desde_anio_mes(202601), pdv="FC002")
    assert [f.usuario for f in r.fijos.filas] == ["beto"]
    assert r.backups.filas[0].venta == 60 and r.backups.filas[0].ppto_venta == 100


def test_meta_diaria_usa_hoy_como_el_pbi():
    # PBI: MAX(0, Presp − Venta) / (días restantes del mes de TODAY()); el total sobre los totales
    v = [pv.RegistroVentaVendedor("a", "A", None, "P1", "Z", 80, 20), pv.RegistroVentaVendedor("b", "B", None, "P1", "Z", 150, 30)]
    p = [pv.RegistroPresupuestoVendedor("a", "A", None, "P1", "FIJO", 100, 25, ("Z",)),
         pv.RegistroPresupuestoVendedor("b", "B", None, "P1", "FIJO", 100, 25, ("Z",))]
    r = pv.calcular(v, p, anio_mes=202610, fecha_datos=date(2026, 12, 6), hoy=date(2026, 12, 10))
    filas = {f.usuario: f for f in r.fijos.filas}
    assert filas["a"].meta_diaria == pytest.approx(20 / 22)     # 22 días quedan en diciembre
    assert filas["b"].meta_diaria == 0
    assert r.fijos.total.meta_diaria == 0                        # 230 > 200: el total compensa
    # mes en curso al día 6: proyección = venta / 6 × 31
    r2 = pv.calcular(v, p, anio_mes=202612, fecha_datos=date(2026, 12, 6), hoy=date(2026, 12, 10))
    assert (r2.dias_transcurridos, r2.dias_totales) == (6, 31)
    assert r2.fijos.filas[0].venta_proy == pytest.approx(150 / 6 * 31)
