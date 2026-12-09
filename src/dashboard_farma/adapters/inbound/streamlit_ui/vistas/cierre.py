"""Pestaña Cierre: proyección del mes de corte a fin de mes."""
from __future__ import annotations

import streamlit as st

from dashboard_farma.domain.entities import Metrica
from dashboard_farma.domain.value_objects import Alcance, Corte

from .. import state_manager as sm
from ..components import ui
from ..services import comercial as svc


def render(corte: Corte, alcance: Alcance, zonas: list[str]) -> None:
    c = svc.get_cierre(corte.anio_mes)
    if alcance is Alcance.ACUMULADO:
        ui.nota("El cierre siempre se calcula sobre el mes de corte.")
    if c.dias_transcurridos == 0:
        ui.nota(f"{c.corte_etiqueta} aún no tiene ventas; solo hay presupuesto.", "warn")
        return
    estado = (f"Día {c.dias_transcurridos} de {c.dias_totales} · faltan {c.dias_restantes} días"
              if c.en_curso else f"Mes cerrado ({c.dias_totales} días)")

    t = c.total
    proy = Metrica(t.proyeccion, t.venta.presupuesto, None)
    req = c.venta_diaria_requerida(t)
    cuerpo = (ui.bullet("Venta proyectada", proy, etiqueta_ant="", texto_ok="Llegaría a la meta", texto_falta="Quedaría corto por")
              + f'<div class="stats"><div><span>Venta a la fecha</span><b>{ui.money(t.venta.actual)}</b></div>'
                f'<div><span>Cumplimiento a la fecha</span><b>{ui.pct(t.venta.cumplimiento)}</b></div>'
                f'<div><span>UB proyectada</span><b>{ui.money(t.proyeccion_ub)}</b></div>'
                f'<div><span>Venta diaria necesaria</span><b>{ui.money(req) if req else "—"}</b></div></div>')
    filas = [[ui.e(z.nombre), ui.money(z.venta.actual), ui.money(z.proyeccion), ui.money(z.venta.presupuesto),
              ui.pill(z.cumplimiento_proyectado), ui.money(c.venta_diaria_requerida(z))] for z in c.zonas]
    c1, c2 = st.columns([1, 1.4])
    with c1:
        ui.html(ui.panel(f"Cierre {c.corte_etiqueta}", cuerpo, estado))
    with c2:
        ui.html(ui.panel("Proyección por zona", ui.tabla(["Zona", "A la fecha", "Proyección", "Ppto", "Cumpl proy", "Diaria nec."], filas)))

    zona = st.pills("Zona", ["Todas", *zonas], default=sm.get_zona() or "Todas", key="cierre_zona",
                    label_visibility="collapsed")
    zona = None if zona in (None, "Todas") else zona
    if zona != sm.get_zona():
        sm.set_zona(zona)
    pdvs = [p for p in c.pdvs if zona is None or p.zona == zona]
    riesgo = sum(1 for p in pdvs if (p.cumplimiento_proyectado or 0) < 1 and p.venta.presupuesto)
    filas = [[f'<a href="{sm.url(tab="pdv", pdv=p.pdv)}" target="_self"><span class="cd2">{ui.e(p.pdv)}</span>{ui.e(p.nombre)}</a>',
              ui.money(p.venta.actual), ui.money(p.proyeccion), ui.pill(p.cumplimiento_proyectado, sm=True),
              ui.money(c.venta_diaria_requerida(p))] for p in pdvs]
    ui.html(ui.panel("PDV · peor proyección primero",
                     ui.tabla(["PDV", "A la fecha", "Proyección", "Cumpl proy", "Diaria nec."], filas, ["click"] * len(filas)),
                     f"{riesgo} de {len(pdvs)} no llegan"))
