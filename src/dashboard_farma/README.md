# Ruta PDV — app comercial (hexagonal + Streamlit)

```
src/dashboard_farma/
├── domain/                         ← núcleo, sin dependencias externas
│   ├── value_objects/date_range.py   Corte (mes) y Alcance (acumulado / solo el mes)
│   ├── entities/kpi.py               Metrica, ResumenPdv, ResumenGrupo, Cierre, Lineas…
│   ├── services/kpi_calculator.py    reglas puras: cumplimiento, bandas, crecimiento, proyección
│   ├── services/sales_service.py     casos de uso (implementa el puerto de entrada)
│   └── ports/
│       ├── consultas_comerciales.py  puerto de ENTRADA: lo que el backend ofrece a cualquier UI
│       └── sales_repository.py       puerto de SALIDA: de dónde salen los datos
├── adapters/
│   ├── outbound/duckdb/              SQL sobre core.* (solo lectura)
│   └── inbound/streamlit_ui/         adaptador de entrada (driving adapter)
│       ├── app.py                    composición de la pantalla
│       ├── state_manager.py          estado de la UI (session_state + URL)
│       ├── services/comercial.py     única puerta al backend: cache_resource / cache_data / errores
│       ├── components/               tema claro-oscuro y piezas HTML del diseño
│       └── vistas/                   PDV · Zona · Cierre · Nuevos · Centinela · Pareto · Líneas
└── config/                          settings (.env) y container (raíz de composición)
```

Reglas que se cumplen:
1. La UI nunca llama a la base: `vista → services.get_*() → puerto ConsultasComerciales`.
2. Ninguna vista toca `st.session_state`: todo pasa por `state_manager.get_*/set_*`. El estado se
   refleja en la URL (`?tab=zona&corte=202611&tema=oscuro`), así que recargar o compartir el enlace
   conserva los filtros.
3. Streamlit solo conoce `ConsultasComerciales`. Cambiar DuckDB por SQL Server es otro adaptador de
   salida en `config/container.py`.
4. `@st.cache_resource` para el puerto (y su conexión), `@st.cache_data(ttl=600)` en cada consulta.
   El botón **Actualizar** vacía ambas cachés después de correr el ETL.

## Fuentes de cada indicador (medidas del PBIX)

| Indicador | Tabla |
|---|---|
| Venta, UB, transacciones, ticket | `core.fact_pdv_mes` (diaria; cuadra con `fact_producto` < 0,03 %) |
| Presupuesto venta / UB / LE | `core.psto` (`tipo_presupuesto` = Venta, Utilidad Bruta, LE) |
| Venta LE por laboratorio | `core.fact_producto` ⨝ `core.dim_le` (`categoria = 'LE'`) |
| Venta LE de meses que `fact_producto` aún no tiene | `core.fact_venta_detalle` (subtotal − devolución) |
| Seguimiento diario del Pareto LE | `core.fact_venta_detalle` por día |
| PDV, zona, región | `core.dim_bodega.empresa_general` |

Bandas: ≥100 % ✓ verde · 95–100 % ! ámbar · 90–95 % !! naranja · <90 % ✕ rojo.
Proyección de cierre = venta ÷ días transcurridos × días del mes.

**Plan Centinela**: grupo fijo de PDV con descuento permanente. Compara los meses antes y después del inicio contra
los mismos meses del año anterior (solo meses con venta en ambos años): crecimiento de transacciones, venta y
ticket, margen UB y venta promedio mensual; más la proyección del mes en curso.

**Pareto LE**: para cada zona y laboratorio bajo su mínimo (proyección a fin de mes / ppto LE), toma los PDV que
suman el 80 % de la brecha en $ al día base. El grupo queda fijo y se sigue día a día con la venta diaria.

## Ejecutar

```bash
# desde appComercial/
streamlit run src/dashboard_farma/adapters/inbound/streamlit_ui/app.py
pytest tests
```

Variables opcionales en `.env`: `DUCKDB_PATH` (por defecto `duckdb/farmcorp.duckdb`), `APP_DESDE_ANIO_MES`
(202401), `APP_CACHE_TTL` (600 s), `APP_DUCKDB_MEMORIA` (2GB), `APP_ZONAS_EXCLUIDAS` (`(BODEGA|ADMIN).*`),
`APP_CENTINELA_PDV` (`FC127,FC128,FC129,FC130,FC133,FC135,FC230`), `APP_CENTINELA_MES_INICIO` (6),
`APP_LE_MINIMOS` (`CAPLIN:0.95,FC:0.95,DYVENPRO:1,LA SANTE:1`), `APP_PARETO_DIA_BASE` (9), `APP_PARETO_CORTE` (0.8).
