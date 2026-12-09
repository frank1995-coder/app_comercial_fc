"""Contenedores con el estilo de panel, para mezclar HTML propio con widgets/gráficos de Streamlit."""
from __future__ import annotations

from contextlib import contextmanager
from html import escape
from typing import Iterator

import streamlit as st

@contextmanager
def tarjeta(titulo: str, derecha: str = "", *, key: str) -> Iterator[None]:
    """Panel con título: todo lo que se pinte dentro (gráficos, widgets, HTML) queda en la tarjeta."""
    with st.container(key=f"pnl_{key}"):
        der = f"<span>{derecha}</span>" if derecha else ""
        st.html(f'<div class="ptitle">{escape(titulo)}{der}</div>')
        yield


def encabezado(titulo: str, subtitulo: str = "", chip: str = "") -> None:
    c = f' <span class="chip">{escape(chip)}</span>' if chip else ""
    s = f'<p class="sub">{subtitulo}</p>' if subtitulo else ""
    st.html(f'<div class="hdblock"><div class="h1">{escape(titulo)}{c}</div>{s}</div>')
