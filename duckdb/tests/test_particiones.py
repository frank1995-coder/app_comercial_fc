from datetime import date

from etl.particiones import Estrategia, Tabla, particiones_pendientes

INI = date(2025, 1, 1)
DIARIA = Tabla("x", "raw.x", Estrategia.DIARIA, columna_particion="periodo", reproceso=7)
MENSUAL = Tabla("y", "raw.y", Estrategia.MENSUAL, columna_particion="anio_mes",
                              granularidad_columna="mes", reproceso=1)


def test_primera_carga_diaria_trae_todo_el_historico():
    p = particiones_pendientes(DIARIA, marca_agua=None, inicio=INI, hoy=date(2025, 1, 10))
    assert [x.etiqueta for x in p] == [f"202501{d:02d}" for d in range(1, 11)]


def test_incremental_diaria_reprocesa_ventana():
    p = particiones_pendientes(DIARIA, marca_agua=20251205, inicio=INI, hoy=date(2025, 12, 7))
    assert p[0].etiqueta == "20251128" and p[-1].etiqueta == "20251207" and len(p) == 10


def test_reproceso_no_baja_de_la_fecha_inicial():
    p = particiones_pendientes(DIARIA, marca_agua=20250103, inicio=INI, hoy=date(2025, 1, 4))
    assert p[0].etiqueta == "20250101"


def test_mensual_reprocesa_mes_anterior_y_cruza_anio():
    p = particiones_pendientes(MENSUAL, marca_agua=202601, inicio=INI, hoy=date(2026, 1, 15))
    assert [x.etiqueta for x in p] == ["202512", "202601"]
    assert p[-1].hasta == date(2026, 1, 15)          # mes en curso hasta hoy
    assert p[0].periodo_desde == 20251201 and p[0].periodo_hasta == 20251231


def test_desde_forzado():
    p = particiones_pendientes(MENSUAL, marca_agua=202612, inicio=INI, hoy=date(2026, 12, 7),
                               desde_forzado=date(2026, 10, 15))
    assert [x.etiqueta for x in p] == ["202610", "202611", "202612"]


def test_completa():
    spec = Tabla("d", "raw.d", Estrategia.COMPLETA)
    assert [x.etiqueta for x in particiones_pendientes(spec, marca_agua=None, inicio=INI, hoy=INI)] == ["COMPLETA"]
