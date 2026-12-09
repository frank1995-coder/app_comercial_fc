"""Extracción de presupuestos desde SharePoint (Microsoft Graph) -> DuckDB."""
import io
import logging
from urllib.parse import quote
import pandas as pd
import requests
from openpyxl import load_workbook
from . import config as c

log = logging.getLogger("etl.sharepoint")
G = "https://graph.microsoft.com/v1.0"
MESES = ["ENERO","FEBRERO","MARZO","ABRIL","MAYO","JUNIO","JULIO",
         "AGOSTO","SEPTIEMBRE","OCTUBRE","NOVIEMBRE","DICIEMBRE"]


def _token():
    faltan = [k for k in ("GRAPH_TENANT_ID", "GRAPH_CLIENT_ID", "GRAPH_CLIENT_SECRET") if not getattr(c, k)]
    if faltan:
        raise RuntimeError(f"Faltan variables en .env: {', '.join(faltan)}")
    r = requests.post(f"https://login.microsoftonline.com/{c.GRAPH_TENANT_ID}/oauth2/v2.0/token", data={
        "grant_type": "client_credentials", "client_id": c.GRAPH_CLIENT_ID,
        "client_secret": c.GRAPH_CLIENT_SECRET, "scope": "https://graph.microsoft.com/.default"}, timeout=30)
    r.raise_for_status()
    return r.json()["access_token"]


def _descargar():
    h = {"Authorization": f"Bearer {_token()}"}
    get = lambda u: (lambda r: (r.raise_for_status(), r)[1])(requests.get(u, headers=h, timeout=120))
    site = get(f"{G}/sites/{c.SHAREPOINT_SITE}").json()["id"]
    drives = get(f"{G}/sites/{site}/drives").json()["value"]
    drive = next(d for d in drives if d["name"] == c.SHAREPOINT_BIBLIOTECA)
    return get(f"{G}/drives/{drive['id']}/root:/{quote(c.SHAREPOINT_ARCHIVO)}:/content").content


def _leer_tabla(wb, nombre):
    for ws in wb.worksheets:
        if nombre in ws.tables:
            filas = [[x.value for x in f] for f in ws[ws.tables[nombre].ref]]
            return pd.DataFrame(filas[1:], columns=filas[0])
    raise KeyError(f"Tabla {nombre} no encontrada en el Excel")


def _transformar(df, tipo, con_lab=False):
    fijas = ["POS ANTERIOR", "POS NUEVO", "AÑO"] + (["LABORATORIO"] if con_lab else [])
    df = df[pd.to_numeric(df["AÑO"], errors="coerce") >= 2025]
    df = df.melt(id_vars=fijas, var_name="mes_nombre", value_name="presupuesto")
    df["mes_nombre"] = df["mes_nombre"].astype(str).str.strip().str.upper()
    df["Mes"] = df["mes_nombre"].map({m: i + 1 for i, m in enumerate(MESES)})
    df = df[df["Mes"].notna()].copy()
    df["AÑO"] = df["AÑO"].astype(int)
    df["FechaMes"] = pd.to_datetime(dict(year=df["AÑO"], month=df["Mes"].astype(int), day=1))
    df["presupuesto"] = pd.to_numeric(df["presupuesto"], errors="coerce")
    df = df[df["presupuesto"] > 0].rename(columns={"POS NUEVO": "empresa_general", "LABORATORIO": "laboratorio"})
    if "laboratorio" not in df:
        df["laboratorio"] = None
    df["tipo_presupuesto"] = tipo
    return df[["empresa_general", "laboratorio", "FechaMes", "AÑO", "Mes", "mes_nombre", "tipo_presupuesto", "presupuesto"]]


def cargar_presupuestos(con):
    wb = load_workbook(io.BytesIO(_descargar()), data_only=True)
    psto = pd.concat([
        _transformar(_leer_tabla(wb, "BUD_VENTA"), "Venta"),
        _transformar(_leer_tabla(wb, "BUD_UTILIDAD"), "Utilidad Bruta"),
        _transformar(_leer_tabla(wb, "BUD_LE_PDV"), "LE", con_lab=True),
        _transformar(_leer_tabla(wb, "BUD_LMED_PDV"), "LMED"),
        _transformar(_leer_tabla(wb, "BUD_DESCTZ_PDV"), "Descuento"),
        _transformar(_leer_tabla(wb, "BUD_DESCTZ_PDV8"), "Flash"),
    ], ignore_index=True)
    con.execute("CREATE OR REPLACE TABLE presupuesto_pdv AS SELECT * FROM psto")
    log.info("presupuesto_pdv: %s filas", f"{len(psto):,}")
