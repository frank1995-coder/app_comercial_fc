"""Pestaña Líneas: Líneas Estratégicas (LE) por laboratorio y matriz PDV × laboratorio."""
from __future__ import annotations

import streamlit as st

from dashboard_farma.domain.value_objects import Alcance, Corte, etiqueta_anio_mes

from .. import state_manager as sm
from ..components import ui
from ..services import comercial as svc


def render(corte: Corte, alcance: Alcance, zonas: list[str], ultimo_mes_producto: int | None) -> None:
    if ultimo_mes_producto and corte.anio_mes > ultimo_mes_producto:
        ui.nota(f"La venta por producto está cargada hasta <b>{etiqueta_anio_mes(ultimo_mes_producto)}</b>; los meses "
                "siguientes se calculan con la venta diaria (la venta LE cuadra exacta, la UB es aproximada). "
                "Se normaliza cuando termine la carga de <code>fact_acumulado_usuario</code>.")

    zona = st.pills("Zona", ["Todas", *zonas], default=sm.get_zona() or "Todas", key="le_zona",
                    label_visibility="collapsed")
    zona = None if zona in (None, "Todas") else zona
    if zona != sm.get_zona():
        sm.set_zona(zona)

    l = svc.get_lineas(corte.anio_mes, alcance.value, zona)
    periodo = f"{corte.etiqueta} · {'acumulado' if alcance is Alcance.ACUMULADO else 'mes'}"
    pie = f'<p class="foot">Las LE son el <b>{ui.pct(l.mix_venta)}</b> de la venta total.</p>'
    if not l.laboratorios:
        ui.html(ui.panel(f"Líneas estratégicas{' · ' + zona if zona else ''}", ui.bullet("Venta LE", l.total) + pie, periodo))
        return
    colores = {lab.laboratorio: ui.COLORES_LE[i % len(ui.COLORES_LE)] for i, lab in enumerate(l.laboratorios)}
    barra = "".join(f'<span style="flex:{max(lab.mix or 0, 0.001)};background:{colores[lab.laboratorio]}"></span>'
                    for lab in l.laboratorios)
    leyenda = "".join(f'<span><span class="dot" style="background:{colores[lab.laboratorio]}"></span>'
                      f'{ui.e(lab.laboratorio)} <b>{ui.pct(lab.mix, 0)}</b></span>' for lab in l.laboratorios)
    bloques = ""
    for lab in l.laboratorios:
        v = lab.venta
        bloques += (
            f'<div class="le"><div class="lehd"><span class="dot" style="background:{colores[lab.laboratorio]}"></span>'
            f'<b>{ui.e(lab.laboratorio)}</b>{ui.pill(v.cumplimiento)}</div>'
            f'<div class="lebig"><span class="num">{ui.money(v.actual)}</span><small>Ppto <b>{ui.money(v.presupuesto)}</b></small></div>'
            f'{ui.track(v.cumplimiento, thin=True)}'
            f'<div class="lest"><div><span>Mix</span><b>{ui.pct(lab.mix, 0)}</b></div>'
            f'<div><span>Crecimiento</span><b>{ui.delta(v.crecimiento)}</b></div>'
            f'<div><span>UB</span><b>{ui.money(lab.ub.actual)}</b><small>MB {ui.pct((lab.ub.actual or 0) / v.actual if v.actual else None)}</small></div></div></div>')
    c1, c2 = st.columns([1.1, 1])
    with c1:
        ui.html(ui.panel(f"Líneas estratégicas{' · ' + zona if zona else ''}", ui.bullet("Venta LE", l.total) + pie, periodo))
    with c2:
        ui.html(ui.panel("Mix por laboratorio", f'<div class="mixbar">{barra}</div><div class="mixleg">{leyenda}</div>'))
    ui.html(ui.panel("Por laboratorio", f'<div class="lab-grid">{bloques}</div>'))

    labs = [lab.laboratorio for lab in l.laboratorios]
    filas = [[f'<a href="{sm.url(tab="pdv", pdv=f.pdv)}" target="_self"><span class="cd2">{ui.e(f.pdv)}</span>{ui.e(f.nombre)}</a>',
              ui.pill(f.total.cumplimiento, sm=True),
              *[ui.pill(f.por_laboratorio[x].cumplimiento, sm=True) for x in labs]] for f in l.matriz]
    ui.html(ui.panel("PDV × laboratorio · cumplimiento",
                     ui.tabla(["PDV", "Total", *[ui.e(x) for x in labs]], filas, ["click"] * len(filas), "lemat"),
                     f"{len(filas)} PDV · peor primero"))
