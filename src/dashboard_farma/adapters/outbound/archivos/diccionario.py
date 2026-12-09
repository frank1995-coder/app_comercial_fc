"""Adaptador de salida: lee el diccionario de datos (markdown) desde disco."""
from __future__ import annotations

from pathlib import Path


class DiccionarioArchivo:
    def __init__(self, ruta: str | Path) -> None:
        self._ruta = Path(ruta)

    def leer(self) -> str:
        if not self._ruta.exists():
            raise FileNotFoundError(f"No se encontró el diccionario de datos: {self._ruta}")
        return self._ruta.read_text(encoding="utf-8")
