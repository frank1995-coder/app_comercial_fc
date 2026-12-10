"""Logo de la empresa (versión clara u oscura según el tema)."""
from __future__ import annotations

import base64
from functools import lru_cache
from pathlib import Path

_ASSETS = Path(__file__).resolve().parents[1] / "assets"


@lru_cache(maxsize=2)
def _base64(nombre: str) -> str:
    return base64.b64encode((_ASSETS / nombre).read_bytes()).decode()


def logo_html(tema: str, ancho: int = 190) -> str:
    archivo = "logo_fc_oscuro.png" if tema == "oscuro" else "logo_fc.png"
    try:
        datos = _base64(archivo)
    except FileNotFoundError:
        return ""
    return (f'<img src="data:image/png;base64,{datos}" alt="FC Corporación Farmacéutica" '
            f'style="width:{ancho}px;max-width:100%;height:auto;display:block">')
