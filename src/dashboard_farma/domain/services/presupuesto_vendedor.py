"""Página "Presp Vendedor" del PBIX GESTION PRESUPUESTO, calculada igual que el PBI.

Medidas replicadas tal cual (incluidas sus particularidades, a pedido del usuario):
- Venta Neta / Utilidad Bruta: SUM(FACT_PRODUCTO) del vendedor en las bodegas del filtro.
- Presp Venta / Psto UB Vendedor: PSTO_VENDEDOR tipo 'Volumen' / 'Utilidad' de los PDV del filtro.
- Venta proy = Venta / Dias Transcurridos × Dias Totales Periodo (UB proy igual).
  Dias Transcurridos cuenta los días del mes hasta Fecha_Reporte = MIN(fin del mes, última fecha cargada).
- meta diaria vneta = MAX(0, Presp − Venta) / días que le quedan al mes de HOY (usa TODAY() en el PBI,
  por eso en meses cerrados no sale 0). En el total se calcula sobre los totales, no sumando filas.
- %Venta, %Venta Proy, %UB, %UB Proy = DIVIDE(..., presupuesto).
- Tabla FIJOS: vendedores con PSTO_VENDEDOR[status] = FIJO. BACKUPS: status BACKUP y venta > 0.
- Los vendedores que venden en el filtro sin PSTO_VENDEDOR no salen en el PBI; aquí se devuelven
  aparte (sin_presupuesto) para poder conciliar con la venta de la zona.
"""
from __future__ import annotations

from calendar import monthrange
from collections import defaultdict
from collections.abc import Iterable
from datetime import date

from ..entities import (
    FilaVendedor, PresupuestoVendedores, RegistroPresupuestoVendedor, RegistroVentaVendedor, TablaVendedores,
)
from .kpi_calculator import dividir, sumar

FIJO, BACKUP, SIN_PPTO = "FIJO", "BACKUP", "SIN PRESUPUESTO"


def dias_del_corte(anio_mes: int, fecha_datos: date | None) -> tuple[int, int, date]:
    """(Dias Transcurridos, Dias Totales Periodo, Fecha_Reporte) del PBI."""
    anio, mes = divmod(anio_mes, 100)
    total = monthrange(anio, mes)[1]
    inicio, fin = date(anio, mes, 1), date(anio, mes, total)
    reporte = min(fin, fecha_datos) if fecha_datos else fin
    transcurridos = (reporte - inicio).days + 1 if reporte >= inicio else 0
    return transcurridos, total, reporte


def dias_restantes(hoy: date) -> int:
    """DAY(EOMONTH(TODAY(),0)) − DAY(TODAY()) + 1."""
    return monthrange(hoy.year, hoy.month)[1] - hoy.day + 1


def _fila(usuario: str | None, nombre: str, puesto: str | None, venta: float | None, ub: float | None,
          ppto_venta: float | None, ppto_ub: float | None, transcurridos: int, totales: int, restantes: int,
          n_pdv: int = 0) -> FilaVendedor:
    def proy(v: float | None) -> float | None:
        if v is None:
            return None
        return (v / transcurridos * totales) if transcurridos else 0.0      # DIVIDE(..., 0)

    venta_proy, ub_proy = proy(venta), proy(ub)
    meta = max(0.0, (ppto_venta or 0.0) - (venta or 0.0)) / restantes if restantes else 0.0
    return FilaVendedor(
        usuario=usuario, nombre=nombre, puesto=puesto, venta=venta, venta_proy=venta_proy, ppto_venta=ppto_venta,
        meta_diaria=meta, cumpl_venta=dividir(venta, ppto_venta), cumpl_venta_proy=dividir(venta_proy, ppto_venta),
        ub=ub, ub_proy=ub_proy, ppto_ub=ppto_ub, cumpl_ub=dividir(ub, ppto_ub), cumpl_ub_proy=dividir(ub_proy, ppto_ub),
        n_pdv=n_pdv,
    )


def calcular(ventas: Iterable[RegistroVentaVendedor], pptos: Iterable[RegistroPresupuestoVendedor], *,
             anio_mes: int, fecha_datos: date | None, hoy: date, zona: str | None = None,
             pdv: str | None = None) -> PresupuestoVendedores:
    transcurridos, totales, reporte = dias_del_corte(anio_mes, fecha_datos)
    restantes = dias_restantes(hoy)

    ventas = [v for v in ventas if (zona is None or v.zona == zona) and (pdv is None or v.pdv == pdv)]
    pptos = [p for p in pptos if (zona is None or zona in p.zonas) and (pdv is None or p.pdv == pdv)]

    nombres: dict[str, tuple[str, str | None]] = {}
    venta_u: dict[str, list[float | None]] = defaultdict(list)
    ub_u: dict[str, list[float | None]] = defaultdict(list)
    pdvs_u: dict[str, set[str]] = defaultdict(set)
    for v in ventas:
        venta_u[v.usuario].append(v.venta)
        ub_u[v.usuario].append(v.ub)
        if v.pdv and v.venta:
            pdvs_u[v.usuario].add(v.pdv)
        nombres.setdefault(v.usuario, (v.nombre or v.usuario, v.puesto))
    for p in pptos:
        nombres.setdefault(p.usuario, (p.nombre or p.usuario, p.puesto))

    def tabla(status: str, usuarios: dict[str, tuple[float | None, float | None]], solo_con_venta: bool) -> TablaVendedores:
        filas = []
        for u, (pv, pub) in usuarios.items():
            venta, ub = sumar(venta_u.get(u, ())), sumar(ub_u.get(u, ()))
            if solo_con_venta and not (venta and venta > 0):
                continue
            nombre, puesto = nombres.get(u, (u, None))
            filas.append(_fila(u, nombre, puesto, venta, ub, pv, pub, transcurridos, totales, restantes,
                               len(pdvs_u.get(u, ()))))
        filas.sort(key=lambda f: -(f.venta or 0))
        total = _fila(None, "Total", None, sumar(f.venta for f in filas), sumar(f.ub for f in filas),
                      sumar(f.ppto_venta for f in filas), sumar(f.ppto_ub for f in filas),
                      transcurridos, totales, restantes)
        return TablaVendedores(status=status, total=total, filas=tuple(filas))

    def por_status(status: str) -> dict[str, tuple[float | None, float | None]]:
        pv: dict[str, list[float | None]] = defaultdict(list)
        pub: dict[str, list[float | None]] = defaultdict(list)
        for p in pptos:
            if (p.status or "").upper() == status:
                pv[p.usuario].append(p.ppto_venta)
                pub[p.usuario].append(p.ppto_ub)
        return {u: (sumar(pv[u]), sumar(pub[u])) for u in pv}

    con_ppto = {p.usuario for p in pptos}
    sin = {u: (None, None) for u in venta_u if u not in con_ppto}
    return PresupuestoVendedores(
        anio_mes=anio_mes, zona=zona, pdv=pdv, fecha_reporte=reporte,
        dias_transcurridos=transcurridos, dias_totales=totales,
        fijos=tabla(FIJO, por_status(FIJO), solo_con_venta=False),
        backups=tabla(BACKUP, por_status(BACKUP), solo_con_venta=True),    # "Solo aparecerán los backups con venta > 0"
        sin_presupuesto=tabla(SIN_PPTO, sin, solo_con_venta=True),
    )
