"""Piezas HTML del diseño Ruta PDV. Funciones puras: entidades → HTML (escapado)."""
from __future__ import annotations

from collections.abc import Iterable, Sequence
from html import escape

import streamlit as st

from dashboard_farma.domain.entities import Metrica
from dashboard_farma.domain.services.kpi_calculator import Banda, banda
from dashboard_farma.domain.value_objects.date_range import MESES

BANDAS = {
    Banda.GE100: ("good", "✓", "≥100%"),
    Banda.B95: ("warn", "!", "95–100%"),
    Banda.B90: ("ser", "!!", "90–95%"),
    Banda.LT90: ("bad", "✕", "<90%"),
}
COLORES_LE = ["var(--le1)", "var(--le2)", "var(--le3)", "var(--le4)", "var(--prev)", "var(--s2)"]


def html(contenido: str) -> None:
    st.markdown(contenido, unsafe_allow_html=True)


# ---------------------------------------------------------------- formato
def money(v: float | None) -> str:
    if v is None:
        return "—"
    return f"${v / 1e6:,.2f}M" if abs(v) >= 1e6 else f"${v:,.0f}"


def money2(v: float | None) -> str:
    return "—" if v is None else f"${v:,.2f}"


def num(v: float | None) -> str:
    if v is None:
        return "—"
    return f"{v / 1e6:,.2f}M" if abs(v) >= 1e6 else f"{v:,.0f}"


def pct(v: float | None, d: int = 1) -> str:
    return "—" if v is None else f"{v * 100:.{d}f}%"


def compacto(v: float) -> str:
    a = abs(v)
    if a >= 1e6:
        return f"{v / 1e6:.1f}M"
    if a >= 1e4:
        return f"{v / 1e3:.0f}k"
    if a >= 1e3:
        return f"{v / 1e3:.1f}k"
    return f"{v:.0f}"


def e(s: object) -> str:
    return escape("" if s is None else str(s))


# ---------------------------------------------------------------- átomos
def pill(cumpl: float | None, sm: bool = False) -> str:
    extra = " sm" if sm else ""
    if cumpl is None:
        return f'<span class="pill na{extra}">s/ppto</span>'
    cls, g, _ = BANDAS[banda(cumpl)]
    return f'<span class="pill {cls}{extra}"><i>{g}</i>{pct(cumpl)}</span>'


def delta(g: float | None) -> str:
    if g is None:
        return '<span class="d na">—</span>'
    up = g >= 0
    return f'<span class="d {"up" if up else "dn"}">{"▲" if up else "▼"} {abs(g) * 100:.1f}%</span>'


def track(cumpl: float | None, thin: bool = False) -> str:
    """Barra tipo bullet: escala 0–120 %, marca fuerte en 100 % y tenue en 90 %."""
    escala = 1.2
    ancho = 0 if cumpl is None else max(0.0, min(cumpl, escala)) / escala * 100
    cls = BANDAS[banda(cumpl)][0] if cumpl is not None else "na"
    return (f'<div class="track{" thin" if thin else ""}"><div class="fill {cls}" style="width:{ancho:.1f}%"></div>'
            f'<div class="tk t90" style="left:{90 / escala:.2f}%"></div><div class="tk" style="left:{100 / escala:.2f}%"></div></div>')


def bullet(etiqueta: str, m: Metrica, *, fmt=money, etiqueta_ant: str = "vs año ant.", texto_ok: str = "Meta cumplida",
           texto_falta: str = "Faltan") -> str:
    faltante = m.faltante
    meta_der = (f"{texto_falta} <b>{fmt(faltante)}</b>" if faltante else texto_ok) if m.presupuesto else "Sin presupuesto"
    return f"""<div class="bul">
      <div class="row1"><span class="lab">{e(etiqueta)}</span>{pill(m.cumplimiento)}</div>
      <div class="row1"><span class="big">{fmt(m.actual)}</span><span>{delta(m.crecimiento)} <small style="color:var(--ink-3)">{etiqueta_ant}</small></span></div>
      {track(m.cumplimiento)}
      <div class="meta"><span>Ppto {fmt(m.presupuesto)}</span><span>{meta_der}</span></div>
    </div>"""


def panel(titulo: str, cuerpo: str, derecha: str = "") -> str:
    der = f"<span>{derecha}</span>" if derecha else ""
    return f'<div class="panel"><div class="ptitle">{e(titulo)}{der}</div>{cuerpo}</div>'


def nota(texto: str, tipo: str = "") -> None:
    html(f'<div class="note {tipo}">{texto}</div>')


# ---------------------------------------------------------------- bloques
def tabla_kpi(filas: Sequence[tuple[str, float | None, float | None, float | None, float | None, float | None, bool]]) -> str:
    """filas: (año, venta, ppto, ub, transacciones, ticket, es_actual)."""
    cab = "".join(f'<div class="h">{h}</div>' for h in ("", "Venta", "Ppto", "UB", "Tx", "Ticket"))
    cuerpo = ""
    for anio, venta, ppto, ub, tx, ticket, actual in filas:
        c = "v" if actual else "v dim"
        cuerpo += (f'<div class="l">{e(anio)}</div><div class="{c}">{money(venta)}</div><div class="{c}">{money(ppto)}</div>'
                   f'<div class="{c}">{money(ub)}</div><div class="{c}">{num(tx)}</div><div class="{c}">{money2(ticket)}</div>')
    return f'<div class="kt">{cab}{cuerpo}</div>'


def distribucion(dist: dict[Banda, int]) -> str:
    total = sum(dist.values()) or 1
    barra = "".join(f'<span class="{BANDAS[b][0]}" style="flex:{n}" title="{BANDAS[b][2]}: {n}"></span>'
                    for b, n in dist.items() if n)
    leyenda = "".join(
        f'<div class="lgband"><span><span class="pill {BANDAS[b][0]} sm"><i>{BANDAS[b][1]}</i>{BANDAS[b][2]}</span></span>'
        f'<b>{n}<small style="color:var(--ink-3);font-weight:400;font-size:12px"> · {n / total:.0%}</small></b></div>'
        for b, n in dist.items())
    return f'<div class="dist">{barra}</div><div class="legend4">{leyenda}</div>'


def lista_pdv(items: Iterable[tuple[str, str, str, str, str]]) -> str:
    """items: (href, código, nombre, subtítulo, html_derecha)."""
    filas = "".join(
        f'<a class="item" href="{href}" target="_self"><span class="cd">{e(cd)}</span>'
        f'<span class="nm"><b>{e(nm)}</b><small>{e(sub)}</small></span><span class="rt">{der}</span></a>'
        for href, cd, nm, sub, der in items)
    return f'<div class="list">{filas or "<div class=empty>Sin resultados</div>"}</div>'


def tabla(cabeceras: Sequence[str], filas: Sequence[Sequence[str]], clases: Sequence[str] | None = None,
          clase_tabla: str = "") -> str:
    th = "".join(f"<th>{h}</th>" for h in cabeceras)
    tr = "".join(f'<tr class="{(clases or [""] * len(filas))[i]}">' + "".join(f"<td>{c}</td>" for c in f) + "</tr>"
                 for i, f in enumerate(filas))
    return f'<div class="tw"><table class="{clase_tabla}"><thead><tr>{th}</tr></thead><tbody>{tr}</tbody></table></div>'


def sparkline(valores: Sequence[float | None], color: str = "var(--s1)") -> str:
    pts = [(i, v) for i, v in enumerate(valores) if v is not None]
    if len(pts) < 2:
        return ""
    w, h = 150, 26
    vmax = max(v for _, v in pts) or 1
    vmin = min(v for _, v in pts)
    rango = (vmax - vmin) or 1
    n = max(len(valores) - 1, 1)
    xy = " ".join(f"{i / n * w:.1f},{h - (v - vmin) / rango * (h - 4) - 2:.1f}" for i, v in pts)
    ux, uy = xy.split(" ")[-1].split(",")
    return (f'<svg class="spk" viewBox="0 0 {w} {h}"><polyline points="{xy}" fill="none" stroke="{color}" '
            f'stroke-width="2" stroke-linejoin="round"/><circle cx="{ux}" cy="{uy}" r="2.5" fill="{color}"/></svg>')


def grafico_lineas(etiquetas: Sequence[str], series: Sequence[tuple[str, Sequence[float | None], str, bool]],
                   *, marcar: int | None = None) -> str:
    """series: (nombre, valores, color, punteada). SVG responsive con tooltips nativos."""
    W, H, ml, mr, mt, mb = 600, 230, 44, 10, 14, 26
    vals = [v for _, vs, _, _ in series for v in vs if v is not None]
    if not vals:
        return '<div class="empty">Sin datos para graficar</div>'
    vmax = max(vals) * 1.08 or 1
    n = len(etiquetas)
    x = lambda i: ml + (W - ml - mr) * (i / (n - 1) if n > 1 else 0.5)
    y = lambda v: mt + (H - mt - mb) * (1 - v / vmax)
    g = ""
    for k in range(5):
        v = vmax * k / 4
        g += f'<line class="gl" x1="{ml}" x2="{W - mr}" y1="{y(v):.1f}" y2="{y(v):.1f}"/>'
        g += f'<text x="{ml - 6}" y="{y(v) + 4:.1f}" text-anchor="end">{compacto(v)}</text>'
    for i, et in enumerate(etiquetas):
        peso = ' class="lbl"' if i == marcar else ""
        g += f'<text x="{x(i):.1f}" y="{H - 6}" text-anchor="middle"{peso}>{e(et)}</text>'
    if marcar is not None:
        g += f'<line x1="{x(marcar):.1f}" x2="{x(marcar):.1f}" y1="{mt}" y2="{H - mb}" stroke="var(--ink-3)" stroke-dasharray="2 3"/>'
    for nombre, vs, color, punteada in series:
        tramos, actual = [], []
        for i, v in enumerate(vs):
            if v is None:
                if actual:
                    tramos.append(actual)
                actual = []
            else:
                actual.append((i, v))
        if actual:
            tramos.append(actual)
        dash = ' stroke-dasharray="5 4"' if punteada else ""
        for t in tramos:
            pts = " ".join(f"{x(i):.1f},{y(v):.1f}" for i, v in t)
            g += f'<polyline points="{pts}" fill="none" stroke="{color}" stroke-width="2.2" stroke-linejoin="round"{dash}/>'
            for i, v in t:
                g += (f'<circle cx="{x(i):.1f}" cy="{y(v):.1f}" r="3" fill="{color}">'
                      f'<title>{e(nombre)} · {e(etiquetas[i])}: {money(v)}</title></circle>')
    leyenda = "".join(
        f'<span><i style="background:{c};{"opacity:.7" if p else ""}"></i>{e(nm)}</span>' for nm, _, c, p in series)
    return (f'<div class="lgline">{leyenda}</div><div class="chart"><svg viewBox="0 0 {W} {H}" '
            f'preserveAspectRatio="xMidYMid meet">{g}</svg></div>')


def etiqueta_mes(anio_mes: int) -> str:
    return MESES[anio_mes % 100 - 1]
