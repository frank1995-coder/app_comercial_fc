"""Pareto LE: PDV que suman el 80 % de la brecha de su zona en las líneas bajo mínimo; grupo fijo al día base."""
from __future__ import annotations

import streamlit as st

from dashboard_farma.domain.value_objects import Corte

from .. import state_manager as sm
from ..components import charts, ui
from ..components.layout import tarjeta
from ..services import comercial as svc


def _pillm(c: float | None, mn: float, sm_: bool = True) -> str:
    if c is None:
        return '<span class="pill na">—</span>'
    cls = "good" if c >= mn else "warn" if c >= mn - 0.05 else "bad"
    return f'<span class="pill {"sm " if sm_ else ""}{cls}">{ui.pct(c)}</span>'


def _pp(a: float | None, b: float | None) -> str:
    if a is None or b is None:
        return ""
    d = (a - b) * 100
    if abs(d) < 0.05:
        return '<span class="d na">= 0.0 pp</span>'
    return f'<span class="d {"up" if d > 0 else "dn"}">{"▲" if d > 0 else "▼"} {abs(d):.1f} pp</span>'


def render(corte: Corte, tema: str) -> None:
    p = svc.get_pareto(corte.anio_mes)
    if p is None or not p.grupos:
        ui.nota(f"{corte.etiqueta}: no hay venta diaria de líneas estratégicas o ninguna zona está bajo su mínimo. "
                "El Pareto se arma con el mes en curso.", "warn" if p is None else "")
        return
    zonas = sorted({g.zona for g in p.grupos})
    hoy = "hoy" if p.dia_actual == p.dia_base else f"día {p.dia_actual}"
    ui.html(f'<div class="hdblock"><p class="sub">Pareto de PDV que más afectan '
            f'a su zona en las líneas bajo mínimo: los que suman el {p.corte_pareto:.0%} de la brecha en $ al día '
            f'{p.dia_base}. El grupo queda fijo para medir su mejora día a día (cumplimiento proyectado a fin de mes).</p></div>')
    if not p.grupo_fijo:
        ui.nota(f"Vamos en el día {p.dia_actual}: el grupo se fija el día {p.dia_fijacion}. Hasta entonces se recalcula "
                "cada día con la venta más reciente.")

    zona = st.pills("Zona", ["Todas", *zonas], default=sm.get_zona() if sm.get_zona() in zonas else "Todas",
                    key="par_zona", label_visibility="collapsed")
    zona = None if zona in (None, "Todas") else zona
    if zona != sm.get_zona():
        sm.set_zona(zona)

    if zona is None:
        n = sum(len(g.pdvs) for g in p.grupos)
        ok = sum(g.cumplen for g in p.grupos)
        mej = sum(g.mejoraron for g in p.grupos)
        stats = (f'<div class="stats" style="grid-template-columns:repeat(4,1fr)"><div><span>PDV en seguimiento (zona-línea)</span><b>{n}</b></div>'
                 f'<div><span>Ya cumplen su mínimo</span><b>{ok}</b></div><div><span>Mejoraron vs día {p.dia_base}</span><b>{mej}</b></div>'
                 f'<div><span>Zonas con grupo</span><b>{len(zonas)}</b></div></div>')
        filas = [[f'<a href="{sm.url(zona=g.zona)}" target="_self"><span class="cd2">{ui.e(g.zona)}</span>{ui.e(g.laboratorio)}'
                  f'<small>mín. {g.minimo:.0%} · {len(g.pdvs)} PDV</small></a>',
                  _pillm(g.grupo_base, g.minimo), f'{_pillm(g.grupo_hoy, g.minimo)}<small>{_pp(g.grupo_hoy, g.grupo_base)}</small>',
                  f'{_pillm(g.zona_hoy, g.minimo)}<small>base {ui.pct(g.zona_base)}</small>', f"{g.cumplen} de {len(g.pdvs)}"]
                 for g in p.grupos]
        tabla = ui.tabla(["Zona · línea", "Grupo base", "Grupo hoy", "Zona hoy", "PDV que cumplen"], filas, ["click"] * len(filas))
        ui.html(ui.panel("Seguimiento por zona y línea", stats + tabla +
                         '<p class="hint">Grupo = suma de los PDV del Pareto en esa línea. Toca una fila para ver los PDV de la zona.</p>',
                         f"base día {p.dia_base} → {hoy}"))
        return

    gz = [g for g in p.grupos if g.zona == zona]
    dias = [f"día {d}" for d in range(p.dia_base, p.dia_actual + 1)]
    cols = st.columns(min(len(gz), 3))
    for i, g in enumerate(gz):
        with cols[i % len(cols)]:
            with tarjeta(f"{g.laboratorio}", f"mín. {g.minimo:.0%} · {len(g.pdvs)} PDV", key=f"par_{zona}_{g.laboratorio}"):
                ui.html(f'<div class="lebig"><span class="num">{ui.pct(g.grupo_hoy)}</span>{_pillm(g.grupo_hoy, g.minimo, False)}</div>'
                        f'{ui.track(g.grupo_hoy, thin=True)}'
                        f'<div class="pgrow"><span>Grupo: día {p.dia_base} <b>{ui.pct(g.grupo_base)}</b> → {hoy} <b>{ui.pct(g.grupo_hoy)}</b></span>{_pp(g.grupo_hoy, g.grupo_base)}</div>'
                        f'<div class="pgrow"><span>{ui.e(zona)} (toda la zona): <b>{ui.pct(g.zona_base)}</b> → <b>{ui.pct(g.zona_hoy)}</b></span>{_pp(g.zona_hoy, g.zona_base)}</div>'
                        f'<div class="pgrow"><span>Ya cumplen el mínimo: <b>{g.cumplen} de {len(g.pdvs)}</b> · mejoraron: <b>{g.mejoraron}</b></span></div>')
                if len(g.tendencia) > 1:
                    charts.tendencia(g.tendencia, dias, minimo=g.minimo, tema=tema, key=f"t_{zona}_{g.laboratorio}")

    labs = [g.laboratorio for g in gz]
    minimos = {g.laboratorio: g.minimo for g in gz}
    filas = []
    for f in [f for f in p.filas if f.zona == zona]:
        celdas = []
        for lab in labs:
            c = f.por_laboratorio.get(lab)
            celdas.append('<span class="pill na">—</span>' if c is None else
                          f'{_pillm(c.hoy, minimos[lab])}<small>base {ui.pct(c.base, 0)}</small>')
        filas.append([f'<a href="{sm.url(tab="pdv", pdv=f.pdv)}" target="_self"><span class="cd2">{ui.e(f.pdv)}</span>{ui.e(f.nombre)}</a>',
                      *celdas, ui.money(f.falta) if f.falta > 0 else '<span class="pill sm good">✓</span>'])
    cab = ["PDV", *[f"{ui.e(l)}<br>mín. {minimos[l]:.0%}" for l in labs], "Falta p/ mín. ($)"]
    ui.html(ui.panel("PDV del grupo", ui.tabla(cab, filas, ["click"] * len(filas), "lemat") +
                     '<p class="hint">Ordenado por la venta proyectada que aún falta para llegar a los mínimos. Toca un PDV para ver su detalle.</p>',
                     f"{len(filas)} PDV · cumplimiento {hoy} y valor del día {p.dia_base}"))
