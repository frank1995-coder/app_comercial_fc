"""Gráficos interactivos (Plotly): al pasar el mouse muestra todos los valores del mes, como Power BI."""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import plotly.graph_objects as go
import streamlit as st

from .theme import CLARO, OSCURO

_CONFIG = {"displayModeBar": False, "responsive": True}


@dataclass(frozen=True)
class Serie:
    nombre: str
    valores: Sequence[float | None]
    color: str                       # clave de la paleta: s1, s2, prev, ink-3...
    punteada: bool = False
    proyectado: dict[int, float] | None = None   # índice → valor proyectado (mes en curso)


def _fmt(v: float) -> str:
    return f"${v / 1e6:,.2f}M" if abs(v) >= 1e6 else f"${v:,.0f}"


def linea_mensual(etiquetas: Sequence[str], series: Sequence[Serie], *, tema: str, marcar: int | None = None,
                  texto_marca: str = "", alto: int = 320, key: str | None = None) -> None:
    pal = OSCURO if tema == "oscuro" else CLARO
    fig = go.Figure()
    for s in series:
        color = pal.get(s.color, s.color)
        y = [v if v is not None else None for v in s.valores]
        fig.add_trace(go.Scatter(
            x=list(etiquetas), y=y, name=s.nombre, mode="lines+markers",
            line=dict(color=color, width=2.6, dash="dash" if s.punteada else "solid", shape="linear"),
            marker=dict(size=7, color=color), connectgaps=False,
            customdata=[_fmt(v) if v is not None else "—" for v in y],
            hovertemplate="%{customdata}",
        ))
        if s.proyectado:
            for i, v in s.proyectado.items():
                previo = next((j for j in range(i - 1, -1, -1) if y[j] is not None), None)
                xs = ([etiquetas[previo]] if previo is not None else []) + [etiquetas[i]]
                ys = ([y[previo]] if previo is not None else []) + [v]
                fig.add_trace(go.Scatter(
                    x=xs, y=ys, name=f"{s.nombre} proyectada", mode="lines+markers",
                    line=dict(color=color, width=2.6, dash="dot"),
                    marker=dict(size=[0] * (len(xs) - 1) + [10], color=pal["surface"],
                                line=dict(color=color, width=2.4)),
                    customdata=["", _fmt(v)][-len(xs):], hovertemplate="%{customdata}",
                    showlegend=False,
                ))
    if marcar is not None and 0 <= marcar < len(etiquetas):
        fig.add_vline(x=marcar, line=dict(color=pal["ink-3"], width=1, dash="dot"))
        if texto_marca:
            fig.add_annotation(x=marcar, y=1.02, yref="paper", text=texto_marca, showarrow=False,
                               font=dict(size=11, color=pal["ink-3"]), xanchor="left")
    fig.update_layout(
        height=alto, margin=dict(l=8, r=8, t=28, b=8),
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="IBM Plex Sans, system-ui, sans-serif", color=pal["ink-3"], size=12),
        hovermode="x unified",
        hoverlabel=dict(bgcolor=pal["surface"], bordercolor=pal["line"], font=dict(color=pal["ink"], size=13)),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0, font=dict(color=pal["ink-2"]),
                    bgcolor="rgba(0,0,0,0)"),
        xaxis=dict(showgrid=False, linecolor=pal["line"], tickfont=dict(color=pal["ink-3"]), fixedrange=True, automargin=True),
        yaxis=dict(gridcolor=pal["line-2"], zeroline=False, tickformat="~s", tickprefix="$",
                   tickfont=dict(color=pal["ink-3"]), fixedrange=True, automargin=True),
    )
    st.plotly_chart(fig, use_container_width=True, config=_CONFIG, key=key, theme=None)


def tendencia(valores: Sequence[float | None], etiquetas: Sequence[str], *, minimo: float, tema: str,
              alto: int = 140, key: str | None = None) -> None:
    """Línea de cumplimiento diario con la meta (mínimo) como referencia."""
    pal = OSCURO if tema == "oscuro" else CLARO
    fig = go.Figure(go.Scatter(
        x=list(etiquetas), y=[v * 100 if v is not None else None for v in valores], mode="lines+markers",
        line=dict(color=pal["s1"], width=2.4), marker=dict(size=6, color=pal["s1"]),
        hovertemplate="%{x}: %{y:.1f}%<extra></extra>",
    ))
    fig.add_hline(y=minimo * 100, line=dict(color=pal["ink-3"], width=1, dash="dot"),
                  annotation_text=f"mín. {minimo:.0%}", annotation_font=dict(size=10, color=pal["ink-3"]))
    fig.update_layout(
        height=alto, margin=dict(l=4, r=4, t=8, b=4), paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="IBM Plex Sans, system-ui, sans-serif", color=pal["ink-3"], size=11), showlegend=False,
        hoverlabel=dict(bgcolor=pal["surface"], bordercolor=pal["line"], font=dict(color=pal["ink"])),
        xaxis=dict(showgrid=False, fixedrange=True, automargin=True), yaxis=dict(gridcolor=pal["line-2"], ticksuffix="%", fixedrange=True, automargin=True),
    )
    st.plotly_chart(fig, use_container_width=True, config=_CONFIG, key=key, theme=None)


# ---------------------------------------------------------------- gráficos del asistente
_PALETA_SERIES = ("s1", "s2", "le3", "le4", "prev", "warn-f", "bad-f", "good-f")


def grafico_chat(g, *, tema: str, key: str, alto: int = 360) -> None:
    """Dibuja un GraficoChat (lo que pidió el usuario al asistente) con tooltip unificado."""
    import pandas as pd

    pal = OSCURO if tema == "oscuro" else CLARO
    colores = [pal[c] for c in _PALETA_SERIES]
    df = pd.DataFrame(g.datos.filas, columns=g.datos.columnas)
    faltan = [c for c in [g.eje_x, *g.columnas_y, *([g.color] if g.color else [])] if c not in df.columns]
    if df.empty or faltan:
        st.caption(f"No se pudo dibujar «{g.titulo}»: {g.datos.error or 'faltan columnas ' + ', '.join(faltan)}")
        return
    fig = go.Figure()

    def trazas():
        if g.color:                                   # una serie por valor de la columna color
            for i, (nombre, sub) in enumerate(df.groupby(g.color, sort=False)):
                yield str(nombre), sub, g.columnas_y[0], colores[i % len(colores)]
        else:
            for i, col in enumerate(g.columnas_y):
                yield col, df, col, colores[i % len(colores)]

    if g.tipo == "torta":
        fig.add_trace(go.Pie(labels=df[g.eje_x], values=df[g.columnas_y[0]], hole=0.45,
                             marker=dict(colors=colores), textinfo="percent+label",
                             hovertemplate="%{label}: %{value:,.2f} (%{percent})<extra></extra>"))
    else:
        for nombre, sub, col, color in trazas():
            if g.tipo in ("barra", "barra_horizontal"):
                horizontal = g.tipo == "barra_horizontal"
                fig.add_trace(go.Bar(
                    x=sub[col] if horizontal else sub[g.eje_x], y=sub[g.eje_x] if horizontal else sub[col],
                    orientation="h" if horizontal else "v", name=nombre, marker_color=color,
                    hovertemplate="%{x:,.2f}<extra>%{y}</extra>" if horizontal else "%{y:,.2f}"))
            elif g.tipo == "dispersion":
                fig.add_trace(go.Scatter(x=sub[g.eje_x], y=sub[col], mode="markers", name=nombre,
                                         marker=dict(size=10, color=color, opacity=.8)))
            else:
                fig.add_trace(go.Scatter(x=sub[g.eje_x], y=sub[col], name=nombre, mode="lines+markers",
                                         line=dict(color=color, width=2.6), marker=dict(size=6),
                                         fill="tozeroy" if g.tipo == "area" else None, hovertemplate="%{y:,.2f}"))
        if g.tipo == "barra_horizontal":
            fig.update_yaxes(autorange="reversed")
    unificado = g.tipo in ("linea", "area", "barra")
    fig.update_layout(
        title=dict(text=g.titulo, font=dict(size=15, color=pal["ink"])), height=alto,
        margin=dict(l=8, r=8, t=48, b=8), paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="IBM Plex Sans, system-ui, sans-serif", color=pal["ink-3"], size=12),
        hovermode="x unified" if unificado else "closest", barmode="group",
        hoverlabel=dict(bgcolor=pal["surface"], bordercolor=pal["line"], font=dict(color=pal["ink"])),
        legend=dict(orientation="h", yanchor="bottom", y=1.0, x=0, font=dict(color=pal["ink-2"])),
        showlegend=len(fig.data) > 1 or g.tipo == "torta",
        xaxis=dict(showgrid=False, linecolor=pal["line"], automargin=True, tickfont=dict(color=pal["ink-3"])),
        yaxis=dict(gridcolor=pal["line-2"], zeroline=False, automargin=True, tickformat="~s",
                   tickfont=dict(color=pal["ink-3"])),
    )
    st.plotly_chart(fig, use_container_width=True, config=_CONFIG, key=key, theme=None)
