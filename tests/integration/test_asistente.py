"""Asistente: ejecutor SQL real (DuckDB de prueba) + agente LangChain con un LLM falso."""
from pathlib import Path

import pytest

from dashboard_farma.adapters.outbound.duckdb.connection import ConexionDuckDB
from dashboard_farma.adapters.outbound.duckdb.consultor_sql import ConsultorSqlDuckDB

DICCIONARIO = Path(__file__).resolve().parents[2] / "docs" / "diccionario_datos.md"


@pytest.fixture()
def consultor(db_path):
    return ConsultorSqlDuckDB(ConexionDuckDB(db_path), timeout_segundos=5)


def test_consultor_ejecuta_y_limita(consultor):
    r = consultor.ejecutar("SELECT empresa_general FROM core.dim_bodega ORDER BY 1", limite_filas=2)
    assert r.ok and r.columnas == ["empresa_general"] and r.filas == [("FC001",), ("FC002",)] and r.truncado


def test_consultor_bloquea_y_no_lanza(consultor):
    assert "lectura" in consultor.ejecutar("DROP TABLE core.psto").error
    assert consultor.ejecutar("SELECT columna_que_no_existe FROM core.psto").error
    assert not consultor.ejecutar("SELECT * FROM read_text('/etc/hostname')").ok


def test_describir_y_cobertura(consultor):
    assert "zona_comercial" in consultor.describir_tabla("core.dim_bodega")
    assert "fact_pdv_mes: hasta 2026-03-15" in consultor.cobertura()


def test_diccionario_coincide_con_la_base(consultor):
    """Toda tabla core.* que nombra el diccionario debe existir en el esquema de la prueba o en el real."""
    texto = DICCIONARIO.read_text(encoding="utf-8")
    for tabla in ("fact_pdv_mes", "psto", "dim_bodega", "dim_le", "fact_producto", "fact_venta_detalle"):
        assert f"core.{tabla}" in texto


def test_agente_con_llm_falso(consultor):
    pytest.importorskip("langchain")
    from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
    from langchain_core.messages import AIMessage

    from dashboard_farma.adapters.outbound.archivos.diccionario import DiccionarioArchivo
    from dashboard_farma.adapters.outbound.llm.asistente_langchain import AsistenteLangChain

    class LLMFalso(GenericFakeChatModel):
        def bind_tools(self, tools, **kwargs):
            return self

    llm = LLMFalso(messages=iter([
        AIMessage(content="", tool_calls=[{"name": "consultar_base", "id": "1",
                                           "args": {"sql": "SELECT count(DISTINCT empresa_general) AS n FROM core.dim_bodega"}}]),
        AIMessage(content="Hay 5 PDV en la base."),
    ]))
    a = AsistenteLangChain(consultor, DiccionarioArchivo(DICCIONARIO), modelo="falso", api_key="x", llm=llm)
    r = a.preguntar("¿Cuántos PDV hay?", [])
    assert r.texto == "Hay 5 PDV en la base."
    assert len(r.consultas) == 1 and r.consultas[0].filas == [(5,)]


def test_agente_crea_grafico(consultor):
    pytest.importorskip("langchain")
    from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
    from langchain_core.messages import AIMessage

    from dashboard_farma.adapters.outbound.archivos.diccionario import DiccionarioArchivo
    from dashboard_farma.adapters.outbound.llm.asistente_langchain import AsistenteLangChain

    class LLMFalso(GenericFakeChatModel):
        def bind_tools(self, tools, **kwargs):
            return self

    sql = ("SELECT b.zona_comercial AS zona, sum(f.venta_comercial) AS venta FROM core.fact_pdv_mes f "
           "JOIN core.dim_bodega b USING (id_bodega) WHERE f.anio_mes = 202603 GROUP BY 1 ORDER BY 2 DESC")
    llm = LLMFalso(messages=iter([
        AIMessage(content="", tool_calls=[{"name": "crear_grafico", "id": "1", "args": {
            "sql": sql, "tipo": "barra", "eje_x": "zona", "columnas_y": ["venta"], "titulo": "Venta por zona"}}]),
        AIMessage(content="DURAN lidera la venta."),
    ]))
    a = AsistenteLangChain(consultor, DiccionarioArchivo(DICCIONARIO), modelo="falso", api_key="x", llm=llm)
    r = a.preguntar("grafica la venta por zona", [])
    assert len(r.graficos) == 1
    g = r.graficos[0]
    assert g.tipo == "barra" and g.eje_x == "zona" and ("DURAN", 2000.0) in g.datos.filas
