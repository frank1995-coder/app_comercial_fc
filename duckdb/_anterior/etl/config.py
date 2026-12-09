"""Configuración central del ETL. Los secretos se leen de .env (raíz del proyecto)."""
import os
from pathlib import Path
from dotenv import load_dotenv

RAIZ = Path(__file__).resolve().parents[2]
DUCKDB_DIR = RAIZ / "duckdb"
load_dotenv(RAIZ / ".env")

RUTA_DUCKDB = Path(os.getenv("DUCKDB_PATH", DUCKDB_DIR / "farmcorp.duckdb"))
LOG_DIR = DUCKDB_DIR / "logs"

# SQL Server
DB_SERVER = os.getenv("DB_SERVER")
DB_USER = os.getenv("DB_USER")
DB_PASSWORD = os.getenv("DB_PASSWORD")
DB_NAME = os.getenv("DB_NAME", "DwFarmCorp")
PERIODO_INICIAL = int(os.getenv("ETL_PERIODO_INICIAL", "20250101"))

# SharePoint (Microsoft Graph, app registration con Sites.Read.All de tipo Aplicación)
GRAPH_TENANT_ID = os.getenv("GRAPH_TENANT_ID")
GRAPH_CLIENT_ID = os.getenv("GRAPH_CLIENT_ID")
GRAPH_CLIENT_SECRET = os.getenv("GRAPH_CLIENT_SECRET")
SHAREPOINT_SITE = "farmcorpec.sharepoint.com:/sites/ICM_Farmcorp"
SHAREPOINT_BIBLIOTECA = "Bases BI"
SHAREPOINT_ARCHIVO = "BUDGETS PUNTO_VENTA.xlsx"

USUARIOS_AUDITORIA = (
    'ACRUZC','AVERAA','DTANDALLAL','EBARZOLAC','GPARADAV','JBARENA','JRODRIGUEZM',
    'JVINANC','LCERCADOV','LCHIQUINL','MRIZOM','MVALENCIAR','ECALDERONM','PDAINV',
    'FACTAUDI','EMOREIRAM','VVELAP','CBAJANAM','CMACHADOD','JMORENOV','JRUIZM',
)
