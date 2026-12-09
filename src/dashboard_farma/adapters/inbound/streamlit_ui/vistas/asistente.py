"""Asistente de datos: chat que responde consultando DuckDB (vía el puerto AsistenteDatos).

Se muestra de dos formas que comparten el mismo historial:
- `flotante()`: botón en la esquina inferior derecha, disponible en todas las pantallas.
- `render()`: pantalla completa (sección "Asistente de datos" del menú).
"""
from __future__ import annotations

import pandas as pd
import streamlit as st

from dashboard_farma.domain.entities.chat import MensajeChat

from .. import state_manager as sm
from ..components import charts, ui
from ..services import asistente as svc

SUGERENCIAS = [
    "¿Cómo va el cumplimiento de venta por zona este mes?",
    "Top 10 PDV con mayor crecimiento acumulado vs el año pasado",
    "¿Qué laboratorio de LE tiene peor cumplimiento este año?",
    "Grafica la venta mensual 2026 vs 2025 de la compañía",
]


def _aviso_configuracion(motivo: str) -> None:
    ui.nota(f"<b>El asistente no está configurado.</b> {motivo}<br>Agrega en el <code>.env</code>: "
            "<code>OPENAI_API_KEY=sk-...</code> y opcionalmente <code>APP_LLM_MODELO=gpt-6-luna</code>.", "warn")


def _mostrar_graficos(m: MensajeChat, clave: str) -> None:
    for k, g in enumerate(m.graficos):
        charts.grafico_chat(g, tema=sm.get_tema(), key=f"{clave}_g_{k}", alto=300 if clave.startswith("fab") else 380)


def _mostrar_consultas(m: MensajeChat, clave: str) -> None:
    if not m.consultas:
        return
    with st.expander(f"Ver {len(m.consultas)} consulta{'s' if len(m.consultas) > 1 else ''} a la base"):
        for j, c in enumerate(m.consultas, 1):
            st.code(c.sql, language="sql")
            if not c.ok:
                st.caption(f"⚠ {c.error}")
            elif c.filas:
                st.dataframe(pd.DataFrame(c.filas, columns=c.columnas), hide_index=True,
                             use_container_width=True, key=f"{clave}_df_{j}")
                st.caption(f"{len(c.filas)} filas{' (truncado)' if c.truncado else ''} · {c.segundos:.2f} s")


def _conversacion(prefijo: str, alto: int | None) -> None:
    """Historial + sugerencias + caja de texto. `prefijo` separa las claves de cada ubicación."""
    historial = sm.get_chat()
    caja = st.container(height=alto, border=False, key=f"{prefijo}_hist") if alto else st.container()
    pendiente = None
    with caja:
        if not historial:
            st.html('<p class="hint" style="margin:0 0 6px">Prueba con:</p>')
            for i, s in enumerate(SUGERENCIAS):
                if st.button(s, key=f"{prefijo}_sug_{i}", use_container_width=True):
                    pendiente = s
        for i, m in enumerate(historial):
            with st.chat_message("user" if m.rol == "usuario" else "assistant"):
                st.markdown(m.texto)
                _mostrar_graficos(m, f"{prefijo}_{i}")
                _mostrar_consultas(m, f"{prefijo}_{i}")

    pregunta = st.chat_input("Pregunta sobre ventas, presupuesto, LE…", key=f"{prefijo}_input") or pendiente
    if not pregunta:
        return
    with caja:
        with st.chat_message("user"):
            st.markdown(pregunta)
        with st.chat_message("assistant"):
            with st.spinner("Consultando la base…"):
                try:
                    r = svc.preguntar(pregunta, historial)
                except svc.AsistenteNoDisponible as e:
                    st.error(str(e))
                    return
            st.markdown(r.texto)
    sm.agregar_mensaje(MensajeChat("usuario", pregunta))
    sm.agregar_mensaje(MensajeChat("asistente", r.texto, r.consultas, r.graficos))
    st.rerun()


def flotante() -> None:
    """Botón fijo abajo a la derecha que abre el chat sobre cualquier pantalla."""
    with st.container(key="chatfab"):
        with st.popover("Pregúntale a la IA", icon=":material/forum:"):
            c1, c2 = st.columns([3, 1.4], vertical_alignment="center")
            c1.html('<div class="ttl" style="font-size:18px">Asistente de datos<small>Consulta la base por ti</small></div>')
            if sm.get_chat() and c2.button("Limpiar", icon=":material/delete_sweep:", key="fab_limpiar"):
                sm.limpiar_chat()
                st.rerun()
            motivo = svc.disponible()
            if motivo:
                _aviso_configuracion(motivo)
                return
            _conversacion("fab", alto=430)


def render() -> None:
    motivo = svc.disponible()
    if motivo:
        _aviso_configuracion(motivo)
        return
    c1, c2 = st.columns([5, 1], vertical_alignment="center")
    c1.html('<p class="sub">Pregunta en lenguaje natural. El asistente lee el diccionario de datos, arma el SQL, '
            'lo ejecuta en DuckDB (solo lectura) y te responde. Puedes ver cada consulta que hizo.</p>')
    if sm.get_chat() and c2.button("Nueva conversación", icon=":material/delete_sweep:", key="chat_limpiar"):
        sm.limpiar_chat()
        st.rerun()
    _conversacion("pag", alto=None)
