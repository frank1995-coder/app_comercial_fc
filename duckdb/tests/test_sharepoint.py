"""ETL de SharePoint con Excel sintéticos (mismas tablas y encabezados que los reales)."""
import io
from datetime import date, datetime

import pytest
from openpyxl import Workbook
from openpyxl.worksheet.table import Table

from etl.almacen import AlmacenDuckDB, abrir_duckdb
from etl.catalogo import DIMENSIONES, ORDEN_TRANSFORMACIONES, TRANSFORMACIONES_COMPLETAS
from etl.sharepoint import ARCHIVOS, FuenteLocal, InfoArchivo, cargar_archivo, leer_tablas, transformar_psto_vendedor

MESES = ["ENERO", "FEBRERO", "MARZO", "ABRIL", "MAYO", "JUNIO", "JULIO",
         "AGOSTO", "SEPTIEMBRE", "OCTUBRE", "NOVIEMBRE", "DICIEMBRE"]


def _libro(tablas: dict[str, list[list]]) -> bytes:
    wb = Workbook()
    wb.remove(wb.active)
    for i, (nombre, filas) in enumerate(tablas.items()):
        ws = wb.create_sheet(f"H{i}")
        for f in filas:
            ws.append(f)
        ultima = chr(ord("A") + len(filas[0]) - 1) if len(filas[0]) <= 26 else "Z"
        ws.add_table(Table(displayName=f"T{i}", ref=f"A1:{ultima}{len(filas)}"))
        ws.tables[f"T{i}"].name = nombre  # nombre real (puede tener U+00AD, que displayName no admite)
        tbl = ws.tables.pop(f"T{i}"); tbl.name = nombre; ws.tables[nombre] = tbl
    buf = io.BytesIO(); wb.save(buf)
    return buf.getvalue()


def _psto(con_lab=False):
    enc = ["POS ANTERIOR", "POS NUEVO", "AÑO"] + (["LABORATORIO"] if con_lab else []) + MESES
    fila = ["X", "pdv uno ", 2025] + (["Lab A"] if con_lab else []) + [100] + [0] * 11
    vieja = ["X", "PDV UNO", 2024] + (["Lab A"] if con_lab else []) + [5] * 12
    return [enc, fila, vieja]


SIMPLE = [["USUARIO NUEVO", "POS NUEVO", "FECHA", "STATUS", "BUDGET"],
          ["juan", "PDV UNO", datetime(2025, 12, 1), "ACTIVO", 50],
          ["juan", "PDV UNO", "15/12/2025", "ACTIVO", 0]]

EXCELS = {
    "BUDGETS PUNTO_VENTA.xlsx": _libro({
        "BUD_VENTA": _psto(), "BUD_UTILIDAD": _psto(), "BUD_LE_PDV": _psto(True),
        "BUD_LMED_PDV": _psto(), "BUD_DESCTZ_PDV": _psto(), "BUD_DESCTZ_PDV8": _psto(),
        "BUDGET_PROMO_POS": [["A"], [1]],            # tabla que el PBIX no usa: se ignora
    }),
    "BUDGETS AUXILIARES.xlsx": _libro({
        "BUDGET_VOLUMEN_UTILIDAD_AUX": [
            ["USUARIO NUEVO", "POS NUEVO", "PTO VOLUMEN", "PTO UTILIDAD", "MES NOMBRE", "AÑO", "STATUS"],
            [" juan", "PDV UNO", 1000, 200, "diciembre", 2025, "ACTIVO"]],
        "BUDGET_LE_AUX": [
            ["USUARIO ANTERIOR", "USUARIO NUEVO", "NOMBRE", "FECHA", "POS ANTERIOR", "POS NUEVO", "STATUS", "Lab A", "LAB B"],
            ["x", "JUAN", "Juan", 46000, "x", "PDV UNO", "ACTIVO", 10, None]],      # 46000 = serie de Excel (2025-12-09)
        "BUDGETS_LUNES_MEDICINA_AUX": SIMPLE,
        "BUDGET­_DESCUENTAZO_AUX": SIMPLE,         # con el guion suave invisible, como el real
        "BUDGET­_DESCUENTAZO_AUX2": SIMPLE,
    }),
    "BASE_ID_FECHA.xlsx": _libro({"DIM_FECHA_DESCT": [
        ["FECHA", "TIPO", "CATEGORIA"], [datetime(2025, 12, 1), "desct", "normal"], [datetime(2023, 1, 1), "D", "NORMAL"]]}),
    "PLANTILLA_GUIA COMERCIAL.xlsx": _libro({"GUIA_COMERCIAL": [
        ["CÓDIGO", "DESCRIPCIÓN", "LABORATORIO", "% DSCTO TOTAL", "$ DSCTO", "LEGAL", "CAMPAÑA", "INICIO", "FECHA_GUIA"],
        [123, "Prod", "Lab A", 0.2, None, "Válido solo los Miércoles", "Navidad", datetime(2025, 12, 1), datetime(2025, 12, 1)]]}),
}


class FuenteFalsa:
    def __init__(self): self.descargas = 0
    def info_archivo(self, nombre): return InfoArchivo("id-" + nombre, nombre, "etag-1", "2025-12-08T00:00:00Z", 10)
    def descargar(self, nombre): self.descargas += 1; return EXCELS[nombre]


@pytest.fixture
def con(tmp_path):
    c = abrir_duckdb(tmp_path / "sp.duckdb", memoria="1GB", hilos=2)
    AlmacenDuckDB(c).inicializar()
    yield c
    c.close()


def test_lee_tablas_con_guion_suave_y_tildes():
    t = leer_tablas(EXCELS["BUDGETS AUXILIARES.xlsx"])
    assert "BUDGET_DESCUENTAZO_AUX" in t and "ANO" in t["BUDGET_VOLUMEN_UTILIDAD_AUX"].columns


def test_psto_vendedor_unpivot_y_filtros():
    df = transformar_psto_vendedor(leer_tablas(EXCELS["BUDGETS AUXILIARES.xlsx"]))
    resumen = sorted(zip(df["tipo_presupuesto"], df["presupuesto"]))
    assert resumen == [("Descuentazo", 50), ("FLASH", 50), ("LE", 10), ("Lunes Medicina", 50),
                       ("Utilidad", 200), ("Volumen", 1000)]
    assert set(df["usuario_factura"]) == {"JUAN"}
    # igual que el PBIX: FECHA se usa tal cual (la de LE viene como serie de Excel 46000 = 2025-12-09)
    assert set(df["fecha_mes"]) == {date(2025, 12, 1), date(2025, 12, 9)}


def test_carga_completa_core_con_fk_e_incremental_por_etag(con):
    g = FuenteFalsa()
    for a in ARCHIVOS:
        res, cambio = cargar_archivo(g, con, a, forzar=False)
        assert res.ok and cambio
    q = lambda s: con.sql(s).fetchall()
    assert q("SELECT count(*) FROM ref.psto_pdv") == [(6,)]                         # 6 tablas x 1 mes >0 de 2025
    assert q("SELECT DISTINCT laboratorio FROM ref.psto_pdv WHERE tipo_presupuesto='LE'") == [("Lab A",)]
    assert q("SELECT fecha, categoria FROM ref.fecha_descuento") == [(date(2025, 12, 1), "NORMAL")]
    assert q("SELECT codigo, pct_dscto_total, valor_dscto, dia_promo, campania FROM ref.guia_comercial") == \
        [("123", 0.2, 0.0, "MIERCOLES", "Navidad")]

    alm = AlmacenDuckDB(con)
    for t in ORDEN_TRANSFORMACIONES:
        alm.refrescar(t, set() if t in TRANSFORMACIONES_COMPLETAS else {202512})
    # core con FK: PDV y laboratorios normalizados, usuario del presupuesto existe en dim_usuario
    assert q("SELECT DISTINCT empresa_general FROM core.psto") == [("PDV UNO",)]
    assert ("LAB A",) in q("SELECT laboratorio_unificado FROM core.dim_laboratorio")
    assert q("SELECT count(*) FROM core.psto_vendedor") == [(6,)]
    assert q("SELECT categoria FROM core.dim_desct WHERE fecha = DATE '2025-12-01'") == [("NORMAL",)]

    # segunda corrida: eTag igual -> no descarga nada
    antes = g.descargas
    for a in ARCHIVOS:
        _, cambio = cargar_archivo(g, con, a, forzar=False)
        assert not cambio
    assert g.descargas == antes
    # --forzar: vuelve a cargar y no duplica
    for a in ARCHIVOS:
        cargar_archivo(g, con, a, forzar=True)
    assert q("SELECT count(*) FROM ref.psto_pdv") == [(6,)]


def test_error_claro_si_falta_una_columna():
    from etl.sharepoint import transformar_fecha_descuento
    malo = leer_tablas(_libro({"DIM_FECHA_DESCT": [["FECHA", "TIPO"], [datetime(2025, 1, 1), "X"]]}))
    with pytest.raises(ValueError, match="faltan columnas"):
        transformar_fecha_descuento(malo)


def test_fuente_local_incremental(con, tmp_path):
    import os, time
    carpeta = tmp_path / "sharepoint"; carpeta.mkdir()
    for nombre, datos in EXCELS.items():
        (carpeta / nombre).write_bytes(datos)
    fuente = FuenteLocal(carpeta)
    assert all(cargar_archivo(fuente, con, a, forzar=False)[1] for a in ARCHIVOS)
    assert not any(cargar_archivo(fuente, con, a, forzar=False)[1] for a in ARCHIVOS)   # sin cambios
    ruta = carpeta / "BASE_ID_FECHA.xlsx"
    os.utime(ruta, ns=(time.time_ns(), time.time_ns() + 10**9))                          # "lo vuelves a descargar"
    cambios = [a.nombre for a in ARCHIVOS if cargar_archivo(fuente, con, a, forzar=False)[1]]
    assert cambios == ["BASE_ID_FECHA.xlsx"]


def test_fuente_local_avisa_que_archivo_falta(tmp_path):
    fuente = FuenteLocal(tmp_path)
    with pytest.raises(FileNotFoundError, match="No encuentro"):
        fuente.info_archivo("BUDGETS AUXILIARES.xlsx")
