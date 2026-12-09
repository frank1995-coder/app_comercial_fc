"""Configuración del ETL. Se lee del .env de la raíz del proyecto."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from dotenv import load_dotenv

DIR_ETL = Path(__file__).resolve().parent
DIR_SQL = DIR_ETL / "sql"
RAIZ_PROYECTO = DIR_ETL.parents[1]
load_dotenv(RAIZ_PROYECTO / ".env")


def _env(nombre: str, defecto: str | None = None, *, requerido: bool = False) -> str | None:
    valor = os.getenv(nombre, defecto)
    if requerido and not valor:
        raise RuntimeError(f"Falta la variable {nombre} en .env")
    return valor


@dataclass(frozen=True)
class Config:
    # SQL Server
    db_servidor: str
    db_base: str
    db_usuario: str
    db_clave: str = field(repr=False)
    db_puerto: int = 1433
    db_timeout: int = 600
    db_base_rrhh: str = "DwFarmCorpHR"
    db_usuario_rrhh: str | None = None
    db_clave_rrhh: str | None = field(default=None, repr=False)
    # DuckDB / ETL
    ruta_duckdb: Path = DIR_ETL.parent / "farmcorp.duckdb"
    dir_logs: Path = DIR_ETL.parent / "logs"
    inicio: date = date(2025, 1, 1)       # primera fecha del histórico
    tamano_lote: int = 50_000
    pausa_segundos: float = 3.0
    reintentos: int = 3
    espera_reintento: float = 10.0
    reproceso_dias: int = 7               # días que se recargan en tablas diarias
    reproceso_meses: int = 1              # meses anteriores que se recargan en tablas mensuales
    memoria_duckdb: str = "4GB"
    hilos_duckdb: int = 4
    # SharePoint: carpeta con los Excel descargados de Bases BI
    sharepoint_dir: Path = RAIZ_PROYECTO / "data" / "sharepoint"

    @classmethod
    def desde_entorno(cls) -> "Config":
        ini = _env("ETL_PERIODO_INICIAL", "20250101")
        return cls(
            db_servidor=_env("DB_SERVER", requerido=True),
            db_base=_env("DB_NAME", "DwFarmCorp"),
            db_usuario=_env("DB_USER", requerido=True),
            db_clave=_env("DB_PASSWORD", requerido=True),
            db_puerto=int(_env("DB_PORT", "1433")),
            db_timeout=int(_env("DB_TIMEOUT_CONSULTA", "600")),
            db_base_rrhh=_env("DB_NAME_RRHH", "DwFarmCorpHR"),
            db_usuario_rrhh=_env("DB_USER2"),
            db_clave_rrhh=_env("DB_PASSWORD2"),
            ruta_duckdb=Path(_env("DUCKDB_PATH") or DIR_ETL.parent / "farmcorp.duckdb"),
            dir_logs=Path(_env("ETL_DIR_LOGS") or DIR_ETL.parent / "logs"),
            inicio=date(int(ini[:4]), int(ini[4:6]), int(ini[6:8])),
            tamano_lote=int(_env("ETL_TAMANO_LOTE", "50000")),
            pausa_segundos=float(_env("ETL_PAUSA_SEGUNDOS", "3")),
            reintentos=int(_env("ETL_REINTENTOS", "3")),
            espera_reintento=float(_env("ETL_ESPERA_REINTENTO", "10")),
            reproceso_dias=int(_env("ETL_REPROCESO_DIAS", "7")),
            reproceso_meses=int(_env("ETL_REPROCESO_MESES", "1")),
            memoria_duckdb=_env("DUCKDB_MEMORIA", "4GB"),
            hilos_duckdb=int(_env("DUCKDB_HILOS", "4")),
            sharepoint_dir=Path(_env("SHAREPOINT_DIR") or RAIZ_PROYECTO / "data" / "sharepoint"),
        )
