"""
Dashboard Comercial FARMCORP · v2
Rediseño UI/UX sobre la misma base DuckDB (fact_ventas_usuario).

Ejecutar:  streamlit run consultas_v2.py
"""
from __future__ import annotations

import os
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import duckdb
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

# ══════════════════════════════════════════════════════════════════════
# CONFIGURACIÓN
# ══════════════════════════════════════════════════════════════════════
st.set_page_config(
    page_title="Dashboard Comercial · FARMCORP",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)

RUTA_ORIGINAL = (
    r"C:\Users\franklin.canadas\OneDrive - FARMCORP S.A\Escritorio\DesarrolosBI"
    r"\appComercial\ETL_DUCKDB\ventas_historico_farmcorp.duckdb"
)
_junto_al_script = Path(__file__).with_name("ventas_historico_farmcorp.duckdb")
RUTA_DUCKDB = os.getenv("DUCKDB_PATH") or (
    str(_junto_al_script) if _junto_al_script.exists() else RUTA_ORIGINAL
)
TABLA = "fact_ventas_usuario"
CACHE_TTL = 600  # segundos

MESES_ES = ["ene", "feb", "mar", "abr", "may", "jun",
            "jul", "ago", "sep", "oct", "nov", "dic"]

# ── Paleta (un solo sistema; validada para daltonismo) ────────────────
PALETA = {
    "light": {
        "primario": "#257de0", "secundario": "#f47230", "referencia": "#b4b4b4",
        "texto": "#191919", "texto_2": "#666666", "grid": "#e7e7e7",
        "superficie": "#ffffff", "borde": "#e2e2e2", "plano": "#f6f7f9",
        "acento_suave": "#eaf2fc",
    },
    "dark": {
        "primario": "#338ced", "secundario": "#e76624", "referencia": "#5c5c5c",
        "texto": "#efefef", "texto_2": "#9c9c9c", "grid": "#303030",
        "superficie": "#1c1d22", "borde": "#2e3038", "plano": "#0e1117",
        "acento_suave": "#16263a",
    },
}


def modo_tema() -> str:
    try:
        return "dark" if st.context.theme.type == "dark" else "light"
    except Exception:
        return "light"


C = PALETA[modo_tema()]

# ══════════════════════════════════════════════════════════════════════
# ESTILOS — mínimos y sobre componentes nativos (respetan claro/oscuro)
# ══════════════════════════════════════════════════════════════════════
st.markdown(f"""
<style>
  .block-container {{ padding-top: 1.6rem; padding-bottom: 2rem; max-width: 1500px; }}
  h1, h2, h3 {{ letter-spacing: -0.01em; }}

  /* Encabezado */
  .hdr {{ display:flex; justify-content:space-between; align-items:flex-end;
          gap:1rem; flex-wrap:wrap; margin-bottom:.4rem; }}
  .hdr h1 {{ font-size:1.65rem; margin:0; font-weight:700; }}
  .hdr .sub {{ color:{C['texto_2']}; font-size:.92rem; margin-top:.15rem; }}
  .hdr .meta {{ color:{C['texto_2']}; font-size:.8rem; text-align:right; }}

  /* Chips de filtros activos */
  .chips {{ display:flex; flex-wrap:wrap; gap:.4rem; margin:.3rem 0 1rem; }}
  .chip {{ background:{C['acento_suave']}; color:{C['texto']};
           border:1px solid {C['borde']}; border-radius:999px;
           padding:.18rem .7rem; font-size:.78rem; white-space:nowrap; }}
  .chip b {{ color:{C['primario']}; font-weight:600; }}

  /* Métricas nativas: tipografía tabular y jerarquía clara */
  [data-testid="stMetric"] {{ background:{C['superficie']}; }}
  [data-testid="stMetricValue"] {{ font-variant-numeric: tabular-nums;
                                   font-weight:650; font-size:1.7rem; }}
  [data-testid="stMetricLabel"] p {{ font-size:.82rem; color:{C['texto_2']};
                                     text-transform:uppercase; letter-spacing:.04em; }}

  /* Títulos de sección */
  .sec {{ font-size:1.02rem; font-weight:650; margin:1.2rem 0 .1rem; }}
  .sec-sub {{ color:{C['texto_2']}; font-size:.82rem; margin-bottom:.4rem; }}

  /* Sidebar */
  section[data-testid="stSidebar"] .stMultiSelect label p,
  section[data-testid="stSidebar"] .stSelectSlider label p {{ font-weight:600; }}

  .foot {{ text-align:center; color:{C['texto_2']}; font-size:.78rem;
           margin-top:2rem; padding-top:1rem; border-top:1px solid {C['borde']}; }}
</style>
""", unsafe_allow_html=True)

# ══════════════════════════════════════════════════════════════════════
# DATOS — conexión, caché y consultas parametrizadas
# ══════════════════════════════════════════════════════════════════════
@st.cache_resource(show_spinner=False)
def conectar_duckdb() -> duckdb.DuckDBPyConnection:
    return duckdb.connect(RUTA_DUCKDB, read_only=True)


def _ejecutar(sql: str, params: tuple) -> tuple[pd.DataFrame, float]:
    cur = conectar_duckdb().cursor()          # cursor por consulta: thread-safe
    t0 = time.perf_counter()
    df = cur.execute(sql, list(params)).df()
    return df, (time.perf_counter() - t0) * 1000


@st.cache_data(ttl=CACHE_TTL, show_spinner=False)
def consultar(sql: str, params: tuple = ()) -> pd.DataFrame:
    df, ms = _ejecutar(sql, params)
    df.attrs["ms"] = ms
    return df


@st.cache_data(ttl=CACHE_TTL, show_spinner=False)
def catalogos() -> dict:
    meses = consultar(f"SELECT DISTINCT AnioMes FROM {TABLA} ORDER BY 1")["AnioMes"].tolist()
    bodegas = consultar(f"SELECT DISTINCT id_bodega FROM {TABLA} ORDER BY 1")["id_bodega"].tolist()
    usuarios = consultar(
        f"SELECT usuario_factura FROM {TABLA} GROUP BY 1 ORDER BY SUM(venta_neta) DESC"
    )["usuario_factura"].tolist()
    productos = consultar(
        f"SELECT id_producto FROM {TABLA} GROUP BY 1 ORDER BY SUM(venta_neta) DESC"
    )["id_producto"].tolist()
    rango = consultar(f"SELECT MIN(venta_neta) AS mn, MAX(venta_neta) AS mx FROM {TABLA}")
    return {
        "meses": [int(m) for m in meses],
        "bodegas": [int(b) for b in bodegas if pd.notna(b)],
        "usuarios": [u for u in usuarios if u is not None],
        "productos": [int(p) for p in productos if pd.notna(p)],
        "venta_min": float(rango["mn"].iloc[0] or 0.0),
        "venta_max": float(rango["mx"].iloc[0] or 1000.0),
    }


@dataclass(frozen=True)
class Filtros:
    mes_ini: int
    mes_fin: int
    bodegas: tuple = ()
    usuarios: tuple = ()
    productos: tuple = ()
    venta_rango: tuple | None = None   # filtro avanzado, apagado por defecto

    def where(self, con_periodo: bool = True) -> tuple[str, tuple]:
        """WHERE parametrizado (sin concatenar valores → sin inyección SQL)."""
        cond, params = [], []
        if con_periodo:
            cond.append("AnioMes BETWEEN ? AND ?")
            params += [self.mes_ini, self.mes_fin]
        for col, valores in (("id_bodega", self.bodegas),
                             ("usuario_factura", self.usuarios),
                             ("id_producto", self.productos)):
            if valores:
                cond.append(f"{col} IN ({','.join('?' * len(valores))})")
                params += list(valores)
        if self.venta_rango:
            cond.append("venta_neta BETWEEN ? AND ?")
            params += list(self.venta_rango)
        return ("WHERE " + " AND ".join(cond)) if cond else "", tuple(params)


# ══════════════════════════════════════════════════════════════════════
# UTILIDADES DE FORMATO
# ══════════════════════════════════════════════════════════════════════
def etiqueta_mes(aniomes: int, largo: bool = False) -> str:
    a, m = divmod(int(aniomes), 100)
    return f"{MESES_ES[m - 1]} {a}" if largo else f"{MESES_ES[m - 1]} {str(a)[2:]}"


def n_meses(ini: int, fin: int) -> int:
    a1, m1 = divmod(ini, 100)
    a2, m2 = divmod(fin, 100)
    return (a2 - a1) * 12 + (m2 - m1) + 1


def money(v: float | None, dec: int = 1) -> str:
    if v is None or pd.isna(v):
        return "—"
    s = "-" if v < 0 else ""
    v = abs(v)
    if v >= 1e6:
        return f"{s}${v / 1e6:,.{dec}f} M"
    if v >= 1e3:
        return f"{s}${v / 1e3:,.{dec}f} K"
    return f"{s}${v:,.2f}"


def num(v: float | None) -> str:
    if v is None or pd.isna(v):
        return "—"
    if abs(v) >= 1e6:
        return f"{v / 1e6:,.1f} M"
    if abs(v) >= 1e4:
        return f"{v / 1e3:,.1f} K"
    return f"{v:,.0f}"


def var_pct(actual, anterior) -> str | None:
    if anterior in (None, 0) or pd.isna(anterior) or actual is None or pd.isna(actual):
        return None
    return f"{(actual - anterior) / abs(anterior) * 100:+.1f}%"


def safe_div(a, b):
    return (a / b) if b and not pd.isna(b) else None


# ══════════════════════════════════════════════════════════════════════
# GRÁFICOS — un solo lenguaje visual
# ══════════════════════════════════════════════════════════════════════
def estilo(fig: go.Figure, alto: int = 340, leyenda: bool = False) -> go.Figure:
    fig.update_layout(
        height=alto,
        margin=dict(l=8, r=8, t=12, b=8),
        font=dict(size=12, color=C["texto"]),
        hoverlabel=dict(font_size=12),
        showlegend=leyenda,
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0,
                    title_text=""),
        bargap=0.28,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
    )
    fig.update_xaxes(showgrid=False, linecolor=C["grid"], tickfont_color=C["texto_2"],
                     title_font_color=C["texto_2"])
    fig.update_yaxes(gridcolor=C["grid"], zeroline=False, tickfont_color=C["texto_2"],
                     title_font_color=C["texto_2"])
    return fig


def grafico(fig: go.Figure):
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False, "locale": "es"})


def barras_top(df: pd.DataFrame, cat: str, val: str, n: int, titulo_val: str) -> go.Figure:
    d = df.head(n).iloc[::-1]
    fig = go.Figure(go.Bar(
        x=d[val], y=d[cat].astype(str), orientation="h",
        marker=dict(color=C["primario"], cornerradius=4),
        text=[money(v) for v in d[val]], textposition="outside", cliponaxis=False,
        textfont=dict(color=C["texto_2"], size=11),
        hovertemplate=f"<b>%{{y}}</b><br>{titulo_val}: $%{{x:,.2f}}<extra></extra>",
    ))
    fig.update_yaxes(type="category", showgrid=False)
    fig.update_xaxes(showgrid=True, gridcolor=C["grid"], tickprefix="$", tickformat="~s")
    return estilo(fig, alto=max(320, 24 * len(d) + 40))


def curva_pareto(df: pd.DataFrame, val: str, entidad: str) -> tuple[go.Figure, dict]:
    d = df[df[val] > 0].sort_values(val, ascending=False).reset_index(drop=True)
    total = d[val].sum()
    acum = d[val].cumsum() / total * 100 if total else d[val] * 0
    pct_ent = (d.index + 1) / len(d) * 100
    n80 = int((acum < 80).sum()) + 1 if len(d) else 0
    fig = go.Figure(go.Scatter(
        x=pct_ent, y=acum, mode="lines", line=dict(color=C["primario"], width=2),
        fill="tozeroy", fillcolor=C["acento_suave"],
        hovertemplate=f"Top %{{x:.1f}}% de {entidad}<br>%{{y:.1f}}% de la venta<extra></extra>",
    ))
    fig.add_hline(y=80, line=dict(color=C["referencia"], width=1, dash="dot"))
    if n80:
        fig.add_annotation(x=n80 / len(d) * 100, y=80, text=f"{n80} {entidad} = 80%",
                           showarrow=True, arrowhead=0, ax=-70, ay=-34,
                           bgcolor=C["superficie"],
                           font=dict(size=11, color=C["texto"]))
    fig.update_xaxes(ticksuffix="%", range=[0, 100], title=f"% de {entidad} (ordenados por venta)")
    fig.update_yaxes(ticksuffix="%", range=[0, 102], title="% acumulado de venta")
    return estilo(fig), {"n80": n80, "total": len(d)}


def dispersion_margen(df: pd.DataFrame, cat: str, entidad: str) -> go.Figure:
    d = df[(df["venta_total"] > 0)].copy()
    d["margen_pct"] = d["utilidad_total"] / d["venta_total"] * 100
    med_v, med_m = d["venta_total"].median(), d["margen_pct"].median()
    fig = go.Figure(go.Scattergl(
        x=d["venta_total"], y=d["margen_pct"], mode="markers",
        marker=dict(size=9, color=C["primario"], opacity=.7,
                    line=dict(width=1, color=C["superficie"])),
        customdata=d[[cat]].astype(str),
        hovertemplate=(f"<b>{entidad} %{{customdata[0]}}</b><br>"
                       "Venta: $%{x:,.0f}<br>Margen: %{y:.1f}%<extra></extra>"),
    ))
    fig.add_vline(x=med_v, line=dict(color=C["referencia"], width=1, dash="dot"))
    fig.add_hline(y=med_m, line=dict(color=C["referencia"], width=1, dash="dot"))
    fig.update_xaxes(type="log", tickprefix="$", tickformat="~s", title="Venta neta (escala log)")
    fig.update_yaxes(ticksuffix="%", title="Margen bruto")
    return estilo(fig, alto=380)


def tabla(df: pd.DataFrame, columnas: dict, nombre_csv: str, alto: int = 420):
    st.dataframe(df, width="stretch", hide_index=True, height=alto, column_config=columnas)
    st.download_button("Descargar CSV", df.to_csv(index=False).encode("utf-8-sig"),
                       file_name=f"{nombre_csv}.csv", mime="text/csv",
                       icon=":material/download:", type="tertiary")


COL_MONEY = lambda t: st.column_config.NumberColumn(t, format="$%,.2f")      # noqa: E731
COL_INT = lambda t: st.column_config.NumberColumn(t, format="%,d")           # noqa: E731
COL_PCT = lambda t: st.column_config.NumberColumn(t, format="%.1f%%")        # noqa: E731


def seccion_titulo(titulo: str, sub: str = ""):
    st.markdown(f'<div class="sec">{titulo}</div>'
                + (f'<div class="sec-sub">{sub}</div>' if sub else ""),
                unsafe_allow_html=True)


# ══════════════════════════════════════════════════════════════════════
# SIDEBAR — filtros dentro de un formulario (no recalcula en cada clic)
# ══════════════════════════════════════════════════════════════════════
try:
    cat = catalogos()
except Exception as e:  # base no disponible / bloqueada
    st.error(f"No se pudo abrir la base DuckDB.\n\n`{RUTA_DUCKDB}`\n\n{e}")
    st.stop()

MESES = cat["meses"]
if not MESES:
    st.warning("La tabla no tiene datos.")
    st.stop()

# El mes en curso está incompleto: por defecto se analizan los últimos 12 meses CERRADOS
MES_EN_CURSO = MESES[-1] if MESES[-1] == int(datetime.now().strftime("%Y%m")) else None
_cerrados = MESES[:-1] if (MES_EN_CURSO and len(MESES) > 1) else MESES
DEF_FIN = _cerrados[-1]
DEF_INI = next((m for m in _cerrados if m // 100 == DEF_FIN // 100), _cerrados[0])  # año a la fecha
CLAVES_FILTRO = ["f_periodo", "f_bodegas", "f_usuarios", "f_productos", "f_usar_rango", "f_rango"]

with st.sidebar:
    st.markdown("### Filtros")
    with st.form("form_filtros", border=False):
        periodo = st.select_slider(
            "Período", options=MESES, value=(DEF_INI, DEF_FIN),
            format_func=etiqueta_mes, key="f_periodo",
        )
        bodegas = st.multiselect("Bodegas", cat["bodegas"], key="f_bodegas",
                                 placeholder="Todas las bodegas")
        usuarios = st.multiselect("Usuarios", cat["usuarios"], key="f_usuarios",
                                  placeholder="Todos los usuarios",
                                  help="Ordenados por venta histórica. Escribe para buscar.")
        productos = st.multiselect("Productos", cat["productos"], key="f_productos",
                                   placeholder="Todos los productos",
                                   help=f"{len(cat['productos']):,} productos, ordenados por venta. "
                                        "Escribe el código para buscar.")
        with st.expander("Avanzado"):
            usar_rango = st.toggle("Filtrar por monto de línea", key="f_usar_rango",
                                   help="Excluye registros cuya venta neta esté fuera del rango.")
            rango = st.slider("Venta neta por registro", min_value=cat["venta_min"],
                              max_value=cat["venta_max"],
                              value=(cat["venta_min"], cat["venta_max"]),
                              format="$%.2f", key="f_rango")
        st.form_submit_button("Aplicar filtros", type="primary", width="stretch",
                              icon=":material/filter_alt:")

    def _reset():
        for k in CLAVES_FILTRO:
            st.session_state.pop(k, None)

    st.button("Limpiar filtros", on_click=_reset, width="stretch",
              icon=":material/restart_alt:", type="tertiary")

    st.divider()
    ver_tiempos = st.toggle("Mostrar tiempos de consulta", value=False)

F = Filtros(
    mes_ini=int(periodo[0]), mes_fin=int(periodo[1]),
    bodegas=tuple(bodegas), usuarios=tuple(usuarios), productos=tuple(productos),
    venta_rango=tuple(rango) if usar_rango else None,
)
WHERE, PARAMS = F.where()
N_MESES = n_meses(F.mes_ini, F.mes_fin)
# Comparación: mismo período del año anterior (respeta estacionalidad)
PREV_INI, PREV_FIN = F.mes_ini - 100, F.mes_fin - 100
HAY_PREVIO = PREV_INI >= MESES[0]

# ══════════════════════════════════════════════════════════════════════
# ENCABEZADO + CONTEXTO
# ══════════════════════════════════════════════════════════════════════
try:
    actualizado = datetime.fromtimestamp(os.path.getmtime(RUTA_DUCKDB)).strftime("%d/%m/%Y %H:%M")
except OSError:
    actualizado = "—"

st.markdown(f"""
<div class="hdr">
  <div>
    <h1>Dashboard Comercial</h1>
    <div class="sub">FARMCORP · {etiqueta_mes(F.mes_ini, True)} – {etiqueta_mes(F.mes_fin, True)}
      · {N_MESES} {'mes' if N_MESES == 1 else 'meses'}</div>
  </div>
  <div class="meta">Datos actualizados: {actualizado}<br>Fuente: DuckDB · {TABLA}</div>
</div>
""", unsafe_allow_html=True)

chips = []
if bodegas:
    chips.append(f"<b>{len(bodegas)}</b> bodega{'s' if len(bodegas) > 1 else ''}")
if usuarios:
    chips.append(f"<b>{len(usuarios)}</b> usuario{'s' if len(usuarios) > 1 else ''}")
if productos:
    chips.append(f"<b>{len(productos)}</b> producto{'s' if len(productos) > 1 else ''}")
if F.venta_rango:
    chips.append(f"Venta por registro <b>{money(F.venta_rango[0])} – {money(F.venta_rango[1])}</b>")
chips_html = "".join(f'<span class="chip">{c}</span>' for c in chips) or \
    '<span class="chip">Sin filtros de dimensión · toda la compañía</span>'
st.markdown(f'<div class="chips">{chips_html}</div>', unsafe_allow_html=True)

VISTAS = {
    "resumen": ":material/dashboard: Resumen",
    "usuarios": ":material/group: Usuarios",
    "bodegas": ":material/store: Bodegas",
    "productos": ":material/inventory_2: Productos",
    "rendimiento": ":material/speed: Rendimiento",
}
vista = st.segmented_control("Vista", list(VISTAS), format_func=VISTAS.get,
                             default="resumen", key="vista",
                             label_visibility="collapsed") or "resumen"

if MES_EN_CURSO and F.mes_fin == MES_EN_CURSO:
    st.warning(f"Incluyes {etiqueta_mes(MES_EN_CURSO, True)}, que es el mes en curso: sus cifras "
               "están incompletas y sesgan las comparaciones contra el período anterior.",
               icon=":material/schedule:")


def tiempo(df: pd.DataFrame):
    if ver_tiempos:
        st.caption(f":material/bolt: {df.attrs.get('ms', 0):.1f} ms (primera ejecución; "
                   f"luego se sirve desde caché {CACHE_TTL // 60} min)")


# ══════════════════════════════════════════════════════════════════════
# VISTA: RESUMEN
# ══════════════════════════════════════════════════════════════════════
def vista_resumen():
    w_dim, p_dim = F.where(con_periodo=False)
    y = "AND" if w_dim else "WHERE"

    # Una sola pasada: período actual + período anterior equivalente
    kpi = consultar(f"""
        SELECT
          SUM(venta_neta)          FILTER (WHERE AnioMes BETWEEN ? AND ?) AS venta,
          SUM(utilidad_bruta_neta) FILTER (WHERE AnioMes BETWEEN ? AND ?) AS utilidad,
          SUM(cantidad_vendida)    FILTER (WHERE AnioMes BETWEEN ? AND ?) AS unidades,
          SUM(descuento_venta)     FILTER (WHERE AnioMes BETWEEN ? AND ?) AS descuento,
          COUNT(DISTINCT usuario_factura) FILTER (WHERE AnioMes BETWEEN ? AND ?) AS usuarios,
          COUNT(DISTINCT id_bodega)       FILTER (WHERE AnioMes BETWEEN ? AND ?) AS bodegas,
          COUNT(DISTINCT id_producto)     FILTER (WHERE AnioMes BETWEEN ? AND ?) AS productos,
          SUM(venta_neta)          FILTER (WHERE AnioMes BETWEEN ? AND ?) AS venta_p,
          SUM(utilidad_bruta_neta) FILTER (WHERE AnioMes BETWEEN ? AND ?) AS utilidad_p,
          SUM(cantidad_vendida)    FILTER (WHERE AnioMes BETWEEN ? AND ?) AS unidades_p,
          SUM(descuento_venta)     FILTER (WHERE AnioMes BETWEEN ? AND ?) AS descuento_p
        FROM {TABLA}
        {w_dim} {y} AnioMes BETWEEN ? AND ?
    """, tuple([F.mes_ini, F.mes_fin] * 7 + [PREV_INI, PREV_FIN] * 4)
         + p_dim + (min(PREV_INI, F.mes_ini), F.mes_fin))

    mensual = consultar(f"""
        SELECT AnioMes,
               SUM(venta_neta) AS venta,
               SUM(utilidad_bruta_neta) AS utilidad,
               SUM(descuento_venta) AS descuento
        FROM {TABLA} {w_dim}
        GROUP BY AnioMes ORDER BY AnioMes
    """, p_dim)

    k = kpi.iloc[0]
    if pd.isna(k["venta"]):
        st.info("No hay ventas para la combinación de filtros seleccionada.", icon=":material/search_off:")
        return

    margen = safe_div(k["utilidad"], k["venta"])
    margen_p = safe_div(k["utilidad_p"], k["venta_p"])
    pct_desc = safe_div(k["descuento"], (k["venta"] or 0) + (k["descuento"] or 0))
    pct_desc_p = safe_div(k["descuento_p"], (k["venta_p"] or 0) + (k["descuento_p"] or 0))

    rango = mensual[(mensual.AnioMes >= F.mes_ini) & (mensual.AnioMes <= F.mes_fin)]
    spark_v = rango["venta"].fillna(0).round(0).tolist()
    spark_u = rango["utilidad"].fillna(0).round(0).tolist()
    spark_m = (rango["utilidad"] / rango["venta"] * 100).fillna(0).round(2).tolist()

    desc_cmp = (f"vs {etiqueta_mes(PREV_INI)} – {etiqueta_mes(PREV_FIN)}"
                if HAY_PREVIO else "sin período anterior para comparar")
    d = lambda a, b: var_pct(a, b) if HAY_PREVIO else None  # noqa: E731
    pp = lambda a, b: (f"{(a - b) * 100:+.1f} pp" if HAY_PREVIO and a is not None  # noqa: E731
                       and b is not None else None)

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Venta neta", money(k["venta"], 2), d(k["venta"], k["venta_p"]),
              delta_description=desc_cmp, border=True, chart_data=spark_v, chart_type="area",
              help="Suma de venta_neta del período.")
    c2.metric("Utilidad bruta", money(k["utilidad"], 2), d(k["utilidad"], k["utilidad_p"]),
              delta_description=desc_cmp, border=True, chart_data=spark_u, chart_type="area")
    c3.metric("Margen bruto", f"{margen * 100:.1f}%" if margen is not None else "—",
              pp(margen, margen_p), delta_description=desc_cmp, border=True,
              chart_data=spark_m, chart_type="line",
              help="Utilidad bruta ÷ venta neta.")
    c4.metric("Descuento otorgado", f"{pct_desc * 100:.1f}%" if pct_desc is not None else "—",
              pp(pct_desc, pct_desc_p), delta_color="inverse",
              delta_description=desc_cmp, border=True,
              help=f"Descuento ÷ (venta neta + descuento) = {money(k['descuento'], 2)} en el "
                   "período. Que suba es negativo para el margen.")

    c5, c6, c7, c8 = st.columns(4)
    c5.metric("Unidades", num(k["unidades"]), d(k["unidades"], k["unidades_p"]), border=True)
    c6.metric("Usuarios activos", f"{int(k['usuarios']):,}", border=True)
    c7.metric("Bodegas activas", f"{int(k['bodegas']):,}", border=True)
    c8.metric("Productos vendidos", f"{int(k['productos']):,}", border=True)
    tiempo(kpi)

    # ── Tendencia: año actual vs año anterior (mismo eje, sin doble escala)
    m = mensual.copy()
    m["anio"] = m["AnioMes"] // 100
    m["mes"] = m["AnioMes"] % 100
    anios = sorted(m["anio"].unique())[-2:]
    col_a, col_b = st.columns([3, 2], gap="large")

    with col_a:
        seccion_titulo("Venta neta mensual",
                       f"{anios[-1]} frente a {anios[0]}" if len(anios) > 1 else str(anios[-1]))
        fig = go.Figure()
        for a in anios:
            s = m[m.anio == a]
            actual = a == anios[-1]
            color = C["primario"] if actual else C["referencia"]
            cerrado = s[s.AnioMes != MES_EN_CURSO]
            fig.add_trace(go.Scatter(
                x=[MESES_ES[x - 1] for x in cerrado["mes"]], y=cerrado["venta"], name=str(a),
                mode="lines+markers", line=dict(width=2.5 if actual else 2, color=color),
                marker=dict(size=7),
                hovertemplate=f"{a} · %{{x}}<br>$%{{y:,.0f}}<extra></extra>",
            ))
            parcial = s[s.AnioMes == MES_EN_CURSO]
            if not parcial.empty and not cerrado.empty:   # mes en curso: punteado y hueco
                tramo = pd.concat([cerrado.tail(1), parcial])
                fig.add_trace(go.Scatter(
                    x=[MESES_ES[x - 1] for x in tramo["mes"]], y=tramo["venta"],
                    mode="lines+markers", showlegend=False,
                    line=dict(width=2, color=color, dash="dot"),
                    marker=dict(size=[0, 9], color=C["superficie"],
                                line=dict(width=2, color=color)),
                    hovertemplate=f"{a} · %{{x}} (en curso)<br>$%{{y:,.0f}}<extra></extra>",
                ))
                fig.add_annotation(x=MESES_ES[int(parcial["mes"].iloc[0]) - 1],
                                   y=float(parcial["venta"].iloc[0]), text="en curso",
                                   showarrow=False, yshift=14, xshift=-22,
                                   font=dict(size=11, color=C["texto_2"]))
        fig.update_xaxes(categoryorder="array", categoryarray=MESES_ES)
        fig.update_yaxes(tickprefix="$", tickformat="~s", rangemode="tozero")
        fig.update_layout(hovermode="x unified")
        grafico(estilo(fig, leyenda=True))

    with col_b:
        seccion_titulo("Margen bruto mensual", "Período seleccionado")
        r = rango.copy()
        r["margen"] = r["utilidad"] / r["venta"] * 100
        r["etq"] = r["AnioMes"].map(etiqueta_mes)
        fig2 = go.Figure(go.Scatter(
            x=r["etq"], y=r["margen"], mode="lines+markers",
            line=dict(color=C["primario"], width=2), marker=dict(size=7),
            hovertemplate="%{x}<br>%{y:.1f}%<extra></extra>",
        ))
        if margen is not None:
            fig2.add_hline(y=margen * 100, line=dict(color=C["referencia"], width=1, dash="dot"),
                           annotation_text=f"Promedio {margen * 100:.1f}%",
                           annotation_font=dict(size=11, color=C["texto_2"]))
        fig2.update_xaxes(type="category", tickangle=0, nticks=7)
        fig2.update_yaxes(ticksuffix="%")
        grafico(estilo(fig2))
    tiempo(mensual)


# ══════════════════════════════════════════════════════════════════════
# VISTAS DE RANKING (usuarios / bodegas / productos) — misma estructura
# ══════════════════════════════════════════════════════════════════════
def ranking(dim: str, etiqueta: str, plural: str, extra_sql: str, extra_cols: dict,
            n_top: int, archivo: str):
    df = consultar(f"""
        SELECT {dim},
               SUM(venta_neta)          AS venta_total,
               SUM(utilidad_bruta_neta) AS utilidad_total,
               SUM(cantidad_vendida)    AS unidades,
               {extra_sql}
        FROM {TABLA} {WHERE}
        GROUP BY {dim}
        ORDER BY venta_total DESC
    """, PARAMS)
    if df.empty:
        st.info("No hay datos para los filtros seleccionados.", icon=":material/search_off:")
        return
    total = df["venta_total"].sum()
    df["margen_pct"] = (df["utilidad_total"] / df["venta_total"] * 100).where(df["venta_total"] != 0)
    df["participacion"] = df["venta_total"] / total * 100 if total else 0
    df.insert(0, "rank", range(1, len(df) + 1))

    top10 = df["participacion"].head(10).sum()
    fig_p, info = curva_pareto(df, "venta_total", plural)

    k1, k2, k3, k4 = st.columns(4)
    k1.metric(f"{plural.capitalize()} con venta", f"{len(df):,}", border=True)
    k2.metric("Venta del top 10", f"{top10:.1f}%", border=True,
              help="Participación de los 10 primeros en la venta del período.")
    k3.metric("Concentración 80/20", f"{info['n80']:,} {plural}", border=True,
              delta_description=f"= 80% de la venta "
                                f"({info['n80'] / max(info['total'], 1) * 100:.0f}% de {plural})",
              help=f"Cuántos {plural} acumulan el 80% de la venta del período.")
    k4.metric(f"Venta promedio por {etiqueta}", money(safe_div(total, len(df))), border=True)

    col_a, col_b = st.columns([1, 1], gap="large")
    with col_a:
        seccion_titulo(f"Top {n_top} {plural} por venta neta")
        grafico(barras_top(df.assign(**{dim: df[dim].astype(str)}), dim, "venta_total",
                           n_top, "Venta"))
    with col_b:
        tab_p, tab_m = st.tabs(["Concentración (Pareto)", "Venta vs margen"])
        with tab_p:
            st.caption(f"Qué porcentaje de {plural} explica qué porcentaje de la venta.")
            grafico(fig_p)
        with tab_m:
            st.caption("Cada punto es un registro; las líneas punteadas marcan la mediana. "
                       "Arriba a la derecha: alta venta y alto margen.")
            grafico(dispersion_margen(df.head(1500), dim, etiqueta.capitalize()))
    tiempo(df)

    seccion_titulo(f"Detalle de {plural}", f"{len(df):,} filas · ordenado por venta neta")
    cols = {
        "rank": st.column_config.NumberColumn("#", width="small"),
        dim: st.column_config.TextColumn(etiqueta.capitalize()) if df[dim].dtype == object
        else st.column_config.NumberColumn(etiqueta.capitalize(), format="%d"),
        "venta_total": COL_MONEY("Venta neta"),
        "utilidad_total": COL_MONEY("Utilidad bruta"),
        "margen_pct": COL_PCT("Margen"),
        "unidades": st.column_config.NumberColumn("Unidades", format="%,.0f"),
        "participacion": st.column_config.ProgressColumn(
            "Participación", format="%.2f%%", min_value=0,
            max_value=float(df["participacion"].max() or 1)),
        **extra_cols,
    }
    orden = ["rank", dim, "venta_total", "participacion", "utilidad_total", "margen_pct",
             "unidades", *extra_cols.keys()]
    tabla(df[orden], cols, archivo)


def vista_usuarios():
    ranking("usuario_factura", "usuario", "usuarios",
            "COUNT(DISTINCT id_producto) AS productos, COUNT(DISTINCT id_bodega) AS bodegas",
            {"productos": COL_INT("Productos"), "bodegas": COL_INT("Bodegas")},
            15, "ranking_usuarios")


def vista_bodegas():
    ranking("id_bodega", "bodega", "bodegas",
            "COUNT(DISTINCT usuario_factura) AS usuarios, COUNT(DISTINCT id_producto) AS productos, "
            "COUNT(DISTINCT AnioMes) AS meses_activos",
            {"usuarios": COL_INT("Usuarios"), "productos": COL_INT("Productos"),
             "meses_activos": COL_INT("Meses activos")},
            15, "ranking_bodegas")


def vista_productos():
    ranking("id_producto", "producto", "productos",
            "COUNT(DISTINCT id_bodega) AS bodegas, COUNT(DISTINCT usuario_factura) AS vendedores, "
            "COUNT(DISTINCT AnioMes) AS meses_vendidos",
            {"bodegas": COL_INT("Bodegas"), "vendedores": COL_INT("Vendedores"),
             "meses_vendidos": COL_INT("Meses con venta")},
            20, "ranking_productos")


# ══════════════════════════════════════════════════════════════════════
# VISTA: RENDIMIENTO (diagnóstico técnico, fuera del flujo de negocio)
# ══════════════════════════════════════════════════════════════════════
def vista_rendimiento():
    seccion_titulo("Benchmark de consultas",
                   "Se ejecutan sin caché y con los filtros activos. "
                   "Útil para validar el rendimiento de DuckDB.")
    consultas = {
        "Conteo": f"SELECT COUNT(*) FROM {TABLA} {WHERE}",
        "Suma por mes": f"SELECT AnioMes, SUM(venta_neta) FROM {TABLA} {WHERE} GROUP BY 1",
        "Top 10 usuarios": f"SELECT usuario_factura, SUM(venta_neta) v FROM {TABLA} {WHERE} "
                           "GROUP BY 1 ORDER BY v DESC LIMIT 10",
        "Agregación compleja": f"""SELECT AnioMes, COUNT(DISTINCT id_bodega), COUNT(DISTINCT
                                   usuario_factura), SUM(venta_neta), AVG(venta_neta)
                                   FROM {TABLA} {WHERE} GROUP BY 1""",
        "Lectura completa": f"SELECT * FROM {TABLA} {WHERE}",
    }
    if not st.button("Ejecutar benchmark", type="primary", icon=":material/play_arrow:"):
        st.caption("La lectura completa puede traer millones de filas a memoria; "
                   "por eso el benchmark se ejecuta solo bajo demanda.")
        return
    filas, barra = [], st.progress(0.0)
    for i, (nombre, sql) in enumerate(consultas.items()):
        barra.progress(i / len(consultas), text=f"Ejecutando: {nombre}…")
        df, ms = _ejecutar(sql, PARAMS)
        filas.append({"Consulta": nombre, "Tiempo (ms)": round(ms, 1), "Filas devueltas": len(df)})
    barra.empty()
    res = pd.DataFrame(filas).sort_values("Tiempo (ms)")

    k1, k2, k3 = st.columns(3)
    k1.metric("Más rápida", f"{res['Tiempo (ms)'].min():,.1f} ms", border=True)
    k2.metric("Más lenta", f"{res['Tiempo (ms)'].max():,.1f} ms", border=True)
    k3.metric("Promedio", f"{res['Tiempo (ms)'].mean():,.1f} ms", border=True)

    fig = go.Figure(go.Bar(
        x=res["Tiempo (ms)"], y=res["Consulta"], orientation="h",
        marker=dict(color=C["primario"], cornerradius=4),
        text=[f"{v:,.1f} ms" for v in res["Tiempo (ms)"]], textposition="outside",
        cliponaxis=False, textfont=dict(color=C["texto_2"]),
        hovertemplate="%{y}: %{x:,.1f} ms<extra></extra>",
    ))
    fig.update_yaxes(autorange="reversed", showgrid=False)
    fig.update_xaxes(showgrid=True, gridcolor=C["grid"], ticksuffix=" ms")
    grafico(estilo(fig, alto=280))
    st.dataframe(res, hide_index=True, width="stretch",
                 column_config={"Filas devueltas": COL_INT("Filas devueltas")})


# ══════════════════════════════════════════════════════════════════════
# RENDER
# ══════════════════════════════════════════════════════════════════════
with st.spinner("Consultando…"):
    {"resumen": vista_resumen, "usuarios": vista_usuarios, "bodegas": vista_bodegas,
     "productos": vista_productos, "rendimiento": vista_rendimiento}[vista]()

st.markdown(
    f'<div class="foot">Dashboard Comercial FARMCORP · DuckDB · '
    f'Generado {datetime.now().strftime("%d/%m/%Y %H:%M")}</div>',
    unsafe_allow_html=True,
)
