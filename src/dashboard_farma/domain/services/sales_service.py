"""Casos de uso comerciales: implementan el puerto de entrada ConsultasComerciales.

Reciben el repositorio (puerto de salida) por constructor. Traen los datos al grano
PDV × mes una sola vez (memoria con caducidad) y calculan en memoria todos los cortes:
son unos miles de filas, así que filtrar y agregar en Python es inmediato.
"""
from __future__ import annotations

import threading
import time
from collections import defaultdict
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import date

from ..entities import (
    CeldaPareto, ComparacionPeriodo, FilaCentinela, FilaPareto, GrupoPareto, ParetoLE, PlanCentinela,
    Cierre, CierrePdv, DetallePdv, EstadoDatos, FilaMatrizLe, Lineas, Metadatos, Metrica,
    PdvNuevo, PresupuestoVendedores, PuntoMensual, UbicacionBodega, RegistroLeMes, RegistroPdvMes, ResumenGrupo, ResumenLinea, ResumenPdv,
)
from ..ports import RepositorioComercial
from ..value_objects.date_range import Alcance, Corte
from . import presupuesto_vendedor
from .kpi_calculator import Banda, dividir, proyectar, sumar

SIN_ZONA = "SIN ZONA"


_CAMPOS = ("venta", "ub", "transacciones", "ppto_venta", "ppto_ub")


def _sumar_registros(regs: list[RegistroPdvMes], zona: str | None) -> RegistroPdvMes:
    r0 = regs[0]
    valores = {c: sumar(getattr(r, c) for r in regs) for c in _CAMPOS}
    return RegistroPdvMes(pdv=r0.pdv, nombre=r0.nombre, zona=zona, region=r0.region, anio_mes=r0.anio_mes,
                          zona_pdv=zona, **valores)


@dataclass
class _Datos:
    pdv: dict[tuple[str, int], RegistroPdvMes]       # PDV × mes (todas sus bodegas)
    zona_mes: dict[tuple[str, int], RegistroPdvMes]  # zona × mes, por la zona de cada bodega (como el PBI)
    info: dict[str, RegistroPdvMes]                 # último registro de cada PDV (nombre, zona)
    le: dict[tuple[str, int, str], RegistroLeMes]
    laboratorios: list[str]
    estado: EstadoDatos
    meses_con_venta: list[int]
    meses_todos: list[int]


class ServicioComercial:
    def __init__(self, repositorio: RepositorioComercial, *, desde_anio_mes: int = 202401,
                 ttl_segundos: float = 300, reloj: Callable[[], float] = time.monotonic,
                 grupo_centinela: Iterable[str] = (), mes_inicio_centinela: int = 6,
                 minimos_le: dict[str, float] | None = None, dia_base_pareto: int = 9,
                 corte_pareto: float = 0.8, hoy: Callable[[], date] = date.today) -> None:
        self._hoy = hoy
        self._repo = repositorio
        self._centinela = tuple(grupo_centinela)
        self._mes_centinela = mes_inicio_centinela
        self._minimos = {k.upper(): v for k, v in (minimos_le or {}).items()}
        self._dia_base = dia_base_pareto
        self._corte_pareto = corte_pareto
        self._desde = desde_anio_mes
        self._ttl = ttl_segundos
        self._reloj = reloj
        self._cache: tuple[float, _Datos] | None = None
        self._lock = threading.Lock()

    # ------------------------------------------------------------ datos
    def recargar(self) -> None:
        with self._lock:
            self._cache = None

    def _datos(self) -> _Datos:
        with self._lock:
            ahora = self._reloj()
            if self._cache and ahora - self._cache[0] < self._ttl:
                return self._cache[1]
            filas = self._repo.registros_pdv_mes(self._desde)
            le = self._repo.registros_le_mes(self._desde)
            por_pdv: dict[tuple[str, int], list[RegistroPdvMes]] = defaultdict(list)
            por_zona: dict[tuple[str, int], list[RegistroPdvMes]] = defaultdict(list)
            for r in filas:
                por_pdv[(r.pdv, r.anio_mes)].append(r)
                por_zona[(r.zona or SIN_ZONA, r.anio_mes)].append(r)
            pdv = {k: _sumar_registros(v, v[0].zona_pdv or v[0].zona) for k, v in por_pdv.items()}
            zona_mes = {k: _sumar_registros(v, k[0]) for k, v in por_zona.items()}
            regs = list(pdv.values())
            info: dict[str, RegistroPdvMes] = {}
            for r in sorted(regs, key=lambda r: r.anio_mes):
                info[r.pdv] = r
            datos = _Datos(
                pdv=pdv,
                zona_mes=zona_mes,
                info=info,
                le={(r.pdv, r.anio_mes, r.laboratorio): r for r in le},
                laboratorios=sorted({r.laboratorio for r in le}),
                estado=self._repo.estado_datos(),
                meses_con_venta=sorted({r.anio_mes for r in regs if r.venta}),
                meses_todos=sorted({r.anio_mes for r in regs}),
            )
            self._cache = (ahora, datos)
            return datos

    # ------------------------------------------------------------ helpers
    @staticmethod
    def _zona(r: RegistroPdvMes) -> str:
        return r.zona or SIN_ZONA

    def _pdvs_del_periodo(self, d: _Datos, meses: Iterable[int]) -> list[str]:
        meses = set(meses)
        return sorted({p for (p, m), r in d.pdv.items() if m in meses and (r.venta or r.ppto_venta)})

    @staticmethod
    def _sum(d: _Datos, pdv: str, meses: Iterable[int], campo: str) -> float | None:
        return sumar(getattr(d.pdv[(pdv, m)], campo) for m in meses if (pdv, m) in d.pdv)

    def _resumen_pdv(self, d: _Datos, pdv: str, meses: list[int], meses_ant: list[int]) -> ResumenPdv:
        s = lambda campo, ms=meses: self._sum(d, pdv, ms, campo)
        venta = Metrica(s("venta"), s("ppto_venta"), s("venta", meses_ant))
        tx = Metrica(s("transacciones"), None, s("transacciones", meses_ant))
        info = d.info[pdv]
        return ResumenPdv(
            pdv=pdv, nombre=info.nombre, zona=self._zona(info), region=info.region,
            venta=venta,
            ub=Metrica(s("ub"), s("ppto_ub"), s("ub", meses_ant)),
            transacciones=tx,
            ticket=Metrica(dividir(venta.actual, tx.actual), None, dividir(venta.anterior, tx.anterior)),
        )

    @staticmethod
    def _agrupar(nombre: str, pdvs: list[ResumenPdv]) -> ResumenGrupo:
        def m(attr: str, con_ppto: bool = True) -> Metrica:
            ms = [getattr(p, attr) for p in pdvs]
            return Metrica(sumar(x.actual for x in ms),
                           sumar(x.presupuesto for x in ms) if con_ppto else None,
                           sumar(x.anterior for x in ms))
        venta, tx = m("venta"), m("transacciones", False)
        dist = {b: 0 for b in Banda}
        for p in pdvs:
            if p.venta.banda:
                dist[p.venta.banda] += 1
        return ResumenGrupo(
            nombre=nombre,
            n_pdv=sum(1 for p in pdvs if p.venta.actual),
            venta=venta, ub=m("ub"), transacciones=tx,
            ticket=Metrica(dividir(venta.actual, tx.actual), None, dividir(venta.anterior, tx.anterior)),
            distribucion=dist,
        )

    @staticmethod
    def _meses_ant(meses: list[int]) -> list[int]:
        return [m - 100 for m in meses]

    # ------------------------------------------------------------ casos de uso
    def metadatos(self) -> Metadatos:
        d = self._datos()
        cortes = sorted(d.meses_con_venta, reverse=True)
        defecto = cortes[0] if cortes else (d.meses_todos[-1] if d.meses_todos else 0)
        parcial = None
        f = d.estado.fecha_datos
        if f and cortes and cortes[0] == f.year * 100 + f.month and f.day < Corte(f.year, f.month).dias_del_mes:
            parcial = cortes[0]
            if len(cortes) > 1:
                defecto = cortes[1]  # por defecto el último mes cerrado; el mes en curso se ve en Cierre
        zonas = sorted({self._zona(r) for r in d.info.values()})
        return Metadatos(cortes=cortes or d.meses_todos[::-1], corte_defecto=defecto, estado=d.estado,
                         zonas=zonas, mes_parcial=parcial)

    def resumen_pdvs(self, corte: Corte, alcance: Alcance) -> list[ResumenPdv]:
        d = self._datos()
        meses = corte.meses(alcance)
        ant = self._meses_ant(meses)
        return [self._resumen_pdv(d, p, meses, ant) for p in self._pdvs_del_periodo(d, meses)]

    def resumen_zonas(self, corte: Corte, alcance: Alcance) -> tuple[ResumenGrupo, list[ResumenGrupo]]:
        """Montos por la zona de cada bodega (igual que el PBI); conteo y bandas por la zona principal del PDV."""
        d = self._datos()
        meses = corte.meses(alcance)
        ant = self._meses_ant(meses)
        pdvs = self.resumen_pdvs(corte, alcance)
        por_zona: dict[str, list[ResumenPdv]] = defaultdict(list)
        for p in pdvs:
            por_zona[p.zona or SIN_ZONA].append(p)

        def grupo(nombre: str, claves: list[str]) -> ResumenGrupo:
            def s_(campo: str, ms: list[int]) -> float | None:
                return sumar(getattr(d.zona_mes[(z, m)], campo) for z in claves for m in ms if (z, m) in d.zona_mes)
            venta = Metrica(s_("venta", meses), s_("ppto_venta", meses), s_("venta", ant))
            tx = Metrica(s_("transacciones", meses), None, s_("transacciones", ant))
            base = self._agrupar(nombre, [p for z in claves for p in por_zona.get(z, [])])
            return ResumenGrupo(
                nombre=nombre, n_pdv=base.n_pdv, venta=venta,
                ub=Metrica(s_("ub", meses), s_("ppto_ub", meses), s_("ub", ant)), transacciones=tx,
                ticket=Metrica(dividir(venta.actual, tx.actual), None, dividir(venta.anterior, tx.anterior)),
                distribucion=base.distribucion,
            )

        mset = set(meses)
        nombres = sorted({z for (z, m), r in d.zona_mes.items() if m in mset and (r.venta or r.ppto_venta or r.transacciones)})
        zonas = [grupo(z, [z]) for z in nombres]
        zonas.sort(key=lambda g: g.venta.actual or 0, reverse=True)
        return grupo("Total", nombres), zonas

    def detalle_pdv(self, pdv: str, corte: Corte, alcance: Alcance) -> DetallePdv | None:
        d = self._datos()
        if pdv not in d.info:
            return None
        meses = corte.meses(alcance)
        resumen = self._resumen_pdv(d, pdv, meses, self._meses_ant(meses))
        ultimo = d.meses_con_venta[-1] if d.meses_con_venta else 0
        f = d.estado.fecha_datos
        parcial = f.year * 100 + f.month if f and f.day < Corte(f.year, f.month).dias_del_mes else None
        serie = []
        for mes in range(1, 13):
            am = corte.anio * 100 + mes
            r = d.pdv.get((pdv, am))
            ra = d.pdv.get((pdv, am - 100))
            serie.append(PuntoMensual(
                anio_mes=am,
                venta=r.venta if r else None, ppto=r.ppto_venta if r else None,
                anterior=ra.venta if ra else None,
                ub=r.ub if r else None, ppto_ub=r.ppto_ub if r else None,
                transacciones=r.transacciones if r else None,
                es_futuro=am > ultimo,
                es_parcial=am == parcial,
                venta_proyectada=(proyectar(r.venta, f.day, Corte.desde_anio_mes(am).dias_del_mes)
                                  if am == parcial and r else None),
            ))
        return DetallePdv(resumen=resumen, serie=serie, lineas=self._lineas(d, meses, {pdv}).laboratorios)

    def cierre(self, corte: Corte) -> Cierre:
        d = self._datos()
        fecha = d.estado.fecha_datos
        total_dias = corte.dias_del_mes
        if fecha and corte.contiene(fecha):
            transcurridos, en_curso = fecha.day, fecha.day < total_dias
        elif fecha and corte.anio_mes > fecha.year * 100 + fecha.month:
            transcurridos, en_curso = 0, True
        else:
            transcurridos, en_curso = total_dias, False

        def cierre_de(nombre: str, pdv: str, zona: str | None, r: ResumenPdv | ResumenGrupo) -> CierrePdv:
            return CierrePdv(pdv=pdv, nombre=nombre, zona=zona, venta=r.venta,
                             proyeccion=proyectar(r.venta.actual, transcurridos, total_dias),
                             ub=r.ub, proyeccion_ub=proyectar(r.ub.actual, transcurridos, total_dias))

        pdvs = self.resumen_pdvs(corte, Alcance.MES)
        total, zonas = self.resumen_zonas(corte, Alcance.MES)
        filas = [cierre_de(p.nombre, p.pdv, p.zona, p) for p in pdvs]
        filas.sort(key=lambda c: (c.cumplimiento_proyectado is None, c.cumplimiento_proyectado or 0))
        return Cierre(
            corte_etiqueta=corte.etiqueta, dias_transcurridos=transcurridos, dias_totales=total_dias,
            en_curso=en_curso,
            total=cierre_de("Total", "TOTAL", None, total),
            zonas=[cierre_de(z.nombre, z.nombre, z.nombre, z) for z in zonas],
            pdvs=filas,
        )

    def nuevos(self, corte: Corte, alcance: Alcance) -> list[PdvNuevo]:
        """PDV que empezaron a vender en los últimos 12 meses hasta el corte
        (y después del primer mes con datos, para no confundir 'sin histórico' con 'nuevo')."""
        d = self._datos()
        if not d.meses_con_venta:
            return []
        primer_global = d.meses_con_venta[0]
        primer: dict[str, int] = {}
        for (p, m), r in d.pdv.items():
            if r.venta and m <= corte.anio_mes and (p not in primer or m < primer[p]):
                primer[p] = m
        limite = (corte.anio - 1) * 100 + corte.mes  # 12 meses hacia atrás
        meses = corte.meses(alcance)
        out = []
        for p, m0 in primer.items():
            if not (m0 > primer_global and m0 > limite):
                continue
            abiertos = [m for m in d.meses_con_venta if m0 <= m <= corte.anio_mes]
            serie = [d.pdv[(p, m)].venta if (p, m) in d.pdv else None for m in abiertos]
            out.append(PdvNuevo(
                resumen=self._resumen_pdv(d, p, meses, self._meses_ant(meses)),
                primer_mes=m0, meses_abierto=len(abiertos),
                venta_promedio=dividir(sumar(serie), len([v for v in serie if v]) or None),
                serie=serie,
            ))
        out.sort(key=lambda n: n.primer_mes, reverse=True)
        return out

    def _zona_de(self, d: _Datos, pdv: str) -> str:
        info = d.info.get(pdv)
        return self._zona(info) if info else SIN_ZONA

    def lineas(self, corte: Corte, alcance: Alcance, zona: str | None = None) -> Lineas:
        """Igual que [Venta LE] / [Psto LE] del PBI: todo PDV con venta o presupuesto LE en el periodo,
        aunque ese mes no tenga venta ni presupuesto general (ej. una apertura con meta LE anticipada)."""
        d = self._datos()
        meses = corte.meses(alcance)
        mset = set(meses)
        candidatos = set(self._pdvs_del_periodo(d, meses)) | {p for (p, m, _l) in d.le if m in mset}
        pdvs = {p for p in candidatos if zona is None or self._zona_de(d, p) == zona}
        return self._lineas(d, meses, pdvs)

    def _lineas(self, d: _Datos, meses: list[int], pdvs: set[str]) -> Lineas:
        ant = self._meses_ant(meses)

        def le(pdv_set: Iterable[str], labs: Iterable[str], ms: list[int], campo: str) -> float | None:
            return sumar(getattr(d.le[(p, m, l)], campo)
                         for p in pdv_set for m in ms for l in labs if (p, m, l) in d.le)

        labs = d.laboratorios
        total = Metrica(le(pdvs, labs, meses, "venta"), le(pdvs, labs, meses, "ppto"), le(pdvs, labs, ant, "venta"))
        venta_total = sumar(self._sum(d, p, meses, "venta") for p in pdvs if p in d.info)
        resumen_labs = []
        for l in labs:
            v = Metrica(le(pdvs, [l], meses, "venta"), le(pdvs, [l], meses, "ppto"), le(pdvs, [l], ant, "venta"))
            if v.actual is None and v.presupuesto is None:
                continue
            resumen_labs.append(ResumenLinea(
                laboratorio=l, venta=v,
                ub=Metrica(le(pdvs, [l], meses, "ub"), None, le(pdvs, [l], ant, "ub")),
                mix=dividir(v.actual, total.actual),
            ))
        resumen_labs.sort(key=lambda r: r.venta.actual or 0, reverse=True)
        labs_presentes = [r.laboratorio for r in resumen_labs]
        matriz = []
        for p in sorted(pdvs):
            fila_total = Metrica(le([p], labs, meses, "venta"), le([p], labs, meses, "ppto"), le([p], labs, ant, "venta"))
            if fila_total.actual is None and fila_total.presupuesto is None:
                continue
            info = d.info.get(p)
            matriz.append(FilaMatrizLe(
                pdv=p, nombre=info.nombre if info else p, zona=self._zona_de(d, p), total=fila_total,
                por_laboratorio={l: Metrica(le([p], [l], meses, "venta"), le([p], [l], meses, "ppto"),
                                            le([p], [l], ant, "venta")) for l in labs_presentes},
            ))
        matriz.sort(key=lambda f: (f.total.cumplimiento is None, f.total.cumplimiento or 0))
        return Lineas(total=total, mix_venta=dividir(total.actual, venta_total),
                      laboratorios=resumen_labs, matriz=matriz)

    def serie_mensual(self, anio: int, zona: str | None = None, pdv: str | None = None) -> list[PuntoMensual]:
        """Venta, presupuesto y año anterior mes a mes del total, de una zona (por bodega, como el PBI) o de un PDV."""
        d = self._datos()
        if pdv:
            fuente, claves = d.pdv, [pdv]
        else:
            fuente = d.zona_mes
            claves = [zona] if zona else sorted({z for z, _ in d.zona_mes})
        ultimo = d.meses_con_venta[-1] if d.meses_con_venta else 0
        parcial = self._mes_parcial(d)
        f = d.estado.fecha_datos
        serie = []
        for mes in range(1, 13):
            am = anio * 100 + mes
            s_ = lambda campo, m=am: sumar(getattr(fuente[(k, m)], campo) for k in claves if (k, m) in fuente)
            venta = s_("venta")
            serie.append(PuntoMensual(
                anio_mes=am, venta=venta, ppto=s_("ppto_venta"), anterior=s_("venta", am - 100), ub=s_("ub"),
                ppto_ub=s_("ppto_ub"), transacciones=s_("transacciones"), es_futuro=am > ultimo,
                es_parcial=am == parcial,
                venta_proyectada=proyectar(venta, f.day, Corte.desde_anio_mes(am).dias_del_mes) if am == parcial and f else None,
            ))
        return serie

    # ------------------------------------------------------------ Plan Centinela
    def _mes_parcial(self, d: _Datos) -> int | None:
        f = d.estado.fecha_datos
        if f and f.day < Corte(f.year, f.month).dias_del_mes:
            return f.year * 100 + f.month
        return None

    def _comparar(self, d: _Datos, pdvs: Iterable[str], meses: list[int]) -> ComparacionPeriodo:
        """Como centAgg del diseño: solo suma meses con venta en ambos años."""
        v0 = v1 = u0 = u1 = t0 = t1 = vt0 = vt1 = 0.0
        pdvs = list(pdvs)
        for p in pdvs:
            for m in meses:
                r, ra = d.pdv.get((p, m)), d.pdv.get((p, m - 100))
                if not r or not ra or not (r.venta or 0) > 0 or not (ra.venta or 0) > 0:
                    continue
                v0 += r.venta; v1 += ra.venta; u0 += r.ub or 0; u1 += ra.ub or 0
                if (r.transacciones or 0) > 0 and (ra.transacciones or 0) > 0:
                    t0 += r.transacciones; t1 += ra.transacciones; vt0 += r.venta; vt1 += ra.venta
        g = lambda a, b: a / b - 1 if a > 0 and b > 0 else None
        tk0, tk1 = (vt0 / t0 if t0 else 0.0), (vt1 / t1 if t1 else 0.0)
        totales = [sumar(d.pdv[(p, m)].venta for p in pdvs if (p, m) in d.pdv) for m in meses]
        totales = [t for t in totales if t and t > 0]
        return ComparacionPeriodo(
            crec_venta=g(v0, v1), crec_transacciones=g(t0, t1), crec_ticket=g(tk0, tk1),
            margen=dividir(u0, v0), margen_anterior=dividir(u1, v1),
            venta_promedio_mes=sum(totales) / len(totales) if totales else None,
        )

    def centinela(self, corte: Corte, inicio: int | None = None) -> PlanCentinela | None:
        d = self._datos()
        grupo = [p for p in self._centinela if p in d.info]
        if not grupo:
            return None
        anio = corte.anio
        parcial = self._mes_parcial(d)
        reales = [m for m in d.meses_con_venta if m // 100 == anio and m != parcial and m <= corte.anio_mes]
        if not reales:
            return None
        ultimo = reales[-1]
        posibles = [m for m in reales if m % 100 >= 2]
        inicio = inicio or anio * 100 + self._mes_centinela
        inicio = min(max(inicio, anio * 100 + 2), ultimo) if posibles else ultimo
        antes = [m for m in reales if m < inicio]
        despues = [m for m in reales if m >= inicio]

        mes_curso = parcial if parcial and parcial // 100 == anio and corte.anio_mes >= parcial else None
        dia = d.estado.fecha_datos.day if mes_curso else None
        dias_mes = Corte.desde_anio_mes(mes_curso).dias_del_mes if mes_curso else 0
        proy_total = ppto_total = None
        bajo = 0
        cumpl_pdv: dict[str, float | None] = {}
        if mes_curso:
            proys, pptos = [], []
            for p in grupo:
                r = d.pdv.get((p, mes_curso))
                pr = proyectar(r.venta if r else None, dia, dias_mes)
                pp = r.ppto_venta if r else None
                proys.append(pr); pptos.append(pp)
                cumpl_pdv[p] = dividir(pr, pp)
                if cumpl_pdv[p] is not None and cumpl_pdv[p] < 0.95:
                    bajo += 1
            proy_total, ppto_total = sumar(proys), sumar(pptos)

        filas = []
        for p in grupo:
            info = d.info[p]
            filas.append(FilaCentinela(pdv=p, nombre=info.nombre, zona=self._zona(info),
                                       antes=self._comparar(d, [p], antes), despues=self._comparar(d, [p], despues),
                                       cumplimiento_mes_curso=cumpl_pdv.get(p)))
        filas.sort(key=lambda f: (f.cumplimiento_mes_curso is None, f.cumplimiento_mes_curso or 0))

        ultimo_venta = d.meses_con_venta[-1] if d.meses_con_venta else 0
        serie = []
        for mes in range(1, 13):
            am = anio * 100 + mes
            s_ = lambda campo, m=am: sumar(getattr(d.pdv[(p, m)], campo) for p in grupo if (p, m) in d.pdv)
            serie.append(PuntoMensual(anio_mes=am, venta=s_("venta"), ppto=s_("ppto_venta"),
                                      anterior=s_("venta", am - 100), ub=s_("ub"), ppto_ub=s_("ppto_ub"),
                                      transacciones=s_("transacciones"), es_futuro=am > ultimo_venta,
                                      es_parcial=am == parcial,
                                      venta_proyectada=(proyectar(s_("venta"), d.estado.fecha_datos.day,
                                                                  Corte.desde_anio_mes(am).dias_del_mes)
                                                        if am == parcial else None)))
        return PlanCentinela(
            anio=anio, inicio=inicio, inicios_posibles=posibles, meses_antes=antes, meses_despues=despues,
            zonas=sorted({self._zona(d.info[p]) for p in grupo}),
            antes=self._comparar(d, grupo, antes), despues=self._comparar(d, grupo, despues),
            filas=filas, serie=serie, mes_curso=mes_curso, dia_curso=dia,
            venta_anio=Metrica(sumar(self._sum(d, p, reales, "venta") for p in grupo),
                               sumar(self._sum(d, p, reales, "ppto_venta") for p in grupo),
                               sumar(self._sum(d, p, self._meses_ant(reales), "venta") for p in grupo)),
            venta_proyectada=proy_total, ppto_mes_curso=ppto_total, bajo_95=bajo,
        )

    # ------------------------------------------------------------ Pareto LE
    def minimo_le(self, laboratorio: str) -> float:
        return self._minimos.get(laboratorio.upper(), 1.0)

    def pareto_le(self, corte: Corte, zona: str | None = None) -> ParetoLE | None:
        d = self._datos()
        diarios = self._repo.registros_le_dia(corte.anio_mes)
        if not diarios:
            return None
        ultimo_dia = max(r.dia for r in diarios)
        dias_mes = corte.dias_del_mes
        base = min(self._dia_base, ultimo_dia)

        venta_dia: dict[tuple[str, str], list[float]] = defaultdict(lambda: [0.0] * (ultimo_dia + 1))
        for r in diarios:
            if r.pdv in d.info:
                venta_dia[(r.pdv, r.laboratorio)][r.dia] += r.venta or 0.0
        acumulado = {}
        for k, v in venta_dia.items():
            total, acc = 0.0, [0.0] * (ultimo_dia + 1)
            for i in range(1, ultimo_dia + 1):
                total += v[i]
                acc[i] = total
            acumulado[k] = acc

        def proy(p: str, lab: str, dia: int) -> float:
            acc = acumulado.get((p, lab))
            return acc[dia] / dia * dias_mes if acc and dia else 0.0

        ppto: dict[tuple[str, str], float] = {}
        for (p, m, lab), r in d.le.items():
            if m == corte.anio_mes and r.ppto and r.ppto > 0 and p in d.info:
                ppto[(p, lab)] = r.ppto
        labs = sorted({lab for _, lab in ppto})
        zonas = sorted({self._zona(d.info[p]) for p, _ in ppto})
        if zona:
            zonas = [z for z in zonas if z == zona]

        def ratio(pdvs: Iterable[str], lab: str, dia: int) -> float | None:
            v = pp = 0.0
            for p in pdvs:
                if (p, lab) in ppto:
                    v += proy(p, lab, dia); pp += ppto[(p, lab)]
            return v / pp if pp else None

        grupos: list[GrupoPareto] = []
        for z in zonas:
            pdvs_z = sorted(p for p in d.info if self._zona(d.info[p]) == z)
            for lab in labs:
                con_ppto = [p for p in pdvs_z if (p, lab) in ppto]
                if not con_ppto:
                    continue
                mn = self.minimo_le(lab)
                zb = ratio(con_ppto, lab, base)
                if zb is None or zb >= mn:
                    continue
                brechas = sorted(((max(0.0, mn * ppto[(p, lab)] - proy(p, lab, base)), p) for p in con_ppto), reverse=True)
                total = sum(b for b, _ in brechas)
                if total <= 0:
                    continue
                elegidos, acc = [], 0.0
                for b, p in brechas:
                    if acc >= self._corte_pareto * total or b <= 0:
                        break
                    elegidos.append(p)
                    acc += b
                cb = {p: proy(p, lab, base) / ppto[(p, lab)] for p in elegidos}
                cc = {p: proy(p, lab, ultimo_dia) / ppto[(p, lab)] for p in elegidos}
                grupos.append(GrupoPareto(
                    zona=z, laboratorio=lab, minimo=mn, pdvs=elegidos,
                    grupo_base=ratio(elegidos, lab, base), grupo_hoy=ratio(elegidos, lab, ultimo_dia),
                    zona_base=zb, zona_hoy=ratio(con_ppto, lab, ultimo_dia),
                    cumplen=sum(1 for p in elegidos if cc[p] >= mn),
                    mejoraron=sum(1 for p in elegidos if cc[p] > cb[p] + 0.0005),
                    tendencia=[ratio(elegidos, lab, dia) for dia in range(base, ultimo_dia + 1)],
                ))

        filas: list[FilaPareto] = []
        for z in zonas:
            gz = [g for g in grupos if g.zona == z]
            union = []
            for g in gz:
                union += [p for p in g.pdvs if p not in union]
            for p in union:
                celdas: dict[str, CeldaPareto | None] = {}
                falta = 0.0
                for g in gz:
                    if p not in g.pdvs:
                        celdas[g.laboratorio] = None
                        continue
                    pp = ppto[(p, g.laboratorio)]
                    hoy = proy(p, g.laboratorio, ultimo_dia)
                    celdas[g.laboratorio] = CeldaPareto(hoy=hoy / pp, base=proy(p, g.laboratorio, base) / pp)
                    falta += max(0.0, g.minimo * pp - hoy)
                filas.append(FilaPareto(pdv=p, nombre=d.info[p].nombre, zona=z, por_laboratorio=celdas, falta=falta))
        filas.sort(key=lambda f: -f.falta)
        return ParetoLE(anio_mes=corte.anio_mes, dia_base=base, dia_actual=ultimo_dia, dias_mes=dias_mes,
                        corte_pareto=self._corte_pareto, grupos=grupos, filas=filas, dia_fijacion=self._dia_base)

    # ------------------------------------------------------------ presupuesto por vendedor
    def presupuesto_vendedores(self, corte: Corte, zona: str | None = None,
                               pdv: str | None = None) -> PresupuestoVendedores:
        ventas, pptos = self._repo.registros_vendedor_mes(corte.anio_mes)
        return presupuesto_vendedor.calcular(ventas, pptos, anio_mes=corte.anio_mes,
                                             fecha_datos=self._datos().estado.fecha_datos, hoy=self._hoy(),
                                             zona=zona, pdv=pdv)

    def ubicaciones(self) -> list[UbicacionBodega]:
        return self._repo.ubicaciones_bodega()
