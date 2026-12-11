"""Entidades del dominio comercial.

Registros*: lo que entrega el repositorio (grano PDV × mes).
Resto: lo que devuelven los casos de uso a cualquier adaptador de entrada (Streamlit, API...).
Todo es inmutable y sin dependencias de librerías externas.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from ..services.kpi_calculator import Banda, banda, crecimiento, cumplimiento, dividir


# ----------------------------------------------------------------------
# Registros (salida del puerto de repositorio)
# ----------------------------------------------------------------------
@dataclass(frozen=True)
class RegistroPdvMes:
    pdv: str                       # empresa_general (FC004)
    nombre: str
    zona: str | None
    region: str | None
    anio_mes: int                  # YYYYMM
    venta: float | None            # Venta Neta Producto Actual
    ub: float | None               # UB Producto
    transacciones: float | None    # Transacciones (FACT_TICKET)
    ppto_venta: float | None       # Psto Venta
    ppto_ub: float | None          # Psto UB
    zona_pdv: str | None = None    # zona principal del PDV (zona = la de la bodega que generó la fila)


@dataclass(frozen=True)
class RegistroLeMes:
    pdv: str
    anio_mes: int
    laboratorio: str
    venta: float | None            # Venta LE
    ub: float | None               # UB LE
    ppto: float | None             # Psto LE


@dataclass(frozen=True)
class RegistroLeDia:
    pdv: str
    laboratorio: str
    dia: int                       # día del mes
    venta: float                   # venta LE del día (no acumulada)


@dataclass(frozen=True)
class EstadoDatos:
    fecha_datos: date | None       # último día con venta (Fecha_Reporte del PBIX)
    ultimo_mes_producto: int | None  # último YYYYMM con venta por producto cargada
    ultima_carga: str | None       # cuándo corrió el ETL


# ----------------------------------------------------------------------
# Indicadores
# ----------------------------------------------------------------------
@dataclass(frozen=True)
class Metrica:
    """Un indicador con su presupuesto y su valor del año anterior."""

    actual: float | None = None
    presupuesto: float | None = None
    anterior: float | None = None

    @property
    def cumplimiento(self) -> float | None:
        return cumplimiento(self.actual, self.presupuesto)

    @property
    def crecimiento(self) -> float | None:
        return crecimiento(self.actual, self.anterior)

    @property
    def banda(self) -> Banda | None:
        return banda(self.cumplimiento)

    @property
    def faltante(self) -> float | None:
        """Cuánto falta para llegar al presupuesto (0 si ya se cumplió)."""
        if self.presupuesto is None:
            return None
        return max(0.0, self.presupuesto - (self.actual or 0.0))


@dataclass(frozen=True)
class ResumenPdv:
    pdv: str
    nombre: str
    zona: str | None
    region: str | None
    venta: Metrica
    ub: Metrica
    transacciones: Metrica
    ticket: Metrica                # venta / transacciones

    @property
    def margen(self) -> float | None:  # MB %
        return dividir(self.ub.actual, self.venta.actual)


@dataclass(frozen=True)
class ResumenGrupo:
    """Agregado de varios PDV (una zona o el total)."""

    nombre: str
    n_pdv: int
    venta: Metrica
    ub: Metrica
    transacciones: Metrica
    ticket: Metrica
    distribucion: dict[Banda, int] = field(default_factory=dict)  # PDV por banda de cumplimiento de venta

    @property
    def margen(self) -> float | None:
        return dividir(self.ub.actual, self.venta.actual)


@dataclass(frozen=True)
class PuntoMensual:
    anio_mes: int
    venta: float | None
    ppto: float | None
    anterior: float | None
    ub: float | None
    ppto_ub: float | None
    transacciones: float | None
    es_futuro: bool = False        # mes posterior a los datos (solo presupuesto)
    es_parcial: bool = False       # mes en curso: venta hasta la fecha de datos
    venta_proyectada: float | None = None  # solo en el mes en curso: venta ÷ días × días del mes

    @property
    def cumplimiento(self) -> float | None:
        return cumplimiento(self.venta, self.ppto)

    @property
    def crecimiento(self) -> float | None:
        return crecimiento(self.venta, self.anterior)


@dataclass(frozen=True)
class DetallePdv:
    resumen: ResumenPdv
    serie: list[PuntoMensual]      # todos los meses del año de corte
    lineas: list["ResumenLinea"]


@dataclass(frozen=True)
class CierrePdv:
    pdv: str
    nombre: str
    zona: str | None
    venta: Metrica                 # actual = venta a la fecha
    proyeccion: float | None
    ub: Metrica
    proyeccion_ub: float | None

    @property
    def cumplimiento_proyectado(self) -> float | None:
        return cumplimiento(self.proyeccion, self.venta.presupuesto)

    @property
    def banda_proyectada(self) -> Banda | None:
        return banda(self.cumplimiento_proyectado)


@dataclass(frozen=True)
class Cierre:
    corte_etiqueta: str
    dias_transcurridos: int
    dias_totales: int
    en_curso: bool                 # el mes aún no termina
    total: CierrePdv
    zonas: list[CierrePdv]
    pdvs: list[CierrePdv]

    @property
    def dias_restantes(self) -> int:
        return max(0, self.dias_totales - self.dias_transcurridos)

    def venta_diaria_requerida(self, c: CierrePdv) -> float | None:
        if not self.dias_restantes or c.venta.faltante is None:
            return None
        return c.venta.faltante / self.dias_restantes


@dataclass(frozen=True)
class PdvNuevo:
    resumen: ResumenPdv
    primer_mes: int                # YYYYMM de la primera venta
    meses_abierto: int
    venta_promedio: float | None
    serie: list[float | None]      # venta mensual desde la apertura (sparkline)


@dataclass(frozen=True)
class ResumenLinea:
    laboratorio: str
    venta: Metrica
    ub: Metrica
    mix: float | None              # participación en la venta LE total


@dataclass(frozen=True)
class FilaMatrizLe:
    pdv: str
    nombre: str
    zona: str | None
    total: Metrica
    por_laboratorio: dict[str, Metrica]


@dataclass(frozen=True)
class Lineas:
    total: Metrica
    mix_venta: float | None        # venta LE / venta total
    laboratorios: list[ResumenLinea]
    matriz: list[FilaMatrizLe]


@dataclass(frozen=True)
class Metadatos:
    cortes: list[int]              # YYYYMM disponibles (con venta o presupuesto)
    corte_defecto: int
    estado: EstadoDatos
    zonas: list[str]
    mes_parcial: int | None = None  # YYYYMM del mes en curso (venta incompleta, ppto completo)


# ----------------------------------------------------------------------
# Plan Centinela
# ----------------------------------------------------------------------
@dataclass(frozen=True)
class ComparacionPeriodo:
    """Un tramo de meses vs los mismos meses del año anterior (solo meses comparables)."""

    crec_venta: float | None
    crec_transacciones: float | None
    crec_ticket: float | None
    margen: float | None           # UB / venta del año actual
    margen_anterior: float | None  # mismo cálculo, año anterior
    venta_promedio_mes: float | None


@dataclass(frozen=True)
class FilaCentinela:
    pdv: str
    nombre: str
    zona: str | None
    antes: ComparacionPeriodo
    despues: ComparacionPeriodo
    cumplimiento_mes_curso: float | None   # proyectado


@dataclass(frozen=True)
class PlanCentinela:
    anio: int
    inicio: int                    # YYYYMM desde el que rige el descuento
    inicios_posibles: list[int]
    meses_antes: list[int]
    meses_despues: list[int]
    zonas: list[str]
    antes: ComparacionPeriodo
    despues: ComparacionPeriodo
    filas: list[FilaCentinela]
    serie: list[PuntoMensual]      # grupo completo, mes a mes
    venta_anio: Metrica = field(default_factory=Metrica)  # meses reales del año: venta, ppto, año anterior
    mes_curso: int | None = None   # YYYYMM en curso (proyectado)
    dia_curso: int | None = None
    venta_proyectada: float | None = None
    ppto_mes_curso: float | None = None
    bajo_95: int = 0

    @property
    def cumplimiento_mes_curso(self) -> float | None:
        return dividir(self.venta_proyectada, self.ppto_mes_curso)


# ----------------------------------------------------------------------
# Pareto de PDV críticos en LE
# ----------------------------------------------------------------------
@dataclass(frozen=True)
class GrupoPareto:
    zona: str
    laboratorio: str
    minimo: float
    pdvs: list[str]
    grupo_base: float | None       # cumplimiento proyectado del grupo al día base
    grupo_hoy: float | None
    zona_base: float | None
    zona_hoy: float | None
    cumplen: int                   # PDV del grupo que ya llegan a su mínimo
    mejoraron: int                 # PDV que subieron vs el día base
    tendencia: list[float | None]  # grupo, del día base al último día


@dataclass(frozen=True)
class CeldaPareto:
    hoy: float | None
    base: float | None


@dataclass(frozen=True)
class FilaPareto:
    pdv: str
    nombre: str
    zona: str
    por_laboratorio: dict[str, CeldaPareto | None]   # None = no está en el grupo de esa línea
    falta: float                   # $ proyectado que falta para llegar a los mínimos


@dataclass(frozen=True)
class ParetoLE:
    anio_mes: int
    dia_base: int
    dia_actual: int
    dias_mes: int
    corte_pareto: float            # 0.8 = PDV que suman el 80 % de la brecha
    grupos: list[GrupoPareto]
    filas: list[FilaPareto]
    dia_fijacion: int = 9          # día configurado para fijar el grupo

    @property
    def grupo_fijo(self) -> bool:
        return self.dia_actual >= self.dia_fijacion


# ----------------------------------------------------------------------
# Presupuesto por vendedor (página "Presp Vendedor" del PBIX)
# ----------------------------------------------------------------------
@dataclass(frozen=True)
class RegistroVentaVendedor:
    """Venta de un vendedor en una bodega (grano: usuario × PDV × zona de la bodega) en un mes."""
    usuario: str
    nombre: str | None
    puesto: str | None
    pdv: str | None
    zona: str | None
    venta: float | None
    ub: float | None


@dataclass(frozen=True)
class RegistroPresupuestoVendedor:
    """PSTO_VENDEDOR de un mes: un vendedor en un PDV con su estado (FIJO / BACKUP)."""
    usuario: str
    nombre: str | None
    puesto: str | None
    pdv: str
    status: str | None
    ppto_venta: float | None     # tipo 'Volumen'
    ppto_ub: float | None        # tipo 'Utilidad'
    zonas: tuple[str, ...]       # zonas de las bodegas de ese PDV


@dataclass(frozen=True)
class FilaVendedor:
    """Una fila de la tabla (o el total), con las medidas del PBI."""
    usuario: str | None
    nombre: str
    puesto: str | None
    venta: float | None
    venta_proy: float | None
    ppto_venta: float | None
    meta_diaria: float | None
    cumpl_venta: float | None
    cumpl_venta_proy: float | None
    ub: float | None
    ub_proy: float | None
    ppto_ub: float | None
    cumpl_ub: float | None
    cumpl_ub_proy: float | None
    n_pdv: int = 0


@dataclass(frozen=True)
class TablaVendedores:
    status: str
    total: FilaVendedor
    filas: tuple[FilaVendedor, ...]


@dataclass(frozen=True)
class PresupuestoVendedores:
    anio_mes: int
    zona: str | None
    pdv: str | None
    fecha_reporte: date | None
    dias_transcurridos: int
    dias_totales: int
    fijos: TablaVendedores
    backups: TablaVendedores
    sin_presupuesto: TablaVendedores   # venden en el filtro pero no tienen PSTO_VENDEDOR (el PBI no los muestra)


@dataclass(frozen=True)
class UbicacionBodega:
    """Coordenadas de una bodega (core.dim_bodega.latitud / longitud) y el PDV al que pertenece."""
    codigo: str
    nombre: str | None
    pdv: str
    zona: str | None
    latitud: float
    longitud: float
