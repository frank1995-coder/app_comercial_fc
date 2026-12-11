"""Coordenadas de las bodegas: archivo de texto -> ref.coordenadas_bodega -> core.dim_bodega.

El archivo es texto separado por tabulador (o ; o ,) copiado de Excel, con encabezado:
    codigo  latitud  longitud
- codigo = DIM_BODEGA[codigo] (FC004, T5760…).
- Acepta coma o punto decimal. Los nombres de columna basta con que empiecen por "lat" / "lon".
- Si el archivo trae solo una de las dos columnas, solo se actualiza esa (la otra queda como estaba).
- 0 o vacío = sin coordenada. Valores fuera de Ecuador (lat -5.1..1.7, lon -92..-75) se descartan con aviso.
"""
from __future__ import annotations

import csv
import logging
from pathlib import Path

import duckdb

log = logging.getLogger("etl.coordenadas")
RANGO = {"latitud": (-5.1, 1.7), "longitud": (-92.0, -75.0)}


def _numero(txt: str) -> float | None:
    txt = (txt or "").strip().replace(" ", "")
    if not txt:
        return None
    if "," in txt and "." not in txt:
        txt = txt.replace(",", ".")
    v = float(txt)
    return None if v == 0 else v


def leer(archivo: Path) -> tuple[dict[str, dict[str, float | None]], list[str]]:
    texto = archivo.read_text(encoding="utf-8-sig")
    dialecto = csv.Sniffer().sniff(texto.splitlines()[0], delimiters="\t;,")
    filas = list(csv.reader(texto.splitlines(), dialecto))
    cab = [c.strip().lower() for c in filas[0]]
    if not cab or not cab[0].startswith("cod"):
        raise ValueError(f"La primera columna debe ser 'codigo' (encabezado: {filas[0]})")
    columnas: dict[str, int] = {}
    for i, c in enumerate(cab[1:], start=1):
        campo = "latitud" if c.startswith("lat") else "longitud" if c.startswith("lon") else None
        if campo and campo not in columnas:
            columnas[campo] = i
        elif campo:
            log.warning("Columna '%s' repetida: se usa la primera '%s'", filas[0][i], campo)
    if not columnas:
        raise ValueError("No hay columnas de latitud ni de longitud en el encabezado")

    datos: dict[str, dict[str, float | None]] = {}
    for n, f in enumerate(filas[1:], start=2):
        if not f or not f[0].strip():
            continue
        codigo = f[0].strip().upper()
        valores = {}
        for campo, i in columnas.items():
            try:
                v = _numero(f[i] if i < len(f) else "")
            except ValueError:
                log.warning("Fila %d %s: %s no es un número; se deja vacía", n, codigo, campo)
                v = None
            lo, hi = RANGO[campo]
            if v is not None and not lo <= v <= hi:
                log.warning("Fila %d %s: %s=%s está fuera de Ecuador; se deja vacía", n, codigo, campo, v)
                v = None
            valores[campo] = v
        previo = datos.get(codigo)
        if previo and any(previo[c] is not None and valores[c] is not None and previo[c] != valores[c]
                          for c in valores):
            log.warning("%s aparece repetido con coordenadas distintas; se usa la última", codigo)
        if previo:
            valores = {c: valores[c] if valores[c] is not None else previo[c] for c in valores}
        datos[codigo] = valores
    return datos, sorted(columnas)


def cargar(con: duckdb.DuckDBPyConnection, archivo: Path) -> dict[str, int]:
    """Actualiza ref.coordenadas_bodega (solo las columnas que trae el archivo) y luego core.dim_bodega."""
    datos, campos = leer(archivo)
    con.execute("BEGIN TRANSACTION")
    try:
        con.execute("CREATE OR REPLACE TEMP TABLE _coord (codigo VARCHAR, latitud DOUBLE, longitud DOUBLE)")
        con.executemany("INSERT INTO _coord VALUES (?, ?, ?)",
                        [[c, v.get("latitud"), v.get("longitud")] for c, v in datos.items()])
        sets = ", ".join(f"{c} = excluded.{c}" for c in campos)
        con.execute(f"""INSERT INTO ref.coordenadas_bodega (codigo, latitud, longitud)
                        SELECT codigo, latitud, longitud FROM _coord
                        ON CONFLICT (codigo) DO UPDATE SET {sets}, _cargado_en = now()""")
        con.execute("""UPDATE core.dim_bodega AS b SET latitud = r.latitud, longitud = r.longitud
                       FROM ref.coordenadas_bodega AS r WHERE r.codigo = b.codigo""")
        con.execute("COMMIT")
    except Exception:
        con.execute("ROLLBACK")
        raise
    r = con.execute("""
        SELECT count(*) FILTER (WHERE b.codigo IS NOT NULL),
               count(*) FILTER (WHERE b.codigo IS NULL),
               (SELECT count(*) FROM core.dim_bodega WHERE latitud IS NOT NULL),
               (SELECT count(*) FROM core.dim_bodega WHERE longitud IS NOT NULL)
        FROM _coord c LEFT JOIN (SELECT DISTINCT codigo FROM core.dim_bodega) b USING (codigo)""").fetchone()
    sin_bodega = [x[0] for x in con.execute("""SELECT codigo FROM _coord WHERE codigo NOT IN
                  (SELECT codigo FROM core.dim_bodega WHERE codigo IS NOT NULL) ORDER BY 1""").fetchall()]
    if sin_bodega:
        log.warning("Códigos del archivo que no existen en dim_bodega: %s", ", ".join(sin_bodega))
    return {"en_archivo": len(datos), "con_bodega": r[0], "sin_bodega": r[1],
            "bodegas_con_latitud": r[2], "bodegas_con_longitud": r[3]}
