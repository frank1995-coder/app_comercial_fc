"""ETL de los Excel de SharePoint (Bases BI) -> DuckDB (esquema ref).

Los Excel se descargan de SharePoint a una carpeta (SHAREPOINT_DIR, por defecto
data/sharepoint). Cada uno se lee completo con openpyxl, se aplican las
transformaciones de Power Query del PBIX y se reemplaza su tabla ref en una
transacción. Incremental: si el archivo no cambió desde la última carga (fecha de
modificación + tamaño), se salta. --forzar lo ignora.
"""
from __future__ import annotations

import io
import logging
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Protocol

import duckdb
import pandas as pd
from openpyxl import load_workbook

from .particiones import ResultadoCarga

log = logging.getLogger("etl.sharepoint")

MESES = ["ENERO", "FEBRERO", "MARZO", "ABRIL", "MAYO", "JUNIO", "JULIO",
         "AGOSTO", "SEPTIEMBRE", "OCTUBRE", "NOVIEMBRE", "DICIEMBRE"]
ANIO_MINIMO = 2025


# ----------------------------------------------------------------------
# Utilidades
# ----------------------------------------------------------------------
def norm(txt) -> str:
    """Nombre normalizado: sin guion suave (U+00AD), sin tildes, mayúsculas, espacios simples."""
    t = str(txt or "").replace("­", "")
    t = "".join(c for c in unicodedata.normalize("NFKD", t) if not unicodedata.combining(c))
    return " ".join(t.upper().split())


def _definiciones_tablas(contenido: bytes) -> list[tuple[str, str, str]]:
    """[(hoja, tabla, rango)] leyendo el XML del .xlsx. En modo read_only openpyxl
    no expone ws.tables, y sin read_only un libro de 12 MB tarda minutos."""
    import posixpath
    import zipfile
    from xml.etree import ElementTree as ET

    ns = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
          "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
          "pr": "http://schemas.openxmlformats.org/package/2006/relationships"}

    def rels(z: zipfile.ZipFile, ruta: str) -> dict[str, str]:
        """Relaciones de una parte del paquete: {Id: ruta absoluta dentro del zip}."""
        archivo = posixpath.join(posixpath.dirname(ruta), "_rels", posixpath.basename(ruta) + ".rels")
        if archivo not in z.namelist():
            return {}
        out = {}
        for r in ET.fromstring(z.read(archivo)).findall("pr:Relationship", ns):
            destino = r.get("Target")
            out[r.get("Id")] = (destino.lstrip("/") if destino.startswith("/")
                                else posixpath.normpath(posixpath.join(posixpath.dirname(ruta), destino)))
        return out

    out = []
    with zipfile.ZipFile(io.BytesIO(contenido)) as z:
        rel_libro = rels(z, "xl/workbook.xml")
        for hoja in ET.fromstring(z.read("xl/workbook.xml")).find("m:sheets", ns):
            ruta_hoja = rel_libro[hoja.get(f"{{{ns['r']}}}id")]
            for ruta_tabla in rels(z, ruta_hoja).values():
                if "/tables/" in ruta_tabla:
                    t = ET.fromstring(z.read(ruta_tabla))
                    out.append((hoja.get("name"), t.get("name") or t.get("displayName"), t.get("ref")))
    return out


def leer_tablas(contenido: bytes) -> dict[str, pd.DataFrame]:
    """{NOMBRE_TABLA_NORMALIZADO: DataFrame} con todas las tablas (ListObjects) del libro.
    pandas.read_excel lee hojas, no tablas con nombre; por eso se ubican las tablas en el
    XML y se leen sus rangos con openpyxl en modo read_only (rápido y con poca memoria)."""
    from openpyxl.utils.cell import range_boundaries

    wb = load_workbook(io.BytesIO(contenido), read_only=True, data_only=True)
    tablas: dict[str, pd.DataFrame] = {}
    try:
        for hoja, nombre, rango in _definiciones_tablas(contenido):
            c1, f1, c2, f2 = range_boundaries(rango)
            filas = list(wb[hoja].iter_rows(min_row=f1, max_row=f2, min_col=c1, max_col=c2, values_only=True))
            if not filas:
                continue
            columnas = [norm(h) for h in filas[0]]
            df = pd.DataFrame(filas[1:], columns=columnas, dtype=object)
            tablas[norm(nombre)] = df.dropna(how="all")
    finally:
        wb.close()
    return tablas


def _tabla(tablas: dict[str, pd.DataFrame], nombre: str, requeridas: list[str]) -> pd.DataFrame:
    clave = norm(nombre)
    if clave not in tablas:
        raise KeyError(f"No existe la tabla '{nombre}' en el Excel. Tablas encontradas: {sorted(tablas)}")
    df = tablas[clave]
    faltan = [c for c in map(norm, requeridas) if c not in df.columns]
    if faltan:
        raise ValueError(f"Tabla {nombre}: faltan columnas {faltan}. Columnas encontradas: {list(df.columns)}")
    return df


def _numero(s: pd.Series) -> pd.Series:
    return pd.to_numeric(s, errors="coerce")


def _texto(s: pd.Series) -> pd.Series:
    return s.map(lambda v: None if v is None or (isinstance(v, float) and pd.isna(v)) else " ".join(str(v).split()) or None)


def _texto_mayus(s: pd.Series) -> pd.Series:
    return _texto(s).map(lambda v: v.upper() if isinstance(v, str) else v)


def _a_fecha(v) -> date | None:
    """Fecha de Excel: datetime, número de serie o texto (dd/mm/aaaa o aaaa-mm-dd)."""
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return None
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    if isinstance(v, (int, float)):
        return (datetime(1899, 12, 30) + timedelta(days=float(v))).date()
    t = str(v).strip()
    for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y", "%Y/%m/%d", "%d/%m/%y"):
        try:
            return datetime.strptime(t[:10], fmt).date()
        except ValueError:
            continue
    return None


def _fecha(s: pd.Series) -> pd.Series:
    return s.map(_a_fecha)


def _completar_mes(df: pd.DataFrame) -> pd.DataFrame:
    df["anio"] = df["fecha_mes"].map(lambda d: d.year)
    df["mes"] = df["fecha_mes"].map(lambda d: d.month)
    df["mes_nombre"] = df["mes"].map(lambda m: MESES[m - 1])
    return df


# ----------------------------------------------------------------------
# PSTO  <-  BUDGETS PUNTO_VENTA.xlsx
# ----------------------------------------------------------------------
TABLAS_PSTO = [  # (tabla Excel, tipo_presupuesto, tiene columna LABORATORIO)
    ("BUD_VENTA", "Venta", False),
    ("BUD_UTILIDAD", "Utilidad Bruta", False),
    ("BUD_LE_PDV", "LE", True),
    ("BUD_LMED_PDV", "LMED", False),
    ("BUD_DESCTZ_PDV", "Descuento", False),
    ("BUD_DESCTZ_PDV8", "Flash", False),
]


def transformar_psto_pdv(tablas: dict[str, pd.DataFrame]) -> pd.DataFrame:
    partes = []
    for nombre, tipo, con_lab in TABLAS_PSTO:
        fijas = ["POS NUEVO", "ANO"] + (["LABORATORIO"] if con_lab else [])
        df = _tabla(tablas, nombre, fijas)
        meses = [m for m in MESES if m in df.columns]
        if not meses:
            raise ValueError(f"Tabla {nombre}: no tiene columnas de meses (ENERO..DICIEMBRE)")
        df = df[fijas + meses].copy()
        df["ANO"] = _numero(df["ANO"])
        df = df[df["ANO"] >= ANIO_MINIMO]
        largo = df.melt(id_vars=fijas, value_vars=meses, var_name="mes_nombre", value_name="presupuesto")
        largo["presupuesto"] = _numero(largo["presupuesto"])
        largo = largo[largo["presupuesto"] > 0]
        largo["mes"] = largo["mes_nombre"].map(lambda m: MESES.index(m) + 1)
        largo["anio"] = largo["ANO"].astype(int)
        largo["fecha_mes"] = [date(a, m, 1) for a, m in zip(largo["anio"], largo["mes"])]
        largo["empresa_general"] = _texto(largo["POS NUEVO"])
        largo["laboratorio"] = _texto(largo["LABORATORIO"]) if con_lab else None
        largo["tipo_presupuesto"] = tipo
        partes.append(largo)
    out = pd.concat(partes, ignore_index=True)
    out = out[out["empresa_general"].notna()]
    return out[["empresa_general", "laboratorio", "fecha_mes", "anio", "mes", "mes_nombre",
                "tipo_presupuesto", "presupuesto"]]


# ----------------------------------------------------------------------
# PSTO_VENDEDOR  <-  BUDGETS AUXILIARES.xlsx
# ----------------------------------------------------------------------
COLS_VEND = ["usuario_factura", "empresa_general", "laboratorio", "fecha_mes", "anio", "mes",
             "mes_nombre", "status", "tipo_presupuesto", "presupuesto"]


def _budget_simple(df: pd.DataFrame, tipo: str) -> pd.DataFrame:
    """LUNES MEDICINA, DESCUENTAZO y FLASH: misma estructura (USUARIO NUEVO, POS NUEVO, FECHA, STATUS, BUDGET)."""
    out = pd.DataFrame({
        "usuario_factura": _texto_mayus(df["USUARIO NUEVO"]),
        "empresa_general": _texto_mayus(df["POS NUEVO"]),
        "fecha_mes": _fecha(df["FECHA"]),          # el PBIX usa FECHA tal cual como FechaMes
        "status": _texto(df["STATUS"]),
        "presupuesto": _numero(df["BUDGET"]),
    })
    out = out[out["fecha_mes"].notna() & (out["presupuesto"] > 0)]
    out = out[out["fecha_mes"].map(lambda d: d.year >= ANIO_MINIMO)]
    out["laboratorio"] = None
    out["tipo_presupuesto"] = tipo
    return _completar_mes(out)[COLS_VEND] if len(out) else pd.DataFrame(columns=COLS_VEND)


def transformar_psto_vendedor(tablas: dict[str, pd.DataFrame]) -> pd.DataFrame:
    # Volumen / Utilidad: dos columnas de presupuesto -> dos filas
    vu = _tabla(tablas, "BUDGET_VOLUMEN_UTILIDAD_AUX",
                ["USUARIO NUEVO", "POS NUEVO", "PTO VOLUMEN", "PTO UTILIDAD", "MES NOMBRE", "AÑO", "STATUS"])
    vu = vu.assign(ANO=_numero(vu["ANO"]))
    vu = vu[vu["ANO"] >= ANIO_MINIMO]
    mes_nombre = _texto_mayus(vu["MES NOMBRE"])
    mes = mes_nombre.map(lambda m: MESES.index(m) + 1 if m in MESES else None)
    base = pd.DataFrame({
        "usuario_factura": _texto_mayus(vu["USUARIO NUEVO"]),
        "empresa_general": _texto_mayus(vu["POS NUEVO"]),
        "status": _texto(vu["STATUS"]),
        "anio": vu["ANO"],
        "mes": mes,
        "volumen": _numero(vu["PTO VOLUMEN"]),
        "utilidad": _numero(vu["PTO UTILIDAD"]),
    })
    base = base[base["mes"].notna()]
    vu_largo = base.melt(id_vars=["usuario_factura", "empresa_general", "status", "anio", "mes"],
                         value_vars=["volumen", "utilidad"], var_name="tipo_presupuesto", value_name="presupuesto")
    vu_largo["tipo_presupuesto"] = vu_largo["tipo_presupuesto"].map({"volumen": "Volumen", "utilidad": "Utilidad"})
    vu_largo = vu_largo[vu_largo["presupuesto"] > 0]
    vu_largo["fecha_mes"] = [date(int(a), int(m), 1) for a, m in zip(vu_largo["anio"], vu_largo["mes"])]
    vu_largo["laboratorio"] = None
    vu_largo = _completar_mes(vu_largo)[COLS_VEND]

    # LE: un laboratorio por columna -> unpivot
    fijas = ["USUARIO ANTERIOR", "USUARIO NUEVO", "NOMBRE", "FECHA", "POS ANTERIOR", "POS NUEVO", "STATUS"]
    le = _tabla(tablas, "BUDGET_LE_AUX", fijas)
    labs = [c for c in le.columns if c not in fijas and c]
    le = le.melt(id_vars=fijas, value_vars=labs, var_name="laboratorio", value_name="presupuesto")
    le_out = pd.DataFrame({
        "usuario_factura": _texto_mayus(le["USUARIO NUEVO"]),
        "empresa_general": _texto_mayus(le["POS NUEVO"]),
        "laboratorio": _texto_mayus(le["laboratorio"]),
        "fecha_mes": _fecha(le["FECHA"]),          # el PBIX usa FECHA tal cual como FechaMes
        "status": _texto(le["STATUS"]),
        "presupuesto": _numero(le["presupuesto"]),
    })
    le_out = le_out[le_out["fecha_mes"].notna() & (le_out["presupuesto"] > 0)]
    le_out = le_out[le_out["fecha_mes"].map(lambda d: d.year >= ANIO_MINIMO)]
    le_out["tipo_presupuesto"] = "LE"
    le_out = _completar_mes(le_out)[COLS_VEND] if len(le_out) else pd.DataFrame(columns=COLS_VEND)

    simples = ["USUARIO NUEVO", "POS NUEVO", "FECHA", "STATUS", "BUDGET"]
    out = pd.concat([
        vu_largo,
        le_out,
        _budget_simple(_tabla(tablas, "BUDGETS_LUNES_MEDICINA_AUX", simples), "Lunes Medicina"),
        _budget_simple(_tabla(tablas, "BUDGET_DESCUENTAZO_AUX", simples), "Descuentazo"),   # nombre real con U+00AD
        _budget_simple(_tabla(tablas, "BUDGET_DESCUENTAZO_AUX2", simples), "FLASH"),
    ], ignore_index=True)
    return out[out["usuario_factura"].notna()]


# ----------------------------------------------------------------------
# DIM_DESCT  <-  BASE_ID_FECHA.xlsx
# ----------------------------------------------------------------------
def transformar_fecha_descuento(tablas: dict[str, pd.DataFrame]) -> pd.DataFrame:
    df = _tabla(tablas, "DIM_FECHA_DESCT", ["FECHA", "TIPO", "CATEGORIA"])
    out = pd.DataFrame({
        "fecha": _fecha(df["FECHA"]),
        "tipo": _texto_mayus(df["TIPO"]),
        "categoria": _texto_mayus(df["CATEGORIA"]),
    })
    return out[out["fecha"].map(lambda d: d is not None and d >= date(2024, 1, 1))]


# ----------------------------------------------------------------------
# GUIA COMERCIAL  <-  PLANTILLA_GUIA COMERCIAL.xlsx
# ----------------------------------------------------------------------
MAPA_GUIA = {  # columna del Excel (normalizada) -> (columna ref, tipo)
    "CODIGO": ("codigo", "texto"),
    "DESCRIPCION": ("descripcion", "texto"),
    "FRACC": ("fracc", "numero"),
    "MARCA": ("marca", "texto"),
    "LABORATORIO": ("laboratorio", "texto"),
    "MECANICA": ("mecanica", "texto"),
    "CANTIDAD A COMPRAR": ("cantidad_a_comprar", "numero"),
    "UNIDAD / FRACCION": ("unidad_fraccion", "texto"),
    "ASUME PROVEEDOR": ("asume_proveedor", "numero"),
    "ASUME FC": ("asume_fc", "numero"),
    "% DSCTO TOTAL": ("pct_dscto_total", "numero"),
    "INICIO": ("inicio", "fecha"),
    "FIN": ("fin", "fecha"),
    "PVP ANTERIOR + IVA": ("pvp_anterior_iva", "numero"),
    "$ DSCTO": ("valor_dscto", "numero"),
    "PVP PROMO + IVA": ("pvp_promo_iva", "numero"),
    "CANTIDAD COMPRAR": ("cantidad_comprar", "numero"),
    "UTILIDAD": ("utilidad", "numero"),
    "MARGEN BRUTO": ("margen_bruto", "numero"),
    "LEGAL": ("legal", "texto"),
    "CAMPANA": ("campania", "texto"),
    "TIPO PROMOCION": ("tipo_promocion", "texto"),
    "FECHA_GUIA": ("fecha_guia", "fecha"),
}
DIAS = ["LUNES", "MARTES", "MIERCOLES", "JUEVES", "VIERNES", "SABADO", "DOMINGO"]


def _dia_promo(legal) -> str:
    t = norm(legal)
    if not t:
        return "OTRO"
    if "TODOS LOS DIAS" in t:
        return "TODOS LOS DIAS"
    return next((d for d in DIAS if d in t), "OTRO")


def transformar_guia_comercial(tablas: dict[str, pd.DataFrame]) -> pd.DataFrame:
    df = _tabla(tablas, "GUIA_COMERCIAL", ["CODIGO", "LEGAL", "FECHA_GUIA"])
    out = pd.DataFrame(index=df.index)
    for col_excel, (col, tipo) in MAPA_GUIA.items():
        if col_excel not in df.columns:
            log.warning("GUIA_COMERCIAL: no viene la columna '%s'; se deja vacía", col_excel)
            out[col] = None
            continue
        s = df[col_excel]
        out[col] = _numero(s).fillna(0) if tipo == "numero" else _fecha(s) if tipo == "fecha" else _texto(s)
    out["dia_promo"] = df["LEGAL"].map(_dia_promo)
    return out


# ----------------------------------------------------------------------
# Orígenes de los archivos
# ----------------------------------------------------------------------
@dataclass(frozen=True)
class InfoArchivo:
    id: str
    nombre: str
    etag: str              # huella del archivo: cambia cada vez que el archivo cambia
    modificado: str        # ISO 8601
    tamano: int


class FuenteArchivos(Protocol):
    def info_archivo(self, nombre: str) -> InfoArchivo: ...
    def descargar(self, nombre: str) -> bytes: ...


class FuenteLocal:
    """Excel descargados a una carpeta. El 'eTag' es fecha de modificación + tamaño."""

    def __init__(self, carpeta: Path) -> None:
        if not carpeta.is_dir():
            raise FileNotFoundError(f"No existe la carpeta SHAREPOINT_DIR: {carpeta}")
        self._carpeta = carpeta

    def _ruta(self, nombre: str) -> Path:
        ruta = self._carpeta / nombre
        if not ruta.is_file():
            hay = sorted(p.name for p in self._carpeta.glob("*.xlsx"))
            raise FileNotFoundError(f"No encuentro '{nombre}' en {self._carpeta}. Archivos .xlsx: {hay}")
        return ruta

    def info_archivo(self, nombre: str) -> InfoArchivo:
        st = self._ruta(nombre).stat()
        modificado = datetime.fromtimestamp(st.st_mtime, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        return InfoArchivo(str(self._ruta(nombre)), nombre, f"{st.st_mtime_ns}-{st.st_size}", modificado, st.st_size)

    def descargar(self, nombre: str) -> bytes:
        return self._ruta(nombre).read_bytes()


# ----------------------------------------------------------------------
# Catálogo y carga
# ----------------------------------------------------------------------
@dataclass(frozen=True)
class ArchivoSP:
    nombre: str                                            # nombre del archivo en Bases BI
    destino: str                                           # tabla ref
    transformar: Callable[[dict[str, pd.DataFrame]], pd.DataFrame]
    refresca: tuple[str, ...]                              # transformaciones de core a recalcular


ARCHIVOS = [
    ArchivoSP("BUDGETS PUNTO_VENTA.xlsx", "ref.psto_pdv", transformar_psto_pdv, ("psto",)),
    ArchivoSP("BUDGETS AUXILIARES.xlsx", "ref.psto_vendedor", transformar_psto_vendedor, ("psto_vendedor",)),
    ArchivoSP("BASE_ID_FECHA.xlsx", "ref.fecha_descuento", transformar_fecha_descuento, ("fact_ticket_desct",)),
    ArchivoSP("PLANTILLA_GUIA COMERCIAL.xlsx", "ref.guia_comercial", transformar_guia_comercial, ("guia_comercial",)),
]


def cargar_archivo(cliente: FuenteArchivos, con: duckdb.DuckDBPyConnection, a: ArchivoSP,
                   *, forzar: bool) -> tuple[ResultadoCarga, bool]:
    """Devuelve (resultado, hubo_cambios)."""
    res = ResultadoCarga(a.destino, "COMPLETA")
    info = cliente.info_archivo(a.nombre)
    filas = con.execute("SELECT etag FROM etl.control_archivo WHERE archivo = ?", [a.nombre]).fetchall()
    previo = filas[0] if filas else None
    if previo and previo[0] == info.etag and not forzar:
        log.info("%s sin cambios desde la última carga (modificado %s): se omite", a.nombre, info.modificado)
        res.mensaje, res.fin = "sin cambios", datetime.now()
        return res, False

    log.info("%s: leyendo %.1f MB (modificado %s)", a.nombre, info.tamano / 1e6, info.modificado)
    df = a.transformar(leer_tablas(cliente.descargar(a.nombre)))
    con.register("_df_sp", df)
    con.execute("BEGIN TRANSACTION")
    try:
        con.execute(f"DELETE FROM {a.destino}")
        con.execute(f"INSERT INTO {a.destino} BY NAME SELECT * FROM _df_sp")
        con.execute("INSERT OR REPLACE INTO etl.control_archivo VALUES (?, ?, ?, ?, ?, ?)",
                    [a.nombre, info.id, info.etag, info.modificado, len(df), datetime.now()])
        con.execute("COMMIT")
    except Exception:
        con.execute("ROLLBACK")
        raise
    finally:
        con.unregister("_df_sp")
    res.filas, res.lotes, res.fin = len(df), 1, datetime.now()
    log.info("%s -> %s: %s filas", a.nombre, a.destino, f"{len(df):,}")
    return res, True
