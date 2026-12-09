"""Pipeline completo contra DuckDB real, con una fuente falsa en memoria (pyarrow)."""
from datetime import date

import pyarrow as pa
import pytest

from etl.almacen import AlmacenDuckDB, EstadoEtlDuckDB, abrir_duckdb
from etl.catalogo import (ORDEN_TRANSFORMACIONES, TRANSFORMACIONES_COMPLETAS, TRANSFORMACIONES_SIEMPRE,
                          construir_catalogo)
from etl.config import Config
from etl.pipeline import EjecutarEtl, Regulador, SincronizarTabla

HOY = date(2025, 12, 2)   # martes; el 1 de dic de 2025 es lunes


def _datos(spec, p):
    d1, d2 = 20251201, 20251202
    if spec.nombre == "dim_bodega":
        return {"id_bodega": [1, 2], "codigo": ["A", "B"], "nombre": ["PDV A", "PDV B"],
                "zona_comercial": ["Z1", "Z1"], "empresa_general": ["EA", "EB"], "region": ["R"] * 2,
                "provincia": ["P"] * 2, "canton": ["C"] * 2, "supervisor_venta": ["S"] * 2}
    if spec.nombre == "dim_producto":
        return {"id_producto": [10, 20], "nombre": ["X", "Y"], "generico": ["N", "N"],
                "tipo_producto": ["P", "P"], "aplica_iva": ["N", "S"], "linea_1": ["L", "L"], "linea_2": ["M", "M"]}
    if spec.nombre == "dim_le":
        return {"id_laboratorio": [5], "categoria": ["LE"], "id_producto": [10], "periodo_inicio": [20251201],
                "periodo_fin": [20251231], "campo_clave": [10 * 1000000 + 202512], "laboratorio_unificado": ["LAB"]}
    if spec.nombre == "dim_usuario":
        return {"id_usuario": [7], "login": ["juan "], "nombre": ["Juan"], "numero_identificacion": ["09"]}
    if spec.nombre == "dim_persona":
        return {"id_persona": [70], "documento_identidad": ["09"], "puesto": ["AUXILIAR"]}
    if spec.nombre == "fact_pdv_mes":
        return {"periodo": [d1, d2], "id_bodega": [1, 1], "fecha": [date(2025, 12, 1), date(2025, 12, 2)],
                "venta_comercial": [100.0, 50.0], "utilidad_bruta_comercial": [30.0, 10.0]}
    if spec.nombre == "fact_acumulado_usuario":
        return {"anio_mes": [202512] * 3, "id_bodega": [1, 1, 99], "id_producto": [10, 20, 10],
                "usuario_factura": ["juan", "FACTAUDI", "juan"], "venta_neta": [80.0, 5.0, 1.0],
                "utilidad_bruta_neta": [20.0, 1.0, 1.0], "cantidad_vendida": [2.0, 1.0, 1.0],
                "descuento_neto": [0.0] * 3, "descuento_venta": [0.0] * 3}
    if spec.nombre == "fact_venta_cabecera":
        per = p.periodo_desde
        return {"id_venta_cab": [per * 10 + 1, per * 10 + 2], "periodo": [per, per], "id_bodega": [1, 1],
                "usuario_factura": [" juan", "FACTAUDI"]}
    if spec.nombre == "fact_venta_detalle":
        per = p.periodo_desde
        return {"periodo": [per] * 3, "fecha": [None] * 3, "id_venta_cab": [per * 10 + 1] * 2 + [per * 10 + 2],
                "id_bodega": [1] * 3, "id_producto": [10, 20, 10], "usuario_factura": ["juan", "juan", "FACTAUDI"],
                "subtotal": [10.0, 5.0, 3.0], "devolucion": [0.0] * 3, "costo_venta": [6.0, 3.0, 1.0],
                "costo_devolucion": [0.0] * 3, "valor_recuperar": [0.0] * 3, "costo_bonificacion": [0.0] * 3,
                "cantidad_vendida": [1.0] * 3}
    raise KeyError(spec.nombre)


class FuenteMemoria:
    def extraer(self, spec, p, tam):
        t = pa.table(_datos(spec, p))
        for i in range(0, t.num_rows, tam):
            yield t.slice(i, tam)

    def validar(self, spec): return []


@pytest.fixture
def con(tmp_path):
    c = abrir_duckdb(tmp_path / "t.duckdb", memoria="1GB", hilos=2)
    yield c
    c.close()


def _etl(con):
    cfg = Config("srv", "db", "u", "p", inicio=date(2025, 12, 1), tamano_lote=1)
    alm, est = AlmacenDuckDB(con), EstadoEtlDuckDB(con)
    sinc = SincronizarTabla(FuenteMemoria(), alm, est, Regulador(0), tamano_lote=1, inicio=cfg.inicio)
    return EjecutarEtl(sinc, alm, construir_catalogo(cfg), ORDEN_TRANSFORMACIONES,
                       TRANSFORMACIONES_COMPLETAS, cfg.inicio, TRANSFORMACIONES_SIEMPRE)


def test_pipeline_completo_y_reejecucion_idempotente(con):
    r = _etl(con).ejecutar(hoy=HOY)
    assert not r.errores and r.meses_afectados == {202512}
    q = lambda s: con.sql(s).fetchall()

    # raw: lotes de 1 fila -> el detalle (3 filas/día) llega en 3 lotes
    assert q("SELECT count(*) FROM raw.fact_venta_detalle") == [(6,)]
    # core.fact_producto: excluye auditoría y la bodega 99 (INNER JOIN con dim_bodega), normaliza usuario
    assert q("SELECT usuario_factura, venta_neta FROM core.fact_producto") == [("JUAN", 80.0)]
    # tickets del mes por PDV incluye auditoría (igual que el PBIX)
    assert q("SELECT DISTINCT ticket_mes FROM core.fact_pdv_mes") == [(4,)]
    assert q("SELECT usuario_factura, ticket_mes FROM core.fact_ticket") == [("JUAN", 2)]
    # LE: solo producto 10, ticket de auditoría fuera
    assert q("SELECT venta_neta_le, tickets_le FROM core.fact_ticket_le") == [(20.0, 2)]
    # LM: solo el lunes 2025-12-01
    assert q("SELECT venta_neta_lm, tickets_lm FROM core.fact_ticket_lm") == [(15.0, 1)]
    assert ("JUAN", "Operativo", "AUXILIAR") in q("SELECT usuario_factura, tipo_usuario, puesto FROM core.dim_usuario")
    assert ("FACTAUDI", "Auditoría") in q("SELECT usuario_factura, tipo_usuario FROM core.dim_usuario")
    # FK: el detalle (sin auditoría) quedó relacionado y la bodega 99 de raw no existe -> no rompe nada
    assert q("SELECT count(*) FROM core.fact_venta_detalle") == [(4,)]
    assert q("SELECT count(*) FROM core.fact_producto WHERE campo_clave IS NOT NULL") == [(1,)]   # producto 10 es LE
    assert q("SELECT ultima_particion FROM etl.control_carga WHERE tabla='fact_venta_detalle'") == [(20251202,)]

    # Re-ejecutar no duplica (cada partición se reemplaza)
    _etl(con).ejecutar(hoy=HOY)
    assert q("SELECT count(*) FROM raw.fact_venta_detalle") == [(6,)]
    assert q("SELECT count(*) FROM core.fact_ticket") == [(1,)]


def test_fk_rechaza_huerfanos_y_protege_dimensiones(con):
    _etl(con).ejecutar(hoy=HOY)
    with pytest.raises(Exception, match="foreign key"):
        con.execute("INSERT INTO core.fact_ticket VALUES (202512, DATE '2025-12-01', 12345, 'JUAN', 1)")
    with pytest.raises(Exception, match="foreign key"):
        con.execute("DELETE FROM core.dim_bodega WHERE id_bodega = 1")
    assert len(con.sql("SELECT * FROM etl.relaciones").fetchall()) >= 30


def test_huerfanos_van_al_miembro_desconocido(con):
    _etl(con).ejecutar(hoy=HOY)
    con.execute("INSERT INTO raw.fact_venta_cabecera VALUES (777, 20251202, 555, 'PEDRO', now())")
    con.execute("INSERT INTO raw.fact_venta_detalle (periodo, id_venta_cab, id_bodega, id_producto, usuario_factura, subtotal, devolucion)"
                " VALUES (20251202, 777, 555, 999, 'PEDRO', 1, 0)")
    for t in ORDEN_TRANSFORMACIONES:
        AlmacenDuckDB(con).refrescar(t, set() if t in TRANSFORMACIONES_COMPLETAS else {202512})
    assert con.sql("SELECT id_bodega, id_producto FROM core.fact_venta_detalle WHERE id_venta_cab = 777").fetchall() == [(-1, -1)]


def test_dias_descuento_se_relacionan_y_se_pueden_remarcar(con):
    con.execute("CREATE SCHEMA IF NOT EXISTS ref")
    _etl(con).ejecutar(hoy=HOY)
    con.execute("INSERT INTO ref.fecha_descuento (fecha, tipo, categoria) VALUES (DATE '2025-12-02', 'DESCT', 'normal')")
    alm = AlmacenDuckDB(con)
    for t in ORDEN_TRANSFORMACIONES:
        alm.refrescar(t, set() if t in TRANSFORMACIONES_COMPLETAS else {202512})
    assert con.sql("SELECT categoria, tickets_descuento FROM core.fact_ticket_desct").fetchall() == [("NORMAL", 1)]
    # cambiar la marca de un día ya referenciado por hechos no rompe las FK
    con.execute("UPDATE ref.fecha_descuento SET categoria = 'FLASH'")
    for t in ORDEN_TRANSFORMACIONES:
        alm.refrescar(t, set() if t in TRANSFORMACIONES_COMPLETAS else {202512})
    assert con.sql("SELECT categoria FROM core.fact_ticket_desct").fetchall() == [("FLASH",)]
