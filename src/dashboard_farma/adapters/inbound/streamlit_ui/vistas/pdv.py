"""Puntos de venta: buscador + listado en grilla, y detalle de un PDV."""
from __future__ import annotations

import streamlit as st

from dashboard_farma.domain.value_objects import Alcance, Corte

from .. import state_manager as sm
from ..components import charts, ui
from ..components.layout import encabezado, tarjeta
from ..services import comercial as svc

ORDEN_ETIQUETAS = {"cumplimiento": "Cumplimiento", "venta": "Venta", "crecimiento": "Crecimiento", "codigo": "Código"}


def periodo_txt(corte: Corte, alcance: Alcance) -> str:
    return f"{corte.etiqueta} · {'acumulado' if alcance is Alcance.ACUMULADO else 'mes'}"


def render(corte: Corte, alcance: Alcance, zonas: list[str]) -> None:
    pdv = sm.get_pdv()
    if pdv:
        _detalle(pdv, corte, alcance)
    else:
        _lista(corte, alcance, zonas)


def _lista(corte: Corte, alcance: Alcance, zonas: list[str]) -> None:
    pdvs = svc.get_resumen_pdvs(corte.anio_mes, alcance.value)

    c_busq, c_orden = st.columns([2, 1.3], vertical_alignment="bottom")
    q = c_busq.text_input("Buscar", value=sm.get_busqueda(), placeholder="Buscar por código, nombre o zona",
                          key="busq", label_visibility="collapsed")
    if q != sm.get_busqueda():
        sm.set_busqueda(q)
    orden = c_orden.segmented_control("Ordenar por", list(ORDEN_ETIQUETAS), default=sm.get_orden(),
                                      format_func=ORDEN_ETIQUETAS.get, key="pdv_orden", label_visibility="collapsed")
    if orden and orden != sm.get_orden():
        sm.set_orden(orden)

    zona = st.pills("Zona", ["Todas", *zonas], default=sm.get_zona() or "Todas", key="pdv_zona",
                    label_visibility="collapsed")
    zona = None if zona in (None, "Todas") else zona
    if zona != sm.get_zona():
        sm.set_zona(zona)

    texto = q.strip().lower()
    filtrados = [p for p in pdvs
                 if (zona is None or p.zona == zona)
                 and (not texto or texto in f"{p.pdv} {p.nombre} {p.zona}".lower())]
    claves = {
        "cumplimiento": lambda p: (p.venta.cumplimiento is None, p.venta.cumplimiento or 0),
        "venta": lambda p: -(p.venta.actual or 0),
        "crecimiento": lambda p: (p.venta.crecimiento is None, p.venta.crecimiento or 0),
        "codigo": lambda p: p.pdv,
    }
    filtrados.sort(key=claves[sm.get_orden()])

    con_ppto = [p for p in filtrados if p.venta.cumplimiento is not None]
    bajo = sum(1 for p in con_ppto if p.venta.cumplimiento < 1)
    ui.html(f'<div class="cnt">{len(filtrados)} PDV · {bajo} bajo presupuesto · {periodo_txt(corte, alcance)}</div>')
    ui.html(ui.lista_pdv(
        (sm.url(pdv=p.pdv, tab="pdv"), p.pdv, p.nombre, f"{p.zona} · {ui.money(p.venta.actual)}",
         f"{ui.pill(p.venta.cumplimiento)}{ui.delta(p.venta.crecimiento)}")
        for p in filtrados))


def _detalle(pdv: str, corte: Corte, alcance: Alcance) -> None:
    d = svc.get_detalle_pdv(pdv, corte.anio_mes, alcance.value)
    ui.html(f'<a class="back" href="{sm.url(pdv=None)}" target="_self">← Todos los PDV</a>')
    if d is None:
        ui.nota(f"No se encontró el PDV <b>{ui.e(pdv)}</b>.", "warn")
        return
    r = d.resumen
    ui.html(f'<div class="hdblock"><div class="h1"><span class="code">{ui.e(r.pdv)}</span>{ui.e(r.nombre)}</div>'
            f'<p class="sub">{ui.e(r.zona)} · {ui.e(r.region or "")} · MB {ui.pct(r.margen)}</p></div>')
    periodo = periodo_txt(corte, alcance)

    c1, c2 = st.columns([1, 1.25])
    with c1:
        ui.html(ui.panel("Cumplimiento", ui.bullet("Venta", r.venta) + ui.bullet("Utilidad bruta", r.ub), periodo))
    with c2:
        filas = [
            (str(corte.anio), r.venta.actual, r.venta.presupuesto, r.ub.actual, r.transacciones.actual, r.ticket.actual, True),
            (str(corte.anio - 1), r.venta.anterior, None, r.ub.anterior, r.transacciones.anterior, r.ticket.anterior, False),
        ]
        pie = (f'<p class="foot">Ticket promedio {ui.money2(r.ticket.actual)} {ui.delta(r.ticket.crecimiento)} · '
               f'Transacciones {ui.delta(r.transacciones.crecimiento)}</p>')
        ui.html(ui.panel("Indicadores", ui.tabla_kpi(filas) + pie, periodo))

    with tarjeta("Mes a mes", str(corte.anio), key="det_mes"):
        series = st.pills("Series", ["Venta", "Ppto", "Año ant.", "UB"], default=["Venta", "Ppto", "Año ant."],
                          selection_mode="multi", key="det_series", label_visibility="collapsed")
        defs = {
            "Venta": charts.Serie("Venta", [None if p.es_parcial else p.venta for p in d.serie], "s1",
                                  proyectado={i: p.venta_proyectada for i, p in enumerate(d.serie)
                                              if p.es_parcial and p.venta_proyectada}),
            "Ppto": charts.Serie("Ppto", [p.ppto for p in d.serie], "ink-3", punteada=True),
            "Año ant.": charts.Serie(f"{corte.anio - 1}", [p.anterior for p in d.serie], "prev2"),
            "UB": charts.Serie("UB", [p.ub for p in d.serie], "s2"),
        }
        charts.linea_mensual([ui.etiqueta_mes(p.anio_mes) for p in d.serie], [defs[n] for n in (series or ["Venta"])],
                             tema=sm.get_tema(), marcar=corte.mes - 1, key="g_det")
        if any(p.es_parcial for p in d.serie):
            ui.html('<p class="hint">El punto hueco es la proyección del mes en curso (venta ÷ días transcurridos × días del mes).</p>')

    c3, c4 = st.columns([1.25, 1])
    with c3:
        filas_m = [[ui.etiqueta_mes(p.anio_mes), ui.money(p.venta), ui.money(p.ppto), ui.pill(p.cumplimiento, sm=True),
                    ui.delta(p.crecimiento), ui.num(p.transacciones)] for p in d.serie]
        clases = ["sel" if p.anio_mes == corte.anio_mes else ("fut" if p.es_futuro else "") for p in d.serie]
        ui.html(ui.panel("Detalle mensual", ui.tabla(["Mes", "Venta", "Ppto", "Cumpl", "Crec", "Tx"], filas_m, clases)))
    with c4:
        if d.lineas:
            ui.html(ui.panel("Líneas estratégicas", "".join(bloque_linea(i, l) for i, l in enumerate(d.lineas)), periodo))


def bloque_linea(i: int, l) -> str:
    color = ui.COLORES_LE[i % len(ui.COLORES_LE)]
    return (f'<div class="le"><div class="lehd"><span class="dot" style="background:{color}"></span><b>{ui.e(l.laboratorio)}</b>'
            f'{ui.pill(l.venta.cumplimiento)}</div><div class="lebig"><span class="num">{ui.money(l.venta.actual)}</span>'
            f'<small>Ppto <b>{ui.money(l.venta.presupuesto)}</b></small></div>{ui.track(l.venta.cumplimiento, thin=True)}</div>')
