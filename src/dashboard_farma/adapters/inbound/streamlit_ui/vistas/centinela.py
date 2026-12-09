"""Plan Centinela: descuento permanente en un grupo de PDV para frenar a la competencia nueva."""
from __future__ import annotations

import streamlit as st

from dashboard_farma.domain.value_objects import Corte, etiqueta_anio_mes
from dashboard_farma.domain.value_objects.date_range import MESES

from .. import state_manager as sm
from ..components import charts, ui
from ..components.layout import tarjeta
from ..services import comercial as svc


def _rango(meses: list[int]) -> str:
    if not meses:
        return "—"
    a, b = MESES[meses[0] % 100 - 1], MESES[meses[-1] % 100 - 1]
    return a if a == b else f"{a}–{b}"


def _pts(a: float | None, b: float | None) -> str:
    if a is None or b is None:
        return '<span class="pts na">—</span>'
    d = (b - a) * 100
    return f'<span class="pts {"up" if d >= 0 else "dn"}">{"+" if d >= 0 else "−"}{abs(d):.1f} pts</span>'


def _f1(x: float) -> str:
    return f"{'+' if x >= 0 else '−'}{abs(x) * 100:.1f}"


def render(corte: Corte, tema: str) -> None:
    plan = svc.get_centinela(corte.anio_mes, sm.get_inicio_centinela())
    if plan is None:
        ui.nota("No hay grupo Centinela configurado o no tiene ventas en el año del corte. "
                "Se define en el <code>.env</code> con <code>APP_CENTINELA_PDV</code>.", "warn")
        return
    a, b = plan.antes, plan.despues
    ra, rb = _rango(plan.meses_antes), _rango(plan.meses_despues)
    anio_ant = plan.anio - 1

    c_tit, c_ini = st.columns([4, 1], vertical_alignment="bottom")
    c_tit.html(f'<div class="hdblock"><p class="sub"><span class="chip">{len(plan.filas)} PDV</span> '
               f'{ui.e(" · ".join(plan.zonas))}. Descuento permanente desde '
               f'{MESES[plan.inicio % 100 - 1]} para frenar a la competencia nueva: el objetivo es mejorar las '
               f'transacciones y recuperar el volumen de ventas.</p></div>')
    if plan.inicios_posibles:
        ini = c_ini.selectbox("Descuento desde", plan.inicios_posibles, index=plan.inicios_posibles.index(plan.inicio),
                              format_func=etiqueta_anio_mes, key=f"cent_ini_{plan.inicio}")
        if ini != plan.inicio:
            sm.set_inicio_centinela(ini)
            st.rerun()

    def fila(nombre: str, fa: str, fb: str, cambio: str) -> str:
        return f'<div class="l">{nombre}</div><div>{fa}</div><div>{fb}</div><div>{cambio}</div>'

    crec_prom = (b.venta_promedio_mes / a.venta_promedio_mes - 1
                 if a.venta_promedio_mes and b.venta_promedio_mes else None)
    tabla = (f'<div class="ct"><div class="h" style="text-align:left">vs {anio_ant}</div><div class="h">{ra}</div>'
             f'<div class="h">{rb}</div><div class="h">Cambio</div>'
             + fila("Transacciones", ui.delta(a.crec_transacciones), ui.delta(b.crec_transacciones), _pts(a.crec_transacciones, b.crec_transacciones))
             + fila("Venta", ui.delta(a.crec_venta), ui.delta(b.crec_venta), _pts(a.crec_venta, b.crec_venta))
             + fila("Ticket", ui.delta(a.crec_ticket), ui.delta(b.crec_ticket), _pts(a.crec_ticket, b.crec_ticket))
             + fila("Margen UB", ui.pct(a.margen), ui.pct(b.margen), _pts(a.margen, b.margen))
             + fila("Venta prom. mensual", ui.money(a.venta_promedio_mes), ui.money(b.venta_promedio_mes), ui.delta(crec_prom))
             + "</div>")
    lectura = []
    if a.crec_transacciones is not None and b.crec_transacciones is not None:
        dt = b.crec_transacciones - a.crec_transacciones
        juicio = ("el descuento está recuperando clientes" if dt >= 0.02 else
                  "siguen perdiendo clientes" if dt <= -0.02 else "sin cambio claro")
        lectura.append(f"Transacciones: de <b>{_f1(a.crec_transacciones)}%</b> a <b>{_f1(b.crec_transacciones)}%</b> vs {anio_ant} ({juicio}).")
    if a.crec_venta is not None and b.crec_venta is not None:
        lectura.append(f"Venta: de <b>{_f1(a.crec_venta)}%</b> a <b>{_f1(b.crec_venta)}%</b> vs {anio_ant}.")
    if a.margen is not None and b.margen is not None:
        dm = b.margen - a.margen
        lectura.append(f"Margen UB: <b>{'+' if dm >= 0 else '−'}{abs(dm) * 100:.1f} pts</b> ({ui.pct(a.margen)} → {ui.pct(b.margen)}); "
                       f"en {anio_ant} el mismo grupo pasó de {ui.pct(a.margen_anterior)} a {ui.pct(b.margen_anterior)}.")
    cuerpo = tabla + (f'<p class="lect">{"<br>".join(lectura)}</p>' if lectura else "")

    c1, c2 = st.columns([1.5, 1])
    with c1:
        ui.html(ui.panel("Antes vs después del descuento", cuerpo,
                         f"{len(plan.filas)} PDV · real a {etiqueta_anio_mes(plan.meses_despues[-1] if plan.meses_despues else plan.inicio)}"))
    with c2:
        if plan.mes_curso:
            cuerpo_mes = (f'<div class="stats"><div><span>Venta proyectada</span><b>{ui.money(plan.venta_proyectada)}</b></div>'
                          f'<div><span>Ppto del mes</span><b>{ui.money(plan.ppto_mes_curso)}</b></div>'
                          f'<div><span>Cumplimiento</span><b>{ui.pct(plan.cumplimiento_mes_curso)}</b></div>'
                          f'<div><span>PDV bajo 95%</span><b>{plan.bajo_95} de {len(plan.filas)}</b></div></div>')
            ui.html(ui.panel(f"{etiqueta_anio_mes(plan.mes_curso)} proyectado", cuerpo_mes, f"datos al día {plan.dia_curso}"))
        ui.html(ui.panel("Resumen del año", ui.bullet("Venta del grupo", plan.venta_anio),
                         f"ene–{MESES[(plan.meses_despues or plan.meses_antes)[-1] % 100 - 1]} {plan.anio}"))

    with tarjeta("Evolución mensual · grupo Centinela", f"el descuento rige desde {MESES[plan.inicio % 100 - 1]}", key="cent_g"):
        idx = plan.inicio % 100 - 1
        charts.linea_mensual(
            [MESES[p.anio_mes % 100 - 1] for p in plan.serie],
            [charts.Serie(str(plan.anio), [None if p.es_parcial else p.venta for p in plan.serie], "s1",
                          proyectado={i: p.venta_proyectada for i, p in enumerate(plan.serie) if p.venta_proyectada}),
             charts.Serie(str(anio_ant), [p.anterior for p in plan.serie], "prev"),
             charts.Serie("Ppto", [p.ppto for p in plan.serie], "ink-3", punteada=True)],
            tema=tema, marcar=idx, texto_marca=" inicio del descuento", key="g_cent")

    filas = [[f'<a href="{sm.url(tab="pdv", pdv=f.pdv)}" target="_self"><span class="cd2">{ui.e(f.pdv)}</span>{ui.e(f.nombre)}</a>',
              ui.delta(f.antes.crec_transacciones), ui.delta(f.despues.crec_transacciones),
              ui.delta(f.antes.crec_venta), ui.delta(f.despues.crec_venta),
              f'{ui.pct(f.despues.margen)}<small>antes {ui.pct(f.antes.margen)}</small>',
              ui.pill(f.cumplimiento_mes_curso, sm=True) if plan.mes_curso else "—"] for f in plan.filas]
    cab = ["PDV", f"Trans. {ra}", f"Trans. {rb}", f"Venta {ra}", f"Venta {rb}", "Margen UB",
           f"Cumpl. {etiqueta_anio_mes(plan.mes_curso)}" if plan.mes_curso else "Cumpl."]
    ui.html(ui.panel("Por PDV", ui.tabla(cab, filas, ["click"] * len(filas)) +
                     f'<p class="hint">Variaciones sobre meses comparables con {anio_ant}; ordenado de menor a mayor cumplimiento.</p>',
                     f"cambio vs {anio_ant} · toca para ver el detalle"))

