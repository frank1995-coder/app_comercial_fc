"""Ruta PDV — adaptador de entrada (driving adapter) Streamlit.

Ejecutar desde la raíz del proyecto:
    streamlit run src/dashboard_farma/adapters/inbound/streamlit_ui/app.py

Esta capa solo: lee/escribe estado (state_manager), pide datos a services/ y pinta.
No conoce DuckDB, SQL ni cómo se calculan los indicadores.
"""
from __future__ import annotations

import sys
from pathlib import Path

_SRC = Path(__file__).resolve().parents[4]          # .../src
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

import streamlit as st  # noqa: E402

from dashboard_farma.adapters.inbound.streamlit_ui import state_manager as sm  # noqa: E402
from dashboard_farma.adapters.inbound.streamlit_ui.components import ui  # noqa: E402
from dashboard_farma.adapters.inbound.streamlit_ui.components.marca import logo_html  # noqa: E402
from dashboard_farma.adapters.inbound.streamlit_ui.components.theme import aplicar_tema  # noqa: E402
from dashboard_farma.adapters.inbound.streamlit_ui.services import comercial as svc  # noqa: E402
from dashboard_farma.adapters.inbound.streamlit_ui.vistas import (  # noqa: E402
    asistente, centinela, cierre, lineas, mapa, nuevos, pareto, pdv, vendedores, zona,
)
from dashboard_farma.domain.value_objects import Alcance, etiqueta_anio_mes  # noqa: E402

MENU = {
    "pdv": (":material/storefront:", "Puntos de venta", "Cumplimiento por PDV"),
    "zona": (":material/map:", "Zonas", "Total compañía y ranking de zonas"),
    "mapa": (":material/public:", "Mapa 3D", "Bodegas en el mapa · altura y color por cumplimiento"),
    "vendedor": (":material/badge:", "Presp Vendedor", "Cumplimiento por vendedor · fijos y backups"),
    "cierre": (":material/flag:", "Cierre del mes", "Proyección a fin de mes"),
    "nuevos": (":material/trending_up:", "Aperturas", "PDV nuevos de los últimos 12 meses"),
    "centinela": (":material/shield:", "Plan Centinela", "Antes vs después del descuento permanente"),
    "pareto": (":material/stacked_bar_chart:", "Pareto LE", "PDV críticos en líneas estratégicas"),
    "lineas": (":material/bar_chart:", "Líneas estratégicas", "Venta LE por laboratorio"),
    "asistente": (":material/chat:", "Asistente de datos", "Pregunta y el asistente consulta la base por ti"),
}
MESES_CORTOS = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]
SIN_PERIODO = {"cierre", "pareto", "centinela", "vendedor"}   # vistas que no usan Acumulado / Solo el mes


def _menu_lateral(meta) -> None:
    with st.sidebar:
        fecha = meta.estado.fecha_datos
        datos = f"Datos al {fecha.day} {MESES_CORTOS[fecha.month - 1]} {fecha.year}" if fecha else "Sin datos"
        st.html(f'<div style="padding:0 4px 4px">{logo_html(sm.get_tema())}</div>'
                f'<div class="brand" style="padding:6px 4px 10px;border-top:1px solid var(--line);margin-top:10px">'
                f'<b>Ruta PDV</b><small>{datos}</small></div>')
        with st.container(key="menu"):
            elegido = st.radio("Secciones", list(MENU), index=list(MENU).index(sm.get_tab()),
                               format_func=lambda k: f"{MENU[k][0]} {MENU[k][1]}", label_visibility="collapsed",
                               key=f"menu_{sm.get_tab()}")
        if elegido != sm.get_tab():
            sm.set_tab(elegido)
            st.rerun()
        st.divider()
        oscuro = sm.get_tema() == "oscuro"
        if st.button("Modo claro" if oscuro else "Modo oscuro",
                     icon=":material/light_mode:" if oscuro else ":material/dark_mode:", key="btn_tema"):
            sm.alternar_tema()
            st.rerun()
        if st.button("Actualizar datos", icon=":material/refresh:", key="btn_refrescar",
                     help="Vuelve a leer la base después de correr el ETL"):
            svc.refrescar()
            st.rerun()
        carga = meta.estado.ultima_carga
        st.html(f'<p class="sbfoot">Última carga del ETL<br><b>{ui.e(carga or "—")}</b></p>')


def _barra_superior(meta):
    tab = sm.get_tab()
    corte_defecto = meta.corte_defecto
    if tab in ("cierre", "pareto") and meta.mes_parcial and not sm.corte_elegido():
        corte_defecto = meta.mes_parcial  # estas vistas miran el mes en curso
    actual = sm.get_corte(corte_defecto).anio_mes
    if actual not in meta.cortes:
        actual = corte_defecto
    icono, titulo, sub = MENU[tab]
    with st.container(key="top"):
        c_tit, c_corte, c_per = st.columns([3.2, 1.1, 1.5], vertical_alignment="bottom")
        c_tit.html(f'<div class="ttl">{ui.e(titulo)}<small>{ui.e(sub)}</small></div>')
        corte = c_corte.selectbox("Corte", meta.cortes, index=meta.cortes.index(actual),
                                  format_func=etiqueta_anio_mes, key=f"sel_corte_{actual}")
        if corte != actual:
            sm.set_corte(corte)
            st.rerun()
        if tab not in SIN_PERIODO:
            alcance = c_per.segmented_control(
                "Periodo", [a.value for a in Alcance], default=sm.get_alcance().value,
                format_func=lambda v: "Acumulado" if v == Alcance.ACUMULADO.value else "Solo el mes", key="seg_alcance")
            if alcance and alcance != sm.get_alcance().value:
                sm.set_alcance(alcance)
                st.rerun()
    return sm.get_corte(corte_defecto), sm.get_alcance()


def main() -> None:
    st.set_page_config(page_title="Ruta PDV", page_icon=":material/storefront:", layout="wide",
                       initial_sidebar_state="auto")
    sm.inicializar()
    aplicar_tema(sm.get_tema())

    try:
        meta = svc.get_metadatos()
    except svc.ServicioNoDisponible as e:
        ui.nota(f"<b>No se pudo abrir la base.</b> {ui.e(e)}", "warn")
        return
    if not meta.cortes:
        ui.nota("La base no tiene ventas ni presupuestos todavía. Corre el ETL primero.", "warn")
        return

    _menu_lateral(meta)
    tab = sm.get_tab()
    if tab == "asistente":                      # el chat no usa corte ni periodo
        icono, titulo, sub = MENU[tab]
        st.html(f'<div class="ttl">{ui.e(titulo)}<small>{ui.e(sub)}</small></div>')
        asistente.render()
        return
    corte, alcance = _barra_superior(meta)
    if meta.mes_parcial == corte.anio_mes and tab not in ("cierre", "pareto", "centinela", "vendedor"):
        f = meta.estado.fecha_datos
        ui.nota(f"{corte.etiqueta} va al día <b>{f.day}</b>: la venta es parcial y el presupuesto es del mes completo. "
                f"Para ver cómo cerraría, abre <a href=\"{sm.url(tab='cierre', pdv=None)}\" target=\"_self\"><b>Cierre del mes</b></a>.")

    tema = sm.get_tema()
    asistente.flotante()                         # chat en la esquina inferior derecha
    try:
        with st.spinner("Cargando…"):
            if tab == "lineas":
                lineas.render(corte, alcance, meta.zonas, meta.estado.ultimo_mes_producto)
            elif tab == "centinela":
                centinela.render(corte, tema)
            elif tab == "mapa":
                mapa.render(corte, alcance, meta.zonas)
            elif tab == "vendedor":
                vendedores.render(corte, meta.zonas)
            elif tab == "pareto":
                pareto.render(corte, tema)
            else:
                {"pdv": pdv.render, "zona": zona.render, "cierre": cierre.render,
                 "nuevos": nuevos.render}[tab](corte, alcance, meta.zonas)
    except svc.ServicioNoDisponible as e:
        ui.nota(ui.e(e), "warn")


main()
