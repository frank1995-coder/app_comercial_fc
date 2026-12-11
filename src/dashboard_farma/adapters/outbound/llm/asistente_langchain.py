"""Adaptador: implementa el puerto AsistenteDatos con LangChain + OpenAI.

El LLM recibe el diccionario de datos y la cobertura actual en el mensaje de sistema, y dispone de
herramientas para describir tablas y ejecutar SQL de solo lectura en DuckDB (puerto ConsultorSQL).
Cada consulta que hace queda registrada para mostrarla en la interfaz.
"""
from __future__ import annotations

from datetime import date

from langchain.agents import create_agent
from langchain.tools import tool
from langchain_core.messages import AIMessage, HumanMessage
from langchain_openai import ChatOpenAI

from ....domain.entities.chat import TIPOS_GRAFICO, GraficoChat, MensajeChat, RespuestaAsistente, ResultadoConsulta
from ....domain.ports import ConsultasComerciales
from ....domain.ports.asistente import ConsultorSQL, FuenteDiccionario
from ....domain.value_objects import etiqueta_anio_mes
from .herramientas_certificadas import crear_herramientas

FILAS_PARA_LLM = 60

INSTRUCCIONES = """Eres el analista de datos comercial de Farmcorp (cadena de farmacias de Ecuador).
Respondes en español, de forma breve y directa, con cifras concretas.

Cómo trabajas:
1. PRIMERO las métricas certificadas: para venta, presupuesto, cumplimiento, crecimiento, UB, margen,
   transacciones, ticket, rankings de PDV, Líneas Estratégicas, cierre/proyección y series mensuales usa
   `kpi_resumen`, `ranking_pdv`, `lineas_estrategicas`, `cierre_mes`, `serie_mensual` y `presupuesto_vendedores` (cumplimiento por vendedor, fijos y backups). Dan exactamente las
   mismas cifras que el tablero y el Power BI. No recalcules esas métricas con SQL.
2. Solo para lo que esas herramientas no cubren (productos, días, facturas, descuentos, guía
   comercial, cruces especiales) escribe SQL DuckDB con `consultar_base`, siguiendo el diccionario de datos.
   No inventes cifras: todo número que des debe salir de una herramienta que ejecutaste.
3. Si el usuario nombra un PDV, vendedor, zona, laboratorio o producto por nombre aproximado ("la de
   Quevedo", "Pérez", "costa norte"), usa `buscar_valores` para obtener el código o nombre exacto.
4. Si una consulta falla, lee el error, corrige y vuelve a intentar (máximo 3 intentos).
5. Si dudas de una columna, usa `describir_tabla`.
6. Responde con el resultado interpretado: montos en USD con separador de miles, porcentajes con un
   decimal, y si la tabla es larga muestra solo lo relevante (top/bottom). Indica el periodo y la fecha
   de corte de los datos. Si asumiste algo (mes, zona), dilo en una línea.
7. Solo puedes leer datos. Si te piden modificar algo, explica que el asistente es de solo lectura.
8. Gráficos: para evolución mensual usa `serie_mensual` con graficar=True. Para otros casos, cuando el usuario pida un gráfico (o diga "grafícalo", "muéstralo en barras", etc.), usa
   `crear_grafico` con una consulta que devuelva exactamente las columnas a graficar (una columna para el
   eje X y una o más numéricas). Elige el tipo: linea (evolución en el tiempo), barra (comparar categorías),
   barra_horizontal (rankings con nombres largos), area, torta (participación, máximo 8 partes) o
   dispersion (relación entre dos medidas). Ordena los datos como deben verse y limita a 30 categorías.
   Pon alias legibles a las columnas con comillas dobles (ej. AS "Venta 2026", AS "Mes"): son las
   etiquetas y la leyenda del gráfico. El gráfico se dibuja solo en la pantalla: en tu respuesta comenta lo que muestra, no lo describas punto
   por punto. Si en mensajes anteriores ya consultaste los datos, reutiliza ese SQL.

Fecha de hoy: {hoy}

## Periodos (úsalos para interpretar "este mes", "el mes pasado", "en lo que va del año")
{periodos}

## Cobertura actual de los datos
{cobertura}

{diccionario}
"""


def _tabla_markdown(r: ResultadoConsulta, maximo: int = FILAS_PARA_LLM) -> str:
    if not r.ok:
        return f"ERROR: {r.error}"
    if not r.filas:
        return "La consulta no devolvió filas."
    fmt = lambda v: f"{v:,.2f}" if isinstance(v, float) else ("" if v is None else str(v))
    lineas = ["| " + " | ".join(r.columnas) + " |", "|" + "---|" * len(r.columnas)]
    lineas += ["| " + " | ".join(fmt(v) for v in f) + " |" for f in r.filas[:maximo]]
    extra = len(r.filas) - maximo
    if extra > 0 or r.truncado:
        lineas.append(f"(… se muestran {min(maximo, len(r.filas))} filas; hay más. Agrega o filtra si necesitas el total.)")
    return "\n".join(lineas)


class AsistenteLangChain:
    def __init__(self, consultor: ConsultorSQL, diccionario: FuenteDiccionario, *, modelo: str,
                 api_key: str | None, temperatura: float | None = None, max_pasos: int = 12,
                 base_url: str | None = None, razonamiento: str | None = None, llm=None,
                 consultas: ConsultasComerciales | None = None) -> None:
        self._consultor = consultor
        self._consultas = consultas
        self._diccionario = diccionario
        self._llm = llm or self._crear_llm(modelo, api_key, temperatura, base_url, razonamiento)
        self._max_pasos = max_pasos

    @staticmethod
    def _crear_llm(modelo: str, api_key: str | None, temperatura: float | None, base_url: str | None,
                   razonamiento: str | None) -> ChatOpenAI:
        """OpenAI directo, o cualquier proveedor compatible (DeepSeek, Qwen) vía base_url."""
        kwargs: dict = {"model": modelo, "api_key": api_key, "timeout": 120, "max_retries": 2}
        if base_url:
            kwargs["base_url"] = base_url
        if razonamiento and not base_url:      # modelos de razonamiento de OpenAI: Responses API + herramientas
            kwargs.update(reasoning={"effort": razonamiento}, use_responses_api=True)
        elif temperatura is not None:
            kwargs["temperature"] = temperatura
        return ChatOpenAI(**kwargs)

    # ------------------------------------------------------------ herramientas
    def _herramientas(self, registro: list[ResultadoConsulta], graficos: list[GraficoChat]):
        """Herramientas nuevas por pregunta: cada una anota sus consultas en `registro` (seguro entre sesiones)."""
        consultor = self._consultor

        @tool
        def consultar_base(sql: str) -> str:
            """Ejecuta UNA consulta SQL de solo lectura (dialecto DuckDB) sobre el esquema core y devuelve
            el resultado como tabla. Usa siempre el prefijo core. en las tablas."""
            r = consultor.ejecutar(sql)
            registro.append(r)
            return _tabla_markdown(r)

        @tool
        def describir_tabla(tabla: str) -> str:
            """Devuelve las columnas reales y 3 filas de ejemplo de una tabla del esquema core."""
            return consultor.describir_tabla(tabla)

        @tool
        def crear_grafico(sql: str, tipo: str, eje_x: str, columnas_y: list[str], titulo: str,
                          color: str | None = None) -> str:
            """Ejecuta la consulta y muestra un gráfico al usuario.
            tipo: linea | barra | barra_horizontal | area | torta | dispersion.
            eje_x: columna del eje X (o de las categorías en torta). columnas_y: columnas numéricas a graficar.
            color: columna opcional para separar series (ej. zona). titulo: título corto en español."""
            if tipo not in TIPOS_GRAFICO:
                return f"ERROR: tipo inválido. Usa uno de: {', '.join(TIPOS_GRAFICO)}."
            r = consultor.ejecutar(sql, limite_filas=2000)
            registro.append(r)
            if not r.ok:
                return f"ERROR: {r.error}"
            faltan = [c for c in [eje_x, *columnas_y, *([color] if color else [])] if c not in r.columnas]
            if faltan:
                return f"ERROR: la consulta no devuelve las columnas {faltan}. Columnas disponibles: {r.columnas}."
            if not r.filas:
                return "La consulta no devolvió filas; no hay nada que graficar."
            graficos.append(GraficoChat(tipo=tipo, titulo=titulo, eje_x=eje_x, columnas_y=list(columnas_y),
                                        datos=r, color=color))
            return f"Gráfico '{titulo}' listo con {len(r.filas)} filas. Datos:\n" + _tabla_markdown(r, 25)

        @tool
        def buscar_valores(tipo: str, texto: str) -> str:
            """Busca el código o nombre exacto a partir de un texto aproximado.
            tipo: pdv | vendedor | zona | laboratorio | producto. Ej: buscar_valores('pdv', 'quevedo')."""
            filas = consultor.buscar_valores(tipo, texto)
            if not filas:
                return f"Sin coincidencias para '{texto}' en {tipo}. Prueba con otra palabra."
            return "\n".join(" | ".join("" if v is None else str(v) for v in f) for f in filas)

        herramientas = [consultar_base, describir_tabla, crear_grafico, buscar_valores]
        if self._consultas is not None:
            herramientas = crear_herramientas(self._consultas, registro, graficos) + herramientas
        return herramientas

    def _periodos(self) -> str:
        if self._consultas is None:
            return "- Revisa la cobertura de abajo."
        m = self._consultas.metadatos()
        f = m.estado.fecha_datos
        lineas = [f"- Último mes cerrado: {etiqueta_anio_mes(m.corte_defecto)} (anio_mes={m.corte_defecto}). "
                  f"Úsalo cuando digan 'el mes pasado' o no indiquen mes."]
        if m.mes_parcial and f:
            lineas.append(f"- Mes en curso: {etiqueta_anio_mes(m.mes_parcial)} (anio_mes={m.mes_parcial}), con venta "
                          f"hasta el {f.isoformat()} (día {f.day}). Es parcial: para 'este mes' usa cierre_mes "
                          f"(proyección) y aclara que va al día {f.day}.")
        anio = (m.mes_parcial or m.corte_defecto) // 100
        lineas.append(f"- 'En lo que va del año' / acumulado: enero {anio} hasta el último mes cerrado "
                      f"(alcance='acumulado' con anio_mes={m.corte_defecto}), salvo que pidan incluir el mes en curso.")
        if m.estado.ultimo_mes_producto and m.mes_parcial and m.estado.ultimo_mes_producto >= m.mes_parcial:
            lineas.append("- Si la venta del mes en curso parece adelantada respecto a la fecha de corte, "
                          "menciónalo: puede haber desfase entre cargas del ETL.")
        return "\n".join(lineas)

    def _prompt_sistema(self) -> str:
        return INSTRUCCIONES.format(hoy=date.today().isoformat(), periodos=self._periodos(),
                                    cobertura=self._consultor.cobertura(), diccionario=self._diccionario.leer())

    # ------------------------------------------------------------ puerto AsistenteDatos
    def preguntar(self, pregunta: str, historial: list[MensajeChat]) -> RespuestaAsistente:
        registro: list[ResultadoConsulta] = []
        graficos: list[GraficoChat] = []
        agente = create_agent(self._llm, tools=self._herramientas(registro, graficos),
                              system_prompt=self._prompt_sistema())
        mensajes = []
        for m in historial[-10:]:                          # memoria corta: últimos 10 mensajes
            if m.rol == "usuario":
                mensajes.append(HumanMessage(m.texto))
            else:                                          # incluye el SQL usado para poder reutilizarlo
                sqls = "\n".join(f"- {c.sql}" for c in m.consultas if c.ok)
                mensajes.append(AIMessage(m.texto + (f"\n\n[SQL que usé]\n{sqls}" if sqls else "")))
        mensajes.append(HumanMessage(pregunta))
        estado = agente.invoke({"messages": mensajes}, config={"recursion_limit": self._max_pasos * 2 + 1})
        final = estado["messages"][-1]
        texto = final.content if isinstance(final.content, str) else "".join(
            p.get("text", "") for p in final.content if isinstance(p, dict))
        return RespuestaAsistente(texto=texto.strip() or "No obtuve respuesta del modelo.",
                                  consultas=registro, graficos=graficos)
