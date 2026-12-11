"""Configuración de la app (variables de entorno / .env en la raíz del proyecto)."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[3]   # appComercial/


def _cargar_env() -> None:
    try:
        from dotenv import load_dotenv
    except ImportError:
        return
    load_dotenv(RAIZ / ".env", override=False)


@dataclass(frozen=True)
class Settings:
    duckdb_path: Path
    duckdb_memoria: str | None
    duckdb_hilos: int | None
    desde_anio_mes: int          # primer mes que se lee (incluye el año anterior para comparar)
    ttl_segundos: int            # caducidad de la caché de datos
    zonas_excluidas: str | None  # regex SIMILAR TO de zonas a excluir; vacío = ninguna (igual que el PBI)
    centinela_pdvs: tuple[str, ...] = ()        # grupo del Plan Centinela
    centinela_mes_inicio: int = 6               # mes desde el que rige el descuento (1-12)
    minimos_le: dict | None = None              # mínimo de cumplimiento por laboratorio (resto 100 %)
    pareto_dia_base: int = 9                    # día en que se fija el grupo del Pareto
    pareto_corte: float = 0.8                   # PDV que suman este % de la brecha
    openai_api_key: str | None = None           # asistente de datos
    llm_modelo: str = "gpt-6-luna"
    llm_temperatura: float | None = None
    llm_base_url: str | None = None             # otro proveedor compatible con OpenAI (DeepSeek, Qwen)
    llm_razonamiento: str | None = "low"        # esfuerzo de razonamiento (modelos GPT-6); None = no enviar
    diccionario_path: Path = RAIZ / "docs" / "diccionario_datos.md"
    sql_timeout_segundos: float = 30.0

    @classmethod
    def desde_entorno(cls) -> "Settings":
        _cargar_env()
        ruta = Path(os.getenv("DUCKDB_PATH", "duckdb/farmcorp.duckdb"))
        if not ruta.is_absolute():
            ruta = RAIZ / ruta
        hilos = os.getenv("APP_DUCKDB_HILOS")
        return cls(
            duckdb_path=ruta,
            duckdb_memoria=os.getenv("APP_DUCKDB_MEMORIA", "2GB"),
            duckdb_hilos=int(hilos) if hilos else None,
            desde_anio_mes=int(os.getenv("APP_DESDE_ANIO_MES", "202401")),
            ttl_segundos=int(os.getenv("APP_CACHE_TTL", "600")),
            zonas_excluidas=os.getenv("APP_ZONAS_EXCLUIDAS", "") or None,
            centinela_pdvs=tuple(x.strip().upper() for x in os.getenv(
                "APP_CENTINELA_PDV", "FC127,FC128,FC129,FC130,FC133,FC135,FC230").split(",") if x.strip()),
            centinela_mes_inicio=int(os.getenv("APP_CENTINELA_MES_INICIO", "6")),
            minimos_le=_minimos(os.getenv("APP_LE_MINIMOS", "CAPLIN:0.95,FC:0.95,DYVENPRO:1,LA SANTE:1")),
            pareto_dia_base=int(os.getenv("APP_PARETO_DIA_BASE", "9")),
            pareto_corte=float(os.getenv("APP_PARETO_CORTE", "0.8")),
            openai_api_key=os.getenv("OPENAI_API_KEY") or None,
            llm_modelo=os.getenv("APP_LLM_MODELO", "gpt-6-luna"),
            llm_temperatura=_temperatura(os.getenv("APP_LLM_TEMPERATURA", "none")),
            llm_base_url=os.getenv("APP_LLM_BASE_URL") or None,
            llm_razonamiento=(os.getenv("APP_LLM_RAZONAMIENTO", "low").strip().lower() or None),
            diccionario_path=Path(os.getenv("APP_DICCIONARIO", str(RAIZ / "docs" / "diccionario_datos.md"))),
            sql_timeout_segundos=float(os.getenv("APP_SQL_TIMEOUT", "30")),
        )


def _temperatura(texto: str) -> float | None:
    """'none' = no enviar temperatura (modelos de razonamiento que solo aceptan la de fábrica)."""
    texto = texto.strip().lower()
    return None if texto in ("", "none", "null") else float(texto)


def _minimos(texto: str) -> dict[str, float]:
    """'CAPLIN:0.95,FC:0.95' -> {'CAPLIN': 0.95, 'FC': 0.95}"""
    out = {}
    for parte in texto.split(","):
        if ":" in parte:
            k, v = parte.rsplit(":", 1)
            out[k.strip().upper()] = float(v)
    return out
