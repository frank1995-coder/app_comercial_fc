"""Zonas: total compañía, distribución por banda y ranking."""
from __future__ import annotations

import streamlit as st

from dashboard_farma.domain.value_objects import Alcance, Corte

from .. import state_manager as sm
from ..components import ui
from ..services import comercial as svc
from .pdv import periodo_txt


def render(corte: Corte, alcance: Alcance, zonas: list[str]) -> None:
    total, grupos = svc.get_resumen_zonas(corte.anio_mes, alcance.value)
    periodo = periodo_txt(corte, alcance)

    zona = st.pills("Zona", ["Total", *[g.nombre for g in grupos]], default=sm.get_zona() or "Total",
                    key="zona_sel", label_visibility="collapsed")
    zona = None if zona in (None, "Total") else zona
    if zona != sm.get_zona():
        sm.set_zona(zona)
    foco = next((g for g in grupos if g.nombre == zona), total)

    c1, c2 = st.columns([1.2, 1])
    with c1:
        pie = (f'<p class="foot"><b>{foco.n_pdv}</b> PDV con venta · Tx {ui.num(foco.transacciones.actual)} '
               f'{ui.delta(foco.transacciones.crecimiento)} · Ticket {ui.money2(foco.ticket.actual)} · MB {ui.pct(foco.margen)}</p>')
        ui.html(ui.panel(foco.nombre if zona else "Total compañía",
                         ui.bullet("Venta", foco.venta) + ui.bullet("Utilidad bruta", foco.ub) + pie, periodo))
    with c2:
        ui.html(ui.panel("PDV por cumplimiento de venta", ui.distribucion(foco.distribucion)))

    if zona is None:
        filas = [[f'<a href="{sm.url(zona=g.nombre)}" target="_self">{ui.e(g.nombre)}</a>', ui.money(g.venta.actual),
                  ui.money(g.venta.presupuesto), ui.pill(g.venta.cumplimiento), ui.delta(g.venta.crecimiento),
                  ui.money(g.ub.actual), ui.pill(g.ub.cumplimiento, sm=True), ui.money2(g.ticket.actual), str(g.n_pdv)]
                 for g in grupos]
        filas.append(["Total", ui.money(total.venta.actual), ui.money(total.venta.presupuesto),
                      ui.pill(total.venta.cumplimiento), ui.delta(total.venta.crecimiento), ui.money(total.ub.actual),
                      ui.pill(total.ub.cumplimiento, sm=True), ui.money2(total.ticket.actual), str(total.n_pdv)])
        ui.html(ui.panel("Zonas", ui.tabla(["Zona", "Venta", "Ppto", "Cumpl", "Crec", "UB", "Cumpl UB", "Ticket", "PDV"],
                                           filas, ["click"] * len(grupos) + ["tot"]), "toca una zona para ver su ranking"))
        return

    pdvs = [p for p in svc.get_resumen_pdvs(corte.anio_mes, alcance.value) if p.zona == zona]
    pdvs.sort(key=lambda p: (p.venta.cumplimiento is None, -(p.venta.cumplimiento or 0)))
    filas = [[f'<a href="{sm.url(tab="pdv", pdv=p.pdv)}" target="_self"><span class="cd2">{ui.e(p.pdv)}</span>{ui.e(p.nombre)}</a>',
              ui.money(p.venta.actual), ui.money(p.venta.presupuesto), ui.pill(p.venta.cumplimiento, sm=True),
              ui.delta(p.venta.crecimiento), ui.pill(p.ub.cumplimiento, sm=True), ui.num(p.transacciones.actual),
              ui.money2(p.ticket.actual)] for p in pdvs]
    ui.html(ui.panel(f"Ranking {zona}", ui.tabla(["PDV", "Venta", "Ppto", "Cumpl", "Crec", "UB", "Tx", "Ticket"], filas,
                                                 ["click"] * len(filas)), f"{len(pdvs)} PDV"))
