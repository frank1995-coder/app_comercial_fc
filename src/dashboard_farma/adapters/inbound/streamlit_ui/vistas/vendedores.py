"""Presp Vendedor: cumplimiento del presupuesto por vendedor (FIJOS y BACKUPS), igual que el PBI."""
from __future__ import annotations

import streamlit as st

from dashboard_farma.domain.entities import FilaVendedor, TablaVendedores
from dashboard_farma.domain.value_objects import Corte

from .. import state_manager as sm
from ..components import ui
from ..services import comercial as svc

COLUMNAS = ["Vendedor", "Venta Neta", "Venta proy", "Presp Venta", "meta diaria vneta", "%Venta", "%Venta Proy",
            "Utilidad Bruta", "UB proy", "Psto UB Vendedor", "%UB", "%UB Proy"]


def _flecha(c: float | None) -> str:
    """%… Proy con la flecha del PBI: ≥100 % verde ↑, ≥90 % naranja ↗, <90 % rojo ↓."""
    if c is None:
        return "—"
    if c >= 1:
        color, f = "var(--good)", "↑"
    elif c >= 0.9:
        color, f = "var(--warn)", "↗"
    else:
        color, f = "var(--bad)", "↓"
    return f'<span style="color:{color};white-space:nowrap">{ui.pct(c)} <b>{f}</b></span>'


def _celdas(f: FilaVendedor, total: bool = False) -> list[str]:
    nombre = f"<b>{ui.e(f.nombre)}</b>" if total else (
        f'{ui.e(f.nombre)}<small style="display:block;color:var(--ink-3)">{ui.e(f.usuario)}'
        f'{" · " + ui.e(f.puesto) if f.puesto else ""}</small>')
    return [nombre, ui.money2(f.venta), ui.money2(f.venta_proy), ui.money2(f.ppto_venta), ui.money2(f.meta_diaria),
            ui.pct(f.cumpl_venta), _flecha(f.cumpl_venta_proy), ui.money2(f.ub), ui.money2(f.ub_proy),
            ui.money2(f.ppto_ub), ui.pct(f.cumpl_ub), _flecha(f.cumpl_ub_proy)]


def _tabla(t: TablaVendedores, buscar: str) -> str:
    filas = [f for f in t.filas if not buscar or buscar in f"{f.nombre} {f.usuario}".upper()]
    return ui.tabla(COLUMNAS, [_celdas(t.total, True), *[_celdas(f) for f in filas]],
                    ["tot"] + [""] * len(filas), "vend")


def render(corte: Corte, zonas: list[str]) -> None:
    zona = st.pills("Zona", ["Todas", *zonas], default=sm.get_zona() or "Todas", key="vend_zona",
                    label_visibility="collapsed")
    zona = None if zona in (None, "Todas") else zona
    if zona != sm.get_zona():
        sm.set_zona(zona)

    pdvs = sorted((p for p in svc.get_resumen_pdvs(corte.anio_mes, "mes") if zona is None or p.zona == zona),
                  key=lambda p: p.pdv)
    c1, c2 = st.columns([1, 1])
    opciones = [None, *[p.pdv for p in pdvs]]
    nombres = {p.pdv: p.nombre for p in pdvs}
    previo = st.session_state.get("vend_pdv")
    pdv = c1.selectbox("Punto de venta", opciones, index=opciones.index(previo) if previo in opciones else 0,
                       format_func=lambda x: "Todos" if x is None else f"{x} · {nombres.get(x, '')}", key="vend_pdv")
    buscar = c2.text_input("Buscar vendedor", placeholder="Nombre o usuario", key="vend_buscar").strip().upper()

    r = svc.get_presupuesto_vendedores(corte.anio_mes, zona, pdv)
    filtro = " · ".join(x for x in (zona, pdv) if x) or "Todas las zonas"
    dias = (f"{corte.etiqueta} · día {r.dias_transcurridos} de {r.dias_totales}"
            if r.dias_transcurridos < r.dias_totales else f"{corte.etiqueta} · mes cerrado")

    ui.html(ui.panel(f"Cumplimiento de Presupuesto Comercial Mensual – FIJOS · {filtro}", _tabla(r.fijos, buscar),
                     f"{dias} · {len(r.fijos.filas)} vendedores"))
    ui.nota("<b>NOTA:</b> Solo aparecerán los backups cuya venta neta sea mayor que 0.")
    ui.html(ui.panel("Cumplimiento de Presupuesto Comercial Mensual – BACKUPS", _tabla(r.backups, buscar),
                     f"{len(r.backups.filas)} vendedores"))

    sin = r.sin_presupuesto
    if sin.filas:
        detalle = ", ".join(f"{ui.e(f.nombre)} ({ui.money2(f.venta)})" for f in sin.filas[:8])
        mas = f" y {len(sin.filas) - 8} más" if len(sin.filas) > 8 else ""
        total = sumar_tablas(r)
        ui.html(f'<p class="foot">Igual que en el PBI, no aparecen <b>{len(sin.filas)}</b> vendedores que vendieron '
                f'<b>{ui.money2(sin.total.venta)}</b> sin presupuesto de vendedor: {detalle}{mas}. '
                f'Fijos + backups + estos = <b>{ui.money2(total)}</b>, la venta del filtro.</p>')


def sumar_tablas(r) -> float:
    return sum((t.total.venta or 0) for t in (r.fijos, r.backups, r.sin_presupuesto))
