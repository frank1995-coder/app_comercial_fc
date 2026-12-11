"""Herramientas de "métricas certificadas" para el asistente.

Llaman al mismo puerto ConsultasComerciales que usa el tablero, así que las cifras son idénticas a las
de la app y a las del Power BI (Venta Neta Producto, Psto, UB, Transacciones, LE, proyección).
Cada llamada se registra como un ResultadoConsulta para mostrarla en la interfaz.
"""
from __future__ import annotations

from typing import Literal

from langchain.tools import tool

from ....domain.entities import Metrica
from ....domain.entities.chat import GraficoChat, ResultadoConsulta
from ....domain.ports import ConsultasComerciales
from ....domain.value_objects import Alcance, Corte
from ....domain.value_objects.date_range import MESES

AlcanceTxt = Literal["mes", "acumulado"]


def _r(v: float | None, d: int = 2) -> float | None:
    return None if v is None else round(v, d)


def _pct(v: float | None) -> float | None:
    return None if v is None else round(v * 100, 1)


def _fila_metricas(nombre: str, venta: Metrica, ub: Metrica, tx: Metrica, ticket: Metrica,
                   margen: float | None, extra: tuple = ()) -> tuple:
    return (nombre, *extra, _r(venta.actual), _r(venta.presupuesto), _pct(venta.cumplimiento), _pct(venta.crecimiento),
            _r(ub.actual), _r(ub.presupuesto), _pct(ub.cumplimiento), _pct(margen),
            _r(tx.actual, 0), _pct(tx.crecimiento), _r(ticket.actual))


_COLS = ["venta", "ppto_venta", "cumpl_venta_%", "crec_venta_%", "ub", "ppto_ub", "cumpl_ub_%", "mb_%",
         "transacciones", "crec_tx_%", "ticket_promedio"]


def _tabla(columnas: list[str], filas: list[tuple], maximo: int = 40) -> str:
    fmt = lambda v: f"{v:,.2f}" if isinstance(v, float) else ("" if v is None else str(v))
    lineas = ["| " + " | ".join(columnas) + " |", "|" + "---|" * len(columnas)]
    lineas += ["| " + " | ".join(fmt(v) for v in f) + " |" for f in filas[:maximo]]
    if len(filas) > maximo:
        lineas.append(f"(… {len(filas) - maximo} filas más)")
    return "\n".join(lineas)


def crear_herramientas(consultas: ConsultasComerciales, registro: list[ResultadoConsulta],
                       graficos: list[GraficoChat]) -> list:
    def anotar(nombre: str, args: dict, columnas: list[str], filas: list[tuple]) -> None:
        firma = ", ".join(f"{k}={v!r}" for k, v in args.items() if v is not None)
        registro.append(ResultadoConsulta(sql=f"-- métrica certificada (igual al tablero)\n{nombre}({firma})",
                                          columnas=columnas, filas=filas))

    def periodo(anio_mes: int, alcance: str) -> tuple[Corte, Alcance]:
        return Corte.desde_anio_mes(int(anio_mes)), Alcance.ACUMULADO if alcance == "acumulado" else Alcance.MES

    @tool
    def kpi_resumen(anio_mes: int, alcance: AlcanceTxt = "mes", zona: str | None = None,
                    pdv: str | None = None) -> str:
        """MÉTRICA CERTIFICADA (mismas cifras que el tablero y el Power BI). Venta, presupuesto, cumplimiento,
        crecimiento vs año anterior, UB, margen, transacciones y ticket promedio.
        anio_mes: YYYYMM del corte. alcance: 'mes' (solo ese mes) o 'acumulado' (enero hasta el corte).
        Sin zona ni pdv: total compañía y todas las zonas. zona: nombre exacto (ej. 'COSTA NORTE').
        pdv: código empresa_general (ej. 'FC020')."""
        corte, alc = periodo(anio_mes, alcance)
        args = {"anio_mes": anio_mes, "alcance": alcance, "zona": zona, "pdv": pdv}
        if pdv:
            p = next((x for x in consultas.resumen_pdvs(corte, alc) if x.pdv == pdv.strip().upper()), None)
            if p is None:
                return f"No hay datos para el PDV {pdv} en {corte.etiqueta}. Usa buscar_valores para confirmar el código."
            cols = ["pdv", "nombre", "zona", *_COLS]
            filas = [_fila_metricas(p.pdv, p.venta, p.ub, p.transacciones, p.ticket, p.margen, (p.nombre, p.zona))]
        else:
            total, zonas = consultas.resumen_zonas(corte, alc)
            grupos = [g for g in zonas if not zona or g.nombre == zona.strip().upper()]
            if zona and not grupos:
                return f"No existe la zona {zona}. Zonas: {', '.join(g.nombre for g in zonas)}."
            cols = ["grupo", "pdv_con_venta", *_COLS]
            filas = [] if zona else [_fila_metricas("TOTAL COMPAÑÍA", total.venta, total.ub, total.transacciones,
                                                    total.ticket, total.margen, (total.n_pdv,))]
            filas += [_fila_metricas(g.nombre, g.venta, g.ub, g.transacciones, g.ticket, g.margen, (g.n_pdv,))
                      for g in grupos]
        anotar("kpi_resumen", args, cols, filas)
        return f"{corte.etiqueta} · {alcance}\n" + _tabla(cols, filas)

    @tool
    def ranking_pdv(anio_mes: int, alcance: AlcanceTxt = "mes", orden: Literal[
            "cumplimiento", "venta", "crecimiento", "ub", "ticket"] = "cumplimiento",
            ascendente: bool = False, zona: str | None = None, cantidad: int = 10) -> str:
        """MÉTRICA CERTIFICADA. Ranking de PDV (mejores o peores) por cumplimiento de venta, venta, crecimiento,
        UB o ticket. ascendente=True devuelve los peores primero. zona opcional (nombre exacto)."""
        corte, alc = periodo(anio_mes, alcance)
        pdvs = [p for p in consultas.resumen_pdvs(corte, alc) if not zona or p.zona == zona.strip().upper()]
        clave = {"cumplimiento": lambda p: p.venta.cumplimiento, "venta": lambda p: p.venta.actual,
                 "crecimiento": lambda p: p.venta.crecimiento, "ub": lambda p: p.ub.actual,
                 "ticket": lambda p: p.ticket.actual}[orden]
        pdvs = [p for p in pdvs if clave(p) is not None]
        pdvs.sort(key=clave, reverse=not ascendente)
        cols = ["pdv", "nombre", "zona", *_COLS]
        filas = [_fila_metricas(p.pdv, p.venta, p.ub, p.transacciones, p.ticket, p.margen, (p.nombre, p.zona))
                 for p in pdvs[:max(1, min(int(cantidad), 50))]]
        anotar("ranking_pdv", {"anio_mes": anio_mes, "alcance": alcance, "orden": orden,
                               "ascendente": ascendente, "zona": zona, "cantidad": cantidad}, cols, filas)
        return f"{corte.etiqueta} · {alcance} · {len(pdvs)} PDV con dato\n" + _tabla(cols, filas)

    @tool
    def lineas_estrategicas(anio_mes: int, alcance: AlcanceTxt = "mes", zona: str | None = None,
                            pdv: str | None = None) -> str:
        """MÉTRICA CERTIFICADA. Líneas Estratégicas (LE) por laboratorio: venta LE, presupuesto LE, cumplimiento,
        crecimiento, UB LE y mix. Con pdv, devuelve solo ese PDV por laboratorio."""
        corte, alc = periodo(anio_mes, alcance)
        l = consultas.lineas(corte, alc, zona.strip().upper() if zona else None)
        if pdv:
            fila = next((f for f in l.matriz if f.pdv == pdv.strip().upper()), None)
            if fila is None:
                return f"Sin datos LE para {pdv} en {corte.etiqueta}."
            cols = ["laboratorio", "venta_le", "ppto_le", "cumpl_%", "crec_%"]
            filas = [(lab, _r(m.actual), _r(m.presupuesto), _pct(m.cumplimiento), _pct(m.crecimiento))
                     for lab, m in fila.por_laboratorio.items()]
            filas.append(("TOTAL", _r(fila.total.actual), _r(fila.total.presupuesto), _pct(fila.total.cumplimiento),
                          _pct(fila.total.crecimiento)))
        else:
            cols = ["laboratorio", "venta_le", "ppto_le", "cumpl_%", "crec_%", "ub_le", "mix_%"]
            filas = [(x.laboratorio, _r(x.venta.actual), _r(x.venta.presupuesto), _pct(x.venta.cumplimiento),
                      _pct(x.venta.crecimiento), _r(x.ub.actual), _pct(x.mix)) for x in l.laboratorios]
            filas.append(("TOTAL LE", _r(l.total.actual), _r(l.total.presupuesto), _pct(l.total.cumplimiento),
                          _pct(l.total.crecimiento), None, _pct(l.mix_venta)))
        anotar("lineas_estrategicas", {"anio_mes": anio_mes, "alcance": alcance, "zona": zona, "pdv": pdv}, cols, filas)
        nota = "mix_% del TOTAL LE = participación de LE en la venta total." if not pdv else ""
        return f"{corte.etiqueta} · {alcance}\n" + _tabla(cols, filas) + (f"\n{nota}" if nota else "")

    @tool
    def cierre_mes(anio_mes: int) -> str:
        """MÉTRICA CERTIFICADA. Proyección de cierre del mes (venta ÷ días transcurridos × días del mes) para el
        total y cada zona, con el presupuesto y la venta diaria necesaria para llegar."""
        c = consultas.cierre(Corte.desde_anio_mes(int(anio_mes)))
        cols = ["grupo", "venta_a_la_fecha", "proyeccion", "ppto", "cumpl_proyectado_%", "venta_diaria_necesaria"]
        filas = [(z.nombre, _r(z.venta.actual), _r(z.proyeccion), _r(z.venta.presupuesto),
                  _pct(z.cumplimiento_proyectado), _r(c.venta_diaria_requerida(z))) for z in [c.total, *c.zonas]]
        anotar("cierre_mes", {"anio_mes": anio_mes}, cols, filas)
        estado = (f"día {c.dias_transcurridos} de {c.dias_totales}" if c.en_curso else "mes cerrado")
        return f"{c.corte_etiqueta} · {estado}\n" + _tabla(cols, filas)

    @tool
    def serie_mensual(anio: int, zona: str | None = None, pdv: str | None = None, graficar: bool = False,
                      titulo: str | None = None) -> str:
        """MÉTRICA CERTIFICADA. Venta, presupuesto y venta del año anterior mes a mes (total, una zona o un PDV).
        graficar=True dibuja un gráfico de líneas con esos datos (úsalo si el usuario pide un gráfico)."""
        serie = consultas.serie_mensual(int(anio), zona.strip().upper() if zona else None,
                                        pdv.strip().upper() if pdv else None)
        cols = ["Mes", f"Venta {anio}", "Presupuesto", f"Venta {int(anio) - 1}", "Cumplimiento %", "Crecimiento %"]
        filas = [(MESES[p.anio_mes % 100 - 1], _r(None if p.es_parcial else p.venta), _r(p.ppto), _r(p.anterior),
                  _pct(None if p.es_parcial else p.cumplimiento), _pct(None if p.es_parcial else p.crecimiento))
                 for p in serie if p.venta or p.ppto or p.anterior]
        anotar("serie_mensual", {"anio": anio, "zona": zona, "pdv": pdv}, cols, filas)
        if graficar and filas:
            datos = ResultadoConsulta(sql="serie_mensual", columnas=cols, filas=filas)
            nombre = pdv or zona or "Compañía"
            graficos.append(GraficoChat(tipo="linea", titulo=titulo or f"Venta mensual {anio} · {nombre}", eje_x="Mes",
                                        columnas_y=[f"Venta {anio}", "Presupuesto", f"Venta {int(anio) - 1}"], datos=datos))
        parcial = next((p for p in serie if p.es_parcial), None)
        nota = (f"\n{MESES[parcial.anio_mes % 100 - 1]} está en curso: su venta parcial no se muestra"
                f" (proyección {_r(parcial.venta_proyectada)})." if parcial else "")
        return _tabla(cols, filas) + nota + ("\n(Gráfico listo.)" if graficar and filas else "")

    @tool
    def presupuesto_vendedores(anio_mes: int, zona: str | None = None, pdv: str | None = None,
                               tipo: Literal["FIJO", "BACKUP", "SIN PRESUPUESTO"] = "FIJO") -> str:
        """Cumplimiento del presupuesto por VENDEDOR de un mes, igual que la página "Presp Vendedor" del Power BI.
        Usa esta herramienta para venta, presupuesto (PSTO_VENDEDOR), UB, proyección y meta diaria por vendedor.
        tipo: FIJO (tabla de fijos), BACKUP (backups con venta > 0) o SIN PRESUPUESTO (venden sin PSTO_VENDEDOR;
        el PBI no los muestra). zona / pdv opcionales (zona en mayúsculas; pdv = código FCxxx)."""
        r = consultas.presupuesto_vendedores(Corte.desde_anio_mes(int(anio_mes)), zona, pdv)
        t = {"FIJO": r.fijos, "BACKUP": r.backups}.get(tipo, r.sin_presupuesto)
        cols = ["vendedor", "usuario", "puesto", "venta", "venta_proy", "ppto_venta", "meta_diaria", "cumpl_venta_%",
                "cumpl_venta_proy_%", "ub", "ppto_ub", "cumpl_ub_%", "n_pdv"]
        filas = [(f.nombre, f.usuario, f.puesto, _r(f.venta), _r(f.venta_proy), _r(f.ppto_venta), _r(f.meta_diaria),
                  _pct(f.cumpl_venta), _pct(f.cumpl_venta_proy), _r(f.ub), _r(f.ppto_ub), _pct(f.cumpl_ub), f.n_pdv)
                 for f in (t.total, *t.filas)]
        anotar("presupuesto_vendedores", {"anio_mes": anio_mes, "zona": zona, "pdv": pdv, "tipo": tipo}, cols, filas)
        return (f"Días transcurridos {r.dias_transcurridos} de {r.dias_totales}. La primera fila es el total. "
                "meta_diaria usa los días que le quedan al mes actual (como el PBI).\n" + _tabla(cols, filas, 60))

    return [kpi_resumen, ranking_pdv, lineas_estrategicas, cierre_mes, serie_mensual, presupuesto_vendedores]
