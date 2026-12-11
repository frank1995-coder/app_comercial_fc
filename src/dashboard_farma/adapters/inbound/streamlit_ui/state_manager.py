"""Estado de la UI como ciudadano de primera clase.

Ninguna página toca `st.session_state` ni `st.query_params` directamente: todo pasa por
estas funciones. El estado se refleja en la URL (?tab=pdv&corte=202611&...) para que
recargar, compartir el enlace o abrir el detalle de un PDV conserve los filtros.
"""
from __future__ import annotations

from typing import Any

import streamlit as st

from dashboard_farma.domain.entities.chat import MensajeChat
from dashboard_farma.domain.value_objects import Alcance, Corte

TABS = ("pdv", "zona", "mapa", "vendedor", "cierre", "nuevos", "centinela", "pareto", "lineas", "asistente")
ORDENES = ("cumplimiento", "venta", "crecimiento", "codigo")
TEMAS = ("claro", "oscuro")

_DEFECTOS: dict[str, Any] = {
    "tab": "pdv",
    "corte": None,          # YYYYMM; None = el último con datos
    "alcance": Alcance.ACUMULADO.value,
    "tema": "claro",
    "pdv": None,            # PDV abierto en detalle
    "zona": None,           # filtro de zona (PDV, Zona, Líneas)
    "busqueda": "",
    "orden": "cumplimiento",
    "inicio": None,         # mes de inicio del Plan Centinela (YYYYMM)
}
_EN_URL = ("tab", "corte", "alcance", "tema", "pdv", "zona", "orden", "inicio")
_CLAVE = "_ui"


def inicializar() -> None:
    """Crea el estado una sola vez por sesión, tomando lo que venga en la URL."""
    if _CLAVE in st.session_state:
        return
    estado = dict(_DEFECTOS)
    qp = st.query_params
    for k in _EN_URL:
        if k in qp and qp[k] != "":
            estado[k] = qp[k]
    estado["corte"] = _int_o_none(estado["corte"])
    estado["inicio"] = _int_o_none(estado["inicio"])
    if estado["tab"] not in TABS:
        estado["tab"] = "pdv"
    if estado["alcance"] not in {a.value for a in Alcance}:
        estado["alcance"] = Alcance.ACUMULADO.value
    if estado["tema"] not in TEMAS:
        estado["tema"] = "claro"
    if estado["orden"] not in ORDENES:
        estado["orden"] = "cumplimiento"
    st.session_state[_CLAVE] = estado


def _int_o_none(v: Any) -> int | None:
    try:
        return int(v) if v not in (None, "") else None
    except (TypeError, ValueError):
        return None


def _get(k: str) -> Any:
    inicializar()
    return st.session_state[_CLAVE][k]


def _set(k: str, v: Any) -> None:
    inicializar()
    st.session_state[_CLAVE][k] = v
    sincronizar_url()


def sincronizar_url() -> None:
    estado = st.session_state[_CLAVE]
    deseado = {k: str(estado[k]) for k in _EN_URL if estado[k] not in (None, "", _DEFECTOS[k])}
    if dict(st.query_params) != deseado:
        st.query_params.from_dict(deseado)


def url(**cambios: Any) -> str:
    """Enlace relativo con el estado actual + cambios (para <a href> dentro del HTML)."""
    inicializar()
    estado = {**st.session_state[_CLAVE], **cambios}
    partes = [f"{k}={estado[k]}" for k in _EN_URL if estado[k] not in (None, "", _DEFECTOS[k])]
    return "?" + "&".join(partes) if partes else "?"


# ---------------------------------------------------------------- API pública
def get_tab() -> str: return _get("tab")
def set_tab(v: str) -> None:
    if v in TABS:
        _set("tab", v)
        _set("pdv", None)


def get_corte(defecto: int) -> Corte:
    v = _get("corte") or defecto
    return Corte.desde_anio_mes(v)
def set_corte(anio_mes: int) -> None: _set("corte", anio_mes)
def corte_elegido() -> bool:
    """True si el usuario eligió un corte (si no, cada vista usa su corte por defecto)."""
    return _get("corte") is not None


def get_alcance() -> Alcance: return Alcance(_get("alcance"))
def set_alcance(v: Alcance | str) -> None: _set("alcance", Alcance(v).value)


def get_tema() -> str: return _get("tema")
def set_tema(v: str) -> None:
    if v in TEMAS:
        _set("tema", v)
def alternar_tema() -> None: set_tema("oscuro" if get_tema() == "claro" else "claro")


def get_pdv() -> str | None: return _get("pdv")
def set_pdv(v: str | None) -> None: _set("pdv", v)


def get_zona() -> str | None: return _get("zona")
def set_zona(v: str | None) -> None: _set("zona", v or None)


def get_busqueda() -> str: return _get("busqueda")
def set_busqueda(v: str) -> None: _set("busqueda", v or "")


def get_orden() -> str: return _get("orden")
def set_orden(v: str) -> None:
    if v in ORDENES:
        _set("orden", v)


def get_inicio_centinela() -> int | None: return _get("inicio")
def set_inicio_centinela(v: int | None) -> None: _set("inicio", v)


# ---------------------------------------------------------------- chat (solo en la sesión, no en la URL)
_CHAT = "_chat"


def get_chat() -> list[MensajeChat]:
    return list(st.session_state.get(_CHAT, []))


def agregar_mensaje(m: MensajeChat) -> None:
    st.session_state.setdefault(_CHAT, []).append(m)


def limpiar_chat() -> None:
    st.session_state[_CHAT] = []
