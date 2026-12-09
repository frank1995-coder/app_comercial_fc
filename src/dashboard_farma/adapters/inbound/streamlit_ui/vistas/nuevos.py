"""Pestaña Nuevos: PDV que abrieron en los últimos 12 meses."""
from __future__ import annotations

from dashboard_farma.domain.services.kpi_calculator import cumplimiento, sumar
from dashboard_farma.domain.value_objects import Alcance, Corte, etiqueta_anio_mes

from .. import state_manager as sm
from ..components import ui
from ..services import comercial as svc


def render(corte: Corte, alcance: Alcance, zonas: list[str]) -> None:
    nuevos = svc.get_nuevos(corte.anio_mes, alcance.value)
    if not nuevos:
        ui.nota("No hay PDV que hayan abierto en los 12 meses anteriores al corte.")
        return
    venta = sumar(n.resumen.venta.actual for n in nuevos)
    ppto = sumar(n.resumen.venta.presupuesto for n in nuevos)
    ok = sum(1 for n in nuevos if (n.resumen.venta.cumplimiento or 0) >= 1)
    cuerpo = (f'<div class="stats"><div><span>PDV nuevos</span><b>{len(nuevos)}</b></div>'
              f'<div><span>Cumplen presupuesto</span><b>{ok}</b></div>'
              f'<div><span>Venta del periodo</span><b>{ui.money(venta)}</b></div>'
              f'<div><span>Cumplimiento conjunto</span><b>{ui.pct(cumplimiento(venta, ppto))}</b></div></div>')
    ui.html(ui.panel("Aperturas recientes", cuerpo, corte.etiqueta))

    items = []
    for n in nuevos:
        r = n.resumen
        sub = f"{r.zona} · abrió {etiqueta_anio_mes(n.primer_mes)} · {n.meses_abierto} meses"
        der = (f'{ui.pill(r.venta.cumplimiento)}<span class="lv">prom/mes <b>{ui.money(n.venta_promedio)}</b></span>'
               f'{ui.sparkline(n.serie)}')
        items.append((sm.url(tab="pdv", pdv=r.pdv), r.pdv, r.nombre, sub, der))
    ui.html(ui.lista_pdv(items))
