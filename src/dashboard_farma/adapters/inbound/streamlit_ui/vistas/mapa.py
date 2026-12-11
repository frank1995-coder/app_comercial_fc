"""Mapa 3D: una columna por bodega; la altura y el color salen del cumplimiento de su PDV.

Al pasar el mouse muestra los datos del PDV (venta, presupuesto, cumplimiento, crecimiento, UB, Tx, ticket).
Usa pydeck (deck.gl), que viene con Streamlit; el mapa base es de CARTO y no pide token.
"""
from __future__ import annotations

import pandas as pd
import pydeck as pdk
import streamlit as st

from dashboard_farma.domain.services.kpi_calculator import Banda, banda
from dashboard_farma.domain.value_objects import Alcance, Corte

from .. import state_manager as sm
from ..components import ui
from ..services import comercial as svc
from .pdv import periodo_txt

COLOR = {  # RGBA por banda de cumplimiento de venta (mismas bandas del tablero)
    Banda.GE100: [22, 163, 74, 215],
    Banda.B95: [234, 179, 8, 215],
    Banda.B90: [249, 115, 22, 215],
    Banda.LT90: [220, 38, 38, 215],
    None: [148, 163, 184, 190],
}
ALTURA = {"venta": "Venta", "cumpl": "Cumplimiento", "crec": "Crecimiento"}

TOOLTIP = {
    "html": (
        "<div style='font-size:13px;line-height:1.45'>"
        "<b style='font-size:14px'>{pdv} · {nombre}</b><br/>"
        "<span style='opacity:.75'>{zona} · bodega {codigo}</span><hr style='margin:4px 0;opacity:.3'/>"
        "Venta <b>{venta_txt}</b> · Ppto {ppto_txt}<br/>"
        "Cumplimiento <b>{cumpl_txt}</b> · Crec. {crec_txt}<br/>"
        "UB {ub_txt} · Cumpl UB {cumpl_ub_txt} · MB {mb_txt}<br/>"
        "Tx {tx_txt} · Ticket {ticket_txt}</div>"
    ),
    "style": {"backgroundColor": "rgba(15,23,42,.92)", "color": "white", "borderRadius": "8px", "padding": "8px 10px"},
}


def _datos(corte: Corte, alcance: Alcance, zona: str | None) -> pd.DataFrame:
    pdvs = {p.pdv: p for p in svc.get_resumen_pdvs(corte.anio_mes, alcance.value)}
    filas = []
    for u in svc.get_ubicaciones():
        p = pdvs.get(u.pdv)
        if p is None or (zona and p.zona != zona):
            continue
        v = p.venta
        filas.append({
            "codigo": u.codigo, "pdv": p.pdv, "nombre": p.nombre, "zona": p.zona or "—",
            "lat": u.latitud, "lon": u.longitud,
            "venta": v.actual or 0.0, "cumpl": v.cumplimiento, "crec": v.crecimiento,
            "color": COLOR[banda(v.cumplimiento) if v.cumplimiento is not None else None],
            "venta_txt": ui.money2(v.actual), "ppto_txt": ui.money2(v.presupuesto), "cumpl_txt": ui.pct(v.cumplimiento),
            "crec_txt": ui.pct(v.crecimiento), "ub_txt": ui.money2(p.ub.actual), "cumpl_ub_txt": ui.pct(p.ub.cumplimiento),
            "mb_txt": ui.pct(p.margen), "tx_txt": ui.num(p.transacciones.actual), "ticket_txt": ui.money2(p.ticket.actual),
        })
    return pd.DataFrame(filas)


def _altura(df: pd.DataFrame, medida: str, tope: float) -> pd.Series:
    if medida == "venta":
        maximo = df["venta"].max() or 1.0
        return df["venta"] / maximo * tope
    if medida == "cumpl":                       # 0 % … 130 % (se recorta arriba)
        return df["cumpl"].fillna(0).clip(0, 1.3) / 1.3 * tope
    return (df["crec"].fillna(0).clip(-0.3, 0.5) + 0.3) / 0.8 * tope   # crecimiento −30 % … +50 %


def render(corte: Corte, alcance: Alcance, zonas: list[str]) -> None:
    ubic = svc.get_ubicaciones()
    if not ubic:
        ui.nota("La base todavía no tiene coordenadas de las bodegas. Con la app detenida corre "
                "<code>.venv\\Scripts\\python duckdb\\run_etl.py coordenadas</code> (lee "
                "<code>data\\coordenadas_bodega.txt</code> con <b>codigo, latitud, longitud</b>).", "warn")
        return

    c1, c2 = st.columns([3, 1.3], vertical_alignment="bottom")
    with c1:
        zona = st.pills("Zona", ["Todas", *zonas], default=sm.get_zona() or "Todas", key="mapa_zona",
                        label_visibility="collapsed")
    zona = None if zona in (None, "Todas") else zona
    if zona != sm.get_zona():
        sm.set_zona(zona)
    medida = c2.segmented_control("Altura", list(ALTURA), default="venta", format_func=ALTURA.get,
                                  key="mapa_altura") or "venta"

    df = _datos(corte, alcance, zona)
    if df.empty:
        ui.nota("No hay bodegas con coordenadas para este filtro.", "warn")
        return

    tope = 45000 if zona is None else 6000              # metros: país vs. zona
    df["altura"] = _altura(df, medida, tope)
    radio = 1800 if zona is None else 250
    capa = pdk.Layer(
        "ColumnLayer", data=df, get_position=["lon", "lat"], get_elevation="altura", elevation_scale=1,
        radius=radio, get_fill_color="color", pickable=True, auto_highlight=True, extruded=True, coverage=1,
    )
    lat_span, lon_span = df["lat"].max() - df["lat"].min(), df["lon"].max() - df["lon"].min()
    span = max(lat_span, lon_span, 0.01)
    zoom = 6.2 if span > 3 else 7 if span > 1.5 else 8.3 if span > 0.6 else 10 if span > 0.15 else 12
    vista = pdk.ViewState(latitude=float(df["lat"].mean()), longitude=float(df["lon"].mean()), zoom=zoom,
                          pitch=50, bearing=-15)
    estilo = pdk.map_styles.CARTO_DARK if sm.get_tema() == "oscuro" else pdk.map_styles.CARTO_LIGHT
    st.pydeck_chart(pdk.Deck(layers=[capa], initial_view_state=vista, map_style=estilo, tooltip=TOOLTIP),
                    height=620, width="stretch")

    leyenda = "".join(
        f'<span style="display:inline-flex;align-items:center;gap:6px;margin-right:14px">'
        f'<span style="width:11px;height:11px;border-radius:3px;background:rgba({c[0]},{c[1]},{c[2]},1)"></span>{t}</span>'
        for c, t in ((COLOR[Banda.GE100], "≥100 %"), (COLOR[Banda.B95], "95–100 %"), (COLOR[Banda.B90], "90–95 %"),
                     (COLOR[Banda.LT90], "<90 %"), (COLOR[None], "sin presupuesto")))
    sin = sum(1 for u in ubic if zona is None or u.zona == zona) - len(df)
    pie = f" · {sin} bodegas sin datos de su PDV en el periodo" if sin > 0 else ""
    ui.html(f'<p class="foot">{leyenda}<br/>Color: cumplimiento de venta del PDV · Altura: '
            f'<b>{ALTURA[medida].lower()}</b> · {len(df)} bodegas · {periodo_txt(corte, alcance)}{pie}. '
            'Arrastra con clic derecho (o Ctrl + arrastrar) para girar el mapa.</p>')
