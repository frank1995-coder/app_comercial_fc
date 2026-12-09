import pytest

from dashboard_farma.domain.services.kpi_calculator import Banda, banda, crecimiento, cumplimiento, proyectar, sumar
from dashboard_farma.domain.value_objects import Alcance, Corte


@pytest.mark.parametrize("c,b", [(1.0, Banda.GE100), (0.97, Banda.B95), (0.95, Banda.B95),
                                 (0.92, Banda.B90), (0.899, Banda.LT90), (None, None)])
def test_bandas(c, b):
    assert banda(c) is b


def test_divisiones_seguras():
    assert cumplimiento(10, 0) is None and cumplimiento(None, 5) is None
    assert crecimiento(110, 100) == pytest.approx(0.1)
    assert proyectar(100, 0, 30) is None and proyectar(100, 10, 30) == 300
    assert sumar([None, None]) is None and sumar([1, None, 2]) == 3


def test_corte():
    c = Corte(2026, 3)
    assert c.meses(Alcance.ACUMULADO) == [202601, 202602, 202603]
    assert c.meses(Alcance.MES) == [202603]
    assert c.etiqueta == "Mar 2026" and Corte.desde_anio_mes(202512) == Corte(2025, 12)
    with pytest.raises(ValueError):
        Corte(2026, 13)
