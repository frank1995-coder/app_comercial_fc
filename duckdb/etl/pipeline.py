"""Orquestación del ETL: ritmo contra el origen, sincronización por tabla y corrida completa.

Las dependencias (extractor, almacén, estado) se reciben por constructor: así las
pruebas usan dobles en memoria sin SQL Server ni archivo DuckDB.
"""
from __future__ import annotations

import logging
import time
import uuid
from collections.abc import Callable, Iterable, Iterator
from datetime import date, datetime
from typing import TYPE_CHECKING, TypeVar

from .particiones import (
    Particion,
    ResultadoCarga,
    ResumenCorrida,
    Tabla,
    particiones_pendientes,
    valor_marca_agua,
)

if TYPE_CHECKING:  # solo para anotaciones
    from .almacen import AlmacenDuckDB, EstadoEtlDuckDB
    from .sqlserver import ExtractorSqlServer

log = logging.getLogger("etl")
T = TypeVar("T")


class Regulador:
    """Espera `pausa_segundos` antes de pedir cada lote, salvo el primero de la corrida.

    Es un solo objeto para toda la corrida, así la pausa también se respeta entre
    particiones y entre tablas (el origen nunca recibe dos pedidos seguidos).
    """

    def __init__(self, pausa_segundos: float, dormir: Callable[[float], None] = time.sleep) -> None:
        self._pausa = pausa_segundos
        self._dormir = dormir
        self._primero = True

    def esperar(self) -> None:
        if not self._primero and self._pausa > 0:
            self._dormir(self._pausa)
        self._primero = False

    def regular(self, lotes: Iterable[T], tamano_lote: int) -> Iterator[T]:
        """Pausa antes de cada nueva consulta y entre lotes completos.

        Si un lote llega incompleto (< tamano_lote) el origen ya no tiene más filas:
        se termina de leer sin esperar, para no perder 3 s por partición.
        """
        it = iter(lotes)
        self.esperar()
        while True:
            try:
                lote = next(it)
            except StopIteration:
                return
            yield lote
            if getattr(lote, "num_rows", tamano_lote) >= tamano_lote:
                self.esperar()



class SincronizarTabla:
    """Por cada partición pendiente:

    1. extrae del origen en lotes de N filas (con pausa entre lotes),
    2. los acumula en un staging temporal,
    3. publica: borra la partición en el destino + inserta el staging + mueve la
       marca de agua, en una sola transacción.

    Si una partición falla tras los reintentos, se detiene esa tabla: la marca de
    agua queda en la última partición buena y la próxima corrida retoma desde ahí
    (nunca quedan huecos). Re-ejecutar es seguro: cada partición se reemplaza.
    """

    def __init__(
        self,
        fuente: ExtractorSqlServer,
        almacen: AlmacenDuckDB,
        estado: EstadoEtlDuckDB,
        regulador: Regulador,
        *,
        tamano_lote: int,
        inicio: date,
        reintentos: int = 3,
        espera_reintento: float = 10.0,
        dormir: Callable[[float], None] = time.sleep,
    ) -> None:
        self._fuente = fuente
        self._almacen = almacen
        self._estado = estado
        self._regulador = regulador
        self._tamano_lote = tamano_lote
        self._inicio = inicio
        self._reintentos = reintentos
        self._espera_reintento = espera_reintento
        self._dormir = dormir

    def ejecutar(
        self,
        spec: Tabla,
        id_corrida: str,
        *,
        hoy: date | None = None,
        desde_forzado: date | None = None,
    ) -> tuple[list[ResultadoCarga], set[int]]:
        hoy = hoy or date.today()
        marca = self._estado.marca_agua(spec.nombre)
        pendientes = particiones_pendientes(
            spec, marca_agua=marca, inicio=self._inicio, hoy=hoy, desde_forzado=desde_forzado
        )
        log.info("%s: %d partición(es) pendiente(s) (marca de agua=%s)", spec.nombre, len(pendientes), marca)

        resultados: list[ResultadoCarga] = []
        meses: set[int] = set()
        for particion in pendientes:
            res = self._cargar_con_reintentos(spec, particion)
            self._estado.registrar(id_corrida, res)
            resultados.append(res)
            if not res.ok:
                log.error("%s: se detiene en %s -> %s", spec.nombre, particion.etiqueta, res.mensaje)
                break
            meses |= particion.meses() if spec.es_incremental else set()
        return resultados, meses

    # ------------------------------------------------------------------
    def _cargar_con_reintentos(self, spec: Tabla, particion: Particion) -> ResultadoCarga:
        ultimo_error = ""
        for intento in range(1, self._reintentos + 1):
            try:
                return self._cargar(spec, particion)
            except Exception as exc:  # noqa: BLE001 - se registra y se reintenta
                ultimo_error = f"{type(exc).__name__}: {exc}"
                log.warning("%s %s intento %d/%d falló: %s",
                            spec.nombre, particion.etiqueta, intento, self._reintentos, ultimo_error)
                if intento < self._reintentos:
                    self._dormir(self._espera_reintento * intento)   # backoff lineal
        return ResultadoCarga(spec.nombre, particion.etiqueta, ok=False,
                              mensaje=ultimo_error[:2000], fin=datetime.now())

    def _cargar(self, spec: Tabla, particion: Particion) -> ResultadoCarga:
        res = ResultadoCarga(spec.nombre, particion.etiqueta)
        self._almacen.preparar_staging(spec)
        lotes = self._fuente.extraer(spec, particion, self._tamano_lote)
        for lote in self._regulador.regular(lotes, self._tamano_lote):
            res.filas += self._almacen.cargar_lote(spec, lote)
            res.lotes += 1
            log.debug("%s %s lote %d: %d filas acumuladas", spec.nombre, particion.etiqueta, res.lotes, res.filas)
        self._almacen.publicar(spec, particion, valor_marca_agua(spec, particion), res.filas)
        res.fin = datetime.now()
        log.info("%s %s: %s filas en %d lote(s)", spec.nombre, particion.etiqueta, f"{res.filas:,}", res.lotes)
        return res



class EjecutarEtl:
    def __init__(
        self,
        sincronizar: SincronizarTabla,
        almacen: AlmacenDuckDB,
        catalogo: list[Tabla],
        orden_transformaciones: list[str],
        transformaciones_completas: set[str],
        inicio: date,
        transformaciones_siempre: set[str] | frozenset[str] = frozenset(),
    ) -> None:
        self._sincronizar = sincronizar
        self._almacen = almacen
        self._catalogo = catalogo
        self._orden = orden_transformaciones
        self._completas = transformaciones_completas
        self._siempre = set(transformaciones_siempre)
        self._inicio = inicio

    def ejecutar(
        self,
        *,
        tablas: list[str] | None = None,
        desde: date | None = None,
        refrescar_todo: bool = False,
        hoy: date | None = None,
    ) -> ResumenCorrida:
        hoy = hoy or date.today()
        resumen = ResumenCorrida(id_corrida=datetime.now().strftime("%Y%m%d_%H%M%S_") + uuid.uuid4().hex[:6])
        self._almacen.inicializar()

        specs = [s for s in self._catalogo if not tablas or s.nombre in tablas]
        desconocidas = set(tablas or []) - {s.nombre for s in self._catalogo}
        if desconocidas:
            raise ValueError(f"Tablas desconocidas: {sorted(desconocidas)}")

        pendientes_refresco: set[str] = set()
        for spec in specs:
            resultados, meses = self._sincronizar.ejecutar(spec, resumen.id_corrida, hoy=hoy, desde_forzado=desde)
            resumen.resultados.extend(resultados)
            resumen.meses_afectados |= meses
            if any(r.ok for r in resultados):
                pendientes_refresco.update(spec.refresca)

        pendientes_refresco |= self._siempre
        if refrescar_todo:
            pendientes_refresco = set(self._orden)
            resumen.meses_afectados = _meses_entre(self._inicio, hoy)

        for nombre in self._orden:                       # respeta dependencias entre transformaciones
            if nombre not in pendientes_refresco:
                continue
            meses = set() if nombre in self._completas else resumen.meses_afectados
            if nombre not in self._completas and not meses:
                continue
            try:
                self._almacen.refrescar(nombre, meses)
                resumen.transformaciones.append(nombre)
                log.info("core.%s refrescada (%s)", nombre, "completa" if not meses else f"{len(meses)} mes(es)")
            except Exception:
                log.exception("Falló la transformación core.%s", nombre)
                raise
        return resumen


def _meses_entre(inicio: date, fin: date) -> set[int]:
    out, y, m = set(), inicio.year, inicio.month
    while (y, m) <= (fin.year, fin.month):
        out.add(y * 100 + m)
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out
