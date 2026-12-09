"""Servicio de UI del asistente: única puerta de Streamlit hacia el puerto AsistenteDatos."""
from __future__ import annotations

import logging

import streamlit as st

from dashboard_farma.domain.entities.chat import MensajeChat, RespuestaAsistente
from dashboard_farma.domain.ports.asistente import AsistenteDatos

log = logging.getLogger(__name__)


class AsistenteNoDisponible(RuntimeError):
    pass


@st.cache_resource(show_spinner=False)
def _asistente() -> AsistenteDatos:
    from dashboard_farma.config.container import crear_asistente
    return crear_asistente()


def disponible() -> str | None:
    """None si el asistente está listo; si no, el motivo (para mostrarlo en la pantalla)."""
    try:
        _asistente()
        return None
    except ImportError:
        return "Falta instalar LangChain: <code>pip install langchain langchain-openai</code>"
    except (ValueError, FileNotFoundError) as e:
        return str(e)


def preguntar(pregunta: str, historial: list[MensajeChat]) -> RespuestaAsistente:
    try:
        return _asistente().preguntar(pregunta, historial)
    except Exception as e:  # noqa: BLE001 — frontera con la UI
        log.exception("Error del asistente")
        msg = str(e)
        if "api key" in msg.lower() or "401" in msg:
            raise AsistenteNoDisponible("OpenAI rechazó la API key. Revisa OPENAI_API_KEY en el .env.") from e
        if "model" in msg.lower() and ("not found" in msg.lower() or "does not exist" in msg.lower()):
            raise AsistenteNoDisponible("El modelo configurado en APP_LLM_MODELO no existe en tu cuenta de OpenAI.") from e
        if "recursion" in msg.lower():
            raise AsistenteNoDisponible("La pregunta necesitó demasiados pasos. Intenta hacerla más concreta.") from e
        raise AsistenteNoDisponible(f"No pude responder: {msg[:300]}") from e
