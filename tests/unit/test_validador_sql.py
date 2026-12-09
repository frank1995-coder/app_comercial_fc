import pytest

from dashboard_farma.domain.services.validador_sql import SqlNoPermitido, validar


@pytest.mark.parametrize("sql", [
    "SELECT 1",
    "select * from core.psto where tipo_presupuesto = 'Venta';",
    "WITH a AS (SELECT 1 x) SELECT x FROM a",
    "```sql\nSELECT count(*) FROM core.dim_bodega\n```",
    "SELECT 'delete; drop' AS texto",            # palabras dentro de textos no cuentan
    "SELECT nombre FROM core.dim_bodega OFFSET 2",
])
def test_permitidas(sql):
    assert validar(sql)


@pytest.mark.parametrize("sql, motivo", [
    ("DELETE FROM core.psto", "lectura"),
    ("SELECT 1; DROP TABLE core.psto", "una sentencia"),
    ("SELECT * FROM read_csv('/etc/passwd')", "read_csv"),
    ("SELECT * FROM 'C:\\\\datos\\\\x.parquet'", "archivos"),
    ("WITH x AS (SELECT 1) INSERT INTO t SELECT * FROM x", "insert"),
    ("ATTACH 'otra.db'", "lectura"),
    ("SELECT getenv('OPENAI_API_KEY')", "getenv"),
    ("", "vacía"),
])
def test_bloqueadas(sql, motivo):
    with pytest.raises(SqlNoPermitido, match=motivo):
        validar(sql)
