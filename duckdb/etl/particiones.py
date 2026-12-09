"""Qué se carga, cómo se parte y qué partición toca en cada corrida (lógica pura, sin BD)."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from enum import Enum


class Estrategia(str, Enum):
    """Cómo se sincroniza una tabla."""

    COMPLETA = "completa"   # snapshot: se reemplaza la tabla entera (dimensiones)
    DIARIA = "diaria"       # se reemplaza una partición por día   (periodo YYYYMMDD)
    MENSUAL = "mensual"     # se reemplaza una partición por mes   (periodo YYYYMM)


class Origen(str, Enum):
    PRINCIPAL = "principal"   # DwFarmCorp
    RRHH = "rrhh"             # DwFarmCorpHR


@dataclass(frozen=True)
class Tabla:
    """Contrato de una tabla del ETL.

    nombre:            identificador lógico (= nombre del .sql de extracción)
    destino:           tabla en el almacén (ej. 'raw.fact_venta_detalle')
    estrategia:        ver Estrategia
    columna_particion: columna del destino que identifica la partición
                       (DIARIA: periodo YYYYMMDD; MENSUAL: periodo YYYYMMDD o anio_mes YYYYMM)
    granularidad_columna: 'dia' si la columna guarda YYYYMMDD, 'mes' si guarda YYYYMM
    reproceso:         cuántas particiones hacia atrás se vuelven a cargar en cada corrida
                       (datos que llegan tarde: devoluciones, ajustes, cierres de mes)
    refresca:          transformaciones de core que dependen de esta tabla
    """

    nombre: str
    destino: str
    estrategia: Estrategia
    origen: Origen = Origen.PRINCIPAL
    columna_particion: str | None = None
    granularidad_columna: str = "dia"
    reproceso: int = 0
    refresca: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if self.estrategia is not Estrategia.COMPLETA and not self.columna_particion:
            raise ValueError(f"{self.nombre}: una carga incremental necesita columna_particion")

    @property
    def es_incremental(self) -> bool:
        return self.estrategia is not Estrategia.COMPLETA


@dataclass(frozen=True)
class Particion:
    """Rango cerrado [desde, hasta] de fechas que se reemplaza como una unidad."""

    desde: date
    hasta: date
    etiqueta: str                      # '20251203', '202512' o 'COMPLETA'

    @property
    def periodo_desde(self) -> int:    # YYYYMMDD
        return int(self.desde.strftime("%Y%m%d"))

    @property
    def periodo_hasta(self) -> int:
        return int(self.hasta.strftime("%Y%m%d"))

    @property
    def anio_mes(self) -> int:         # YYYYMM del inicio
        return self.desde.year * 100 + self.desde.month

    def meses(self) -> set[int]:
        """Meses (YYYYMM) que toca la partición."""
        out, y, m = set(), self.desde.year, self.desde.month
        while (y, m) <= (self.hasta.year, self.hasta.month):
            out.add(y * 100 + m)
            y, m = (y + 1, 1) if m == 12 else (y, m + 1)
        return out


COMPLETA = Particion(date.min, date.max, "COMPLETA")


@dataclass
class ResultadoCarga:
    tabla: str
    particion: str
    filas: int = 0
    lotes: int = 0
    ok: bool = True
    mensaje: str | None = None
    inicio: datetime = field(default_factory=datetime.now)
    fin: datetime | None = None


@dataclass
class ResumenCorrida:
    id_corrida: str
    resultados: list[ResultadoCarga] = field(default_factory=list)
    meses_afectados: set[int] = field(default_factory=set)
    transformaciones: list[str] = field(default_factory=list)

    @property
    def errores(self) -> list[ResultadoCarga]:
        return [r for r in self.resultados if not r.ok]

    @property
    def filas(self) -> int:
        return sum(r.filas for r in self.resultados if r.ok)


# ----------------------------------------------------------------------


def _mes_siguiente(d: date) -> date:
    return date(d.year + (d.month == 12), d.month % 12 + 1, 1)


def _fin_de_mes(d: date) -> date:
    return _mes_siguiente(d) - timedelta(days=1)


def periodo_a_fecha(valor: int) -> date:
    """20251203 -> date(2025,12,3);  202512 -> date(2025,12,1)."""
    s = str(valor)
    return date(int(s[:4]), int(s[4:6]), int(s[6:8]) if len(s) == 8 else 1)


def particiones_pendientes(
    spec: Tabla,
    *,
    marca_agua: int | None,
    inicio: date,
    hoy: date,
    desde_forzado: date | None = None,
) -> list[Particion]:
    """Particiones que hay que (re)cargar en esta corrida.

    - Primera vez (sin marca de agua): desde `inicio` hasta hoy -> carga histórica.
    - Siguientes: desde (marca de agua - reproceso) hasta hoy -> incremental con
      ventana de reproceso para capturar ajustes tardíos.
    - `desde_forzado` permite recargar un rango a mano (ej. --desde 20251101).
    Nunca se generan particiones anteriores a `inicio` ni posteriores a hoy.
    """
    if spec.estrategia is Estrategia.COMPLETA:
        return [COMPLETA]

    if desde_forzado:
        desde = desde_forzado
    elif marca_agua is None:
        desde = inicio
    else:
        ultima = periodo_a_fecha(marca_agua)
        if spec.estrategia is Estrategia.DIARIA:
            desde = ultima - timedelta(days=spec.reproceso)
        else:
            desde = date(ultima.year, ultima.month, 1)
            for _ in range(spec.reproceso):
                desde = date(desde.year - (desde.month == 1), (desde.month - 2) % 12 + 1, 1)
    desde = max(desde, inicio)

    out: list[Particion] = []
    if spec.estrategia is Estrategia.DIARIA:
        d = desde
        while d <= hoy:
            out.append(Particion(d, d, d.strftime("%Y%m%d")))
            d += timedelta(days=1)
    else:  # MENSUAL
        d = date(desde.year, desde.month, 1)
        while d <= hoy:
            ini = max(d, inicio)
            out.append(Particion(ini, min(_fin_de_mes(d), hoy), d.strftime("%Y%m")))
            d = _mes_siguiente(d)
    return out


def valor_marca_agua(spec: Tabla, particion: Particion) -> int | None:
    """Lo que se guarda como marca de agua tras publicar una partición."""
    if spec.estrategia is Estrategia.COMPLETA:
        return None
    if spec.estrategia is Estrategia.DIARIA:
        return particion.periodo_desde
    return particion.anio_mes
