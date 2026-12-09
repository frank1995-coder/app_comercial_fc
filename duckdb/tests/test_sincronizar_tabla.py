"""SincronizarTabla con dobles en memoria: sin SQL Server ni DuckDB."""
from datetime import date

from etl.particiones import Estrategia, Tabla
from etl.pipeline import Regulador, SincronizarTabla

SPEC = Tabla("t", "raw.t", Estrategia.DIARIA, columna_particion="periodo")


class Lote:
    def __init__(self, n): self.num_rows = n


class FuenteFalsa:
    def __init__(self, filas_por_dia, falla_en=None, fallas=99):
        self.filas, self.falla_en, self.fallas = filas_por_dia, falla_en, fallas

    def extraer(self, spec, p, tam):
        if p.etiqueta == self.falla_en and self.fallas > 0:
            self.fallas -= 1
            raise ConnectionError("se cayó la red")
        n = self.filas
        while n > 0:
            yield Lote(min(tam, n)); n -= tam

    def validar(self, spec): return []


class AlmacenFalso:
    def __init__(self): self.publicadas, self.staging = [], 0
    def inicializar(self): pass
    def preparar_staging(self, spec): self.staging = 0
    def cargar_lote(self, spec, lote): self.staging += lote.num_rows; return lote.num_rows
    def publicar(self, spec, p, marca, filas): self.publicadas.append((p.etiqueta, marca, filas))
    def refrescar(self, t, m): pass


class EstadoFalso:
    def __init__(self, marca=None): self.marca, self.registros = marca, []
    def marca_agua(self, t): return self.marca
    def registrar(self, c, r): self.registros.append(r)


def _caso(fuente, almacen, estado, pausas):
    return SincronizarTabla(fuente, almacen, estado, Regulador(3, dormir=pausas.append),
                            tamano_lote=50_000, inicio=date(2025, 1, 1), reintentos=2,
                            espera_reintento=0, dormir=lambda s: None)


def test_lotes_de_50000_con_pausa_de_3s_entre_lotes():
    pausas, alm = [], AlmacenFalso()
    res, meses = _caso(FuenteFalsa(120_000), alm, EstadoFalso(), pausas).ejecutar(
        SPEC, "c1", hoy=date(2025, 1, 2))
    assert [r.lotes for r in res] == [3, 3] and [r.filas for r in res] == [120_000, 120_000]
    assert alm.publicadas == [("20250101", 20250101, 120_000), ("20250102", 20250102, 120_000)]
    # por día: 50k + 50k + 20k. Pausa tras cada lote completo y antes de cada nueva
    # consulta, salvo la primera de la corrida -> 2 + (1 + 2) = 5 pausas de 3 s
    assert pausas == [3, 3, 3, 3, 3]
    assert meses == {202501}


def test_reintenta_y_se_recupera():
    pausas, alm = [], AlmacenFalso()
    res, _ = _caso(FuenteFalsa(10, falla_en="20250101", fallas=1), alm, EstadoFalso(), pausas).ejecutar(
        SPEC, "c1", hoy=date(2025, 1, 1))
    assert res[0].ok and alm.publicadas[0][2] == 10


def test_si_falla_se_detiene_sin_dejar_huecos():
    alm = AlmacenFalso()
    res, meses = _caso(FuenteFalsa(10, falla_en="20250102"), alm, EstadoFalso(), []).ejecutar(
        SPEC, "c1", hoy=date(2025, 1, 5))
    assert [r.ok for r in res] == [True, False]          # 03, 04 y 05 no se intentan
    assert [p[0] for p in alm.publicadas] == ["20250101"]  # la marca de agua queda en el 01
    assert "ConnectionError" in res[-1].mensaje
