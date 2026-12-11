# Diccionario de datos — Farmcorp · Gestión Comercial (DuckDB)

Base analítica en DuckDB, de solo lectura para el asistente. Replica el modelo del Power BI
"GESTION PRESUPUESTO". Todas las consultas van contra el esquema **`core`** (escribe siempre
`core.<tabla>`). Dialecto SQL: **DuckDB** (compatible con PostgreSQL: `date_trunc`, `strftime`,
`make_date`, `FILTER (WHERE ...)`, `QUALIFY`, `GROUP BY ALL`).

## 1. Glosario del negocio

| Término | Significado |
|---|---|
| PDV | Punto de venta (farmacia). Se identifica con `empresa_general` (ej. `FC004`). **Siempre agrega por `empresa_general`** al hablar de un PDV. |
| Zona | `dim_bodega.zona_comercial`: COSTA CENTRO 1, COSTA CENTRO 2, COSTA NORTE, COSTA SUR, DURAN, GUAYAS 1, GUAYAS 2, ORIENTE, SIERRA CENTRO, SIERRA NORTE, más BODEGA ABASTECIMIENTO (FC002 "BD DUR DURAN") y BODEGA DISPENSACION (FCDSP), que tienen venta pero no presupuesto. La venta de una zona se suma **por la zona de cada bodega**. |
| Total compañía | Igual que el Power BI: **incluye todas las bodegas** (también las de zona BODEGA). No excluyas nada del total salvo que el usuario lo pida. |
| Región | `dim_bodega.region`: COSTA, SIERRA, ORIENTE (también CORPORATIVO/ADMINISTRACION, que no son PDV). |
| Venta | Venta neta comercial en USD. |
| UB | Utilidad bruta en USD. **MB %** (margen bruto) = UB / Venta. |
| Transacciones / tickets | Número de facturas. **Ticket promedio** = Venta / Transacciones. |
| Presupuesto (ppto, psto) | Meta mensual. **Cumplimiento** = Real / Presupuesto. |
| Crecimiento | Real del periodo / mismo periodo del año anterior − 1. |
| LE | Líneas Estratégicas: productos de laboratorios priorizados (CAPLIN, DYVENPRO, FC, LA SANTE). El mínimo de cumplimiento es 95 % para CAPLIN y FC, 100 % para DYVENPRO y LA SANTE. |
| LM / Lunes Medicina | Venta de medicina con promoción de los lunes. |
| Descuentazo / FLASH | Días de descuento especial (`dim_desct`): categoría NORMAL = Descuentazo, FLASH = descuento flash. |
| Bandas de cumplimiento | ≥100 % verde · 95–100 % ámbar · 90–95 % naranja · <90 % rojo. |
| Proyección de cierre | Venta a la fecha ÷ días transcurridos × días del mes. |
| Plan Centinela | Grupo FC127, FC128, FC129, FC130, FC133, FC135, FC230 (Costa Norte) con descuento permanente desde junio 2026. |
| Acumulado (YTD) | Enero hasta el mes de corte del mismo año. |

## 2. Qué tabla usar para cada pregunta

| Necesito… | Usa | Nota |
|---|---|---|
| **Venta, presupuesto, cumplimiento, crecimiento, UB, transacciones, ticket, rankings, LE, cierre, presupuesto por vendedor** | **Herramientas certificadas** (`kpi_resumen`, `ranking_pdv`, `lineas_estrategicas`, `cierre_mes`, `serie_mensual`, `presupuesto_vendedores`) | Mismas cifras que el tablero y el Power BI. Solo si no alcanzan, usa SQL. |
| Venta y UB por PDV/zona/mes con SQL (cifra oficial, igual al PBI) | `fact_producto` | `[Venta Neta Producto Actual]` = `sum(venta_neta)`; `[UB Producto]` = `sum(utilidad_bruta_neta)`. |
| Transacciones con SQL (igual al PBI) | `fact_ticket` | `[Transacciones]` = `sum(ticket_mes)`. Ticket promedio = venta / transacciones. |
| Venta comercial y fecha de corte | `fact_pdv_mes` | `venta_comercial` es la "Venta Comercial" del PBI (casi igual a la de producto). Su `max(fecha)` es la fecha de corte (`Fecha_Reporte`). |
| Presupuesto de venta, UB, LE, LMED, Descuento, Flash por PDV y mes | `psto` | Filtra **siempre** `tipo_presupuesto`. |
| Venta por producto, laboratorio, línea o vendedor por mes | `fact_producto` | 13 M de filas; filtra por `anio_mes`. Revisa su cobertura (sección 6): puede ir atrasada. |
| Venta por día, por factura o reciente a nivel producto | `fact_venta_detalle` | 56 M de filas: **filtra siempre por `fecha`** (o `periodo`). Venta = `subtotal - devolucion`. |
| Venta de Líneas Estratégicas por laboratorio | `fact_producto` ⨝ `dim_le` (o `fact_venta_detalle` ⨝ `dim_le`) | Ver sección 4. |
| Tickets con LE / con Lunes Medicina / con descuento | `fact_ticket_le`, `fact_ticket_lm`, `fact_ticket_desct` | Por bodega, vendedor y mes. |
| Presupuesto por vendedor | `psto_vendedor` | Filtra `tipo_presupuesto`. |
| Promociones de la guía comercial | `guia_comercial` | Vigencia `inicio`–`fin`. |
| Calendario | `dim_tiempo` | Nombres de mes en español, semanas, fin de semana. |

## 3. Tablas

### Dimensiones

**core.dim_bodega** — una fila por bodega física (344). PK `id_bodega`.
| Columna | Descripción |
|---|---|
| id_bodega | Clave de la bodega (se usa en todos los hechos). |
| codigo | Código interno de la bodega. |
| nombre | Nombre comercial de la farmacia (ej. "FARMACIA DUR SUPER REBAJA"). |
| zona_comercial | Zona comercial (ver glosario). |
| empresa_general | Código del PDV (FC###). Varias bodegas pueden compartirlo. |
| region | COSTA / SIERRA / ORIENTE / CORPORATIVO / ADMINISTRACION. |
| provincia, canton | Ubicación. |
| supervisor_venta | Supervisor comercial asignado. |
| activo | Bodega activa. |

**core.dim_pdv** — catálogo de PDV (342). PK `empresa_general`; `tiene_bodega` indica si existe en `dim_bodega`. `'(SIN PDV)'` es el miembro desconocido.

**core.dim_producto** — catálogo de productos (120 mil). PK `id_producto`.
| Columna | Descripción |
|---|---|
| nombre | Descripción del producto. |
| generico | Principio activo / genérico. |
| tipo_producto, tipo_producto_des | P = Inventario físico, S = Servicio, Q = Otros. |
| clasificacion_productos | Productos Exhibicion, Medicina, Servicio, Otros. |
| linea_1, linea_2 | Línea comercial (PRODUCTOS DE EXHIBICION, CONSUMO, ATC - FARMA, ATC, INSUMOS MEDICOS, HOSPITALARIOS…). |
| producto_pareto | Texto "descripción \| código" para búsquedas. |
| activo | Producto activo. |

**core.dim_le** — qué producto es Línea Estratégica en cada mes (72 mil). PK `campo_clave`.
| Columna | Descripción |
|---|---|
| campo_clave | `id_producto * 1000000 + anio_mes` (ej. producto 152 en 2026-04 → 152202604). |
| id_producto | Producto. |
| categoria | 'LE' para líneas estratégicas. **Filtra `categoria = 'LE'`.** |
| periodo_inicio, periodo_fin | Vigencia en formato YYYYMMDD. |
| laboratorio_unificado | CAPLIN, DYVENPRO, FC, LA SANTE (y 'FD - LE', marginal). FK a `dim_laboratorio`. |

**core.dim_laboratorio** — laboratorios de LE (5). PK `laboratorio_unificado`.

**core.dim_usuario** — vendedores y usuarios que facturan (1 130). PK `usuario_factura` (login normalizado en mayúsculas).
| Columna | Descripción |
|---|---|
| tipo_usuario | Operativo / Auditoría. |
| nombre, login, id_usuario, id_persona | Identificación. **No devuelvas `numero_identificacion` (cédula)**. |
| puesto | VENDEDOR/A DE MOSTRADOR, ADMINISTRADOR DE FARMACIA, … |

**core.dim_tiempo** — calendario diario 2024–2030. PK `fecha`.
Columnas útiles: `anio`, `numero_mes`, `mes` (enero…), `mes_corto`, `periodo` (YYYYMMDD), `anio_mes_txt`,
`numero_trimestre`, `semana_anio`, `dia`, `numero_dia_semana`, `dia_semana`, `es_fin_de_semana`,
`inicio_de_mes`, `fin_de_mes`, `dia_max` (días del mes).

**core.dim_desct** — una fila por día. PK `fecha`; `periodo` YYYYMMDD; `tipo` = 'DESCT' en días de
descuento (NULL los demás); `categoria` = 'NORMAL' (Descuentazo) o 'FLASH'.

### Hechos

**core.fact_pdv_mes** — venta comercial por bodega y mes; define la fecha de corte de los datos. Grano: `id_bodega` × `anio_mes`. Para cumplimiento usa `fact_producto` (igual que el PBI).
| Columna | Descripción |
|---|---|
| anio_mes | YYYYMM. |
| periodo, fecha | Último día con datos del mes (YYYYMMDD y DATE). El mes en curso es parcial. |
| venta_comercial | Venta neta USD. |
| utilidad_bruta_comercial | UB USD. |
| ticket_mes | Transacciones del mes. |

**core.fact_producto** — **fuente oficial de venta y UB** (medidas del PBI). Venta mensual por bodega, producto y vendedor. Grano: `anio_mes` × `id_bodega` × `id_producto` × `usuario_factura`.
| Columna | Descripción |
|---|---|
| anio_mes, fecha_mes | Mes (YYYYMM y primer día). |
| venta_neta, utilidad_bruta_neta | USD. |
| cantidad_vendida | Unidades. |
| descuento_neto, descuento_venta | Descuentos USD. |
| campo_clave | FK a `dim_le`; NULL si el producto no es LE ese mes. |

**core.fact_venta_detalle** — detalle diario de facturación (56 M de filas). Grano: línea de factura.
| Columna | Descripción |
|---|---|
| fecha, periodo | Día (DATE y YYYYMMDD). |
| id_bodega, id_producto, usuario_factura | Claves. |
| id_venta_cab | Factura. `count(DISTINCT id_venta_cab)` = transacciones. |
| subtotal, devolucion | **Venta neta = subtotal − devolucion.** |
| costo_venta, costo_devolucion | UB aproximada = (subtotal − devolucion) − (costo_venta − costo_devolucion). |
| valor_recuperar, costo_bonificacion | Recupero de proveedor y bonificaciones. |
| cantidad_vendida | Unidades. |

**core.fact_ticket** — **fuente oficial de transacciones**: `ticket_mes` por bodega, vendedor y mes.
**core.fact_ticket_le** — `venta_neta_le` y `tickets_le` (tickets con al menos un producto LE) por bodega, vendedor y mes.
**core.fact_ticket_lm** — `venta_neta_lm` y `tickets_lm` (Lunes Medicina) por bodega, vendedor y mes.
**core.fact_ticket_desct** — `tickets_descuento` por día de descuento (`fecha`, `tipo`, `categoria` NORMAL/FLASH), bodega y vendedor.

**core.psto** — presupuesto mensual por PDV. Grano: `empresa_general` × mes × `tipo_presupuesto` [× `laboratorio`].
| Columna | Descripción |
|---|---|
| fecha_mes, anio, mes, mes_nombre | Mes del presupuesto (desde 2025-01). |
| empresa_general | PDV. |
| tipo_presupuesto | 'Venta', 'Utilidad Bruta', 'LE', 'LMED', 'Descuento', 'Flash'. |
| presupuesto | USD. |
| laboratorio | Solo para 'LE' (CAPLIN, DYVENPRO, FC, LA SANTE); NULL en los demás. |

**core.psto_vendedor** — presupuesto mensual por vendedor y PDV.
`tipo_presupuesto`: 'Volumen' (venta), 'Utilidad', 'LE' (con `laboratorio`), 'Lunes Medicina', 'Descuentazo', 'FLASH'.
`status`: FIJO o BACKUP.

**core.guia_comercial** — promociones vigentes por producto (guía comercial).
Columnas: `codigo` (producto), `descripcion`, `marca`, `laboratorio`, `mecanica`, `tipo_promocion` (Descuento/Bonificacion),
`inicio`, `fin`, `pct_dscto_total`, `asume_proveedor`, `asume_fc`, `pvp_anterior_iva`, `pvp_promo_iva`, `valor_dscto`,
`utilidad`, `margen_bruto`, `campania`, `fecha_guia`, `dia_promo` (LUNES, JUEVES, TODOS LOS DIAS, OTRO…).

## 4. Relaciones (claves foráneas)

```
fact_pdv_mes.id_bodega        → dim_bodega.id_bodega
fact_producto.id_bodega       → dim_bodega.id_bodega
fact_producto.id_producto     → dim_producto.id_producto
fact_producto.usuario_factura → dim_usuario.usuario_factura
fact_producto.campo_clave     → dim_le.campo_clave
fact_venta_detalle.id_bodega / id_producto / usuario_factura → dim_bodega / dim_producto / dim_usuario
fact_venta_detalle.fecha      → dim_tiempo.fecha
fact_ticket*.id_bodega        → dim_bodega.id_bodega ; .usuario_factura → dim_usuario
psto.empresa_general          → dim_pdv.empresa_general   (para zona: JOIN dim_bodega por empresa_general)
psto.laboratorio              → dim_laboratorio.laboratorio_unificado
psto_vendedor.usuario_factura → dim_usuario ; .empresa_general → dim_pdv
dim_le.laboratorio_unificado  → dim_laboratorio
dim_desct.fecha               → dim_tiempo.fecha
```

Reglas de unión importantes:
- Hechos → PDV: `JOIN core.dim_bodega b USING (id_bodega)` y agrupa por `b.empresa_general`.
- Presupuesto → zona: `psto` no tiene `id_bodega`; une con
  `(SELECT empresa_general, any_value(zona_comercial) AS zona FROM core.dim_bodega GROUP BY 1)`.
  No unas `psto` directo a `dim_bodega` sin agrupar: hay PDV con varias bodegas y duplicarías el presupuesto.
- Real vs presupuesto: agrega **cada lado por separado** (por PDV y mes) y luego une; nunca sumes el
  presupuesto después de unirlo con un hecho de grano más fino.
- LE desde el detalle diario: `JOIN core.dim_le l ON l.campo_clave = d.id_producto * 1000000 + d.periodo // 100 AND l.categoria = 'LE'`.
- Año anterior: compara `anio_mes` con `anio_mes - 100`.

## 5. Consultas de ejemplo

Venta, presupuesto y cumplimiento por zona en noviembre 2026 (normalmente usa `kpi_resumen`; este es el equivalente en SQL):
```sql
WITH v AS (
  SELECT b.zona_comercial AS zona, sum(f.venta_neta) AS venta
  FROM core.fact_producto f JOIN core.dim_bodega b USING (id_bodega)
  WHERE f.anio_mes = 202611
  GROUP BY 1),
z AS (SELECT empresa_general, any_value(zona_comercial) AS zona FROM core.dim_bodega GROUP BY 1),
p AS (
  SELECT z.zona, sum(p.presupuesto) AS ppto
  FROM core.psto p JOIN z USING (empresa_general)
  WHERE p.tipo_presupuesto = 'Venta' AND p.anio = 2026 AND p.mes = 11
  GROUP BY 1)
SELECT zona, venta, ppto, venta / ppto AS cumplimiento
FROM v LEFT JOIN p USING (zona) ORDER BY cumplimiento;
```

Top 10 PDV por crecimiento acumulado 2026 vs 2025 (enero–noviembre):
```sql
SELECT b.empresa_general AS pdv, min(b.nombre) AS nombre,
       sum(f.venta_neta) FILTER (WHERE f.anio_mes BETWEEN 202601 AND 202611) AS venta_2026,
       sum(f.venta_neta) FILTER (WHERE f.anio_mes BETWEEN 202501 AND 202511) AS venta_2025,
       venta_2026 / venta_2025 - 1 AS crecimiento
FROM core.fact_producto f JOIN core.dim_bodega b USING (id_bodega)
WHERE f.anio_mes BETWEEN 202501 AND 202611
GROUP BY 1 HAVING venta_2025 > 0
ORDER BY crecimiento DESC LIMIT 10;
```

Venta LE por laboratorio y mes:
```sql
SELECT f.anio_mes, l.laboratorio_unificado, sum(f.venta_neta) AS venta_le
FROM core.fact_producto f JOIN core.dim_le l USING (campo_clave)
WHERE l.categoria = 'LE' AND f.anio_mes BETWEEN 202601 AND 202602
GROUP BY ALL ORDER BY 1, 2;
```

Top 5 vendedores por venta de un PDV en un día:
```sql
SELECT u.nombre, sum(d.subtotal - d.devolucion) AS venta, count(DISTINCT d.id_venta_cab) AS tickets
FROM core.fact_venta_detalle d
JOIN core.dim_bodega b USING (id_bodega)
JOIN core.dim_usuario u USING (usuario_factura)
WHERE d.fecha = DATE '2026-12-05' AND b.empresa_general = 'FC020'
GROUP BY 1 ORDER BY venta DESC LIMIT 5;
```

## 6. Reglas para responder

0. Para métricas de venta/presupuesto/LE/cierre usa las herramientas certificadas antes que SQL.
1. Usa solo las tablas y columnas de este diccionario. Si algo no está, dilo; no inventes columnas.
2. Antes de responder sobre "el último mes" o "hoy", revisa la cobertura de datos (sección "Cobertura
   actual", que se agrega automáticamente) y menciona la fecha de corte. El mes en curso es parcial.
3. Para tablas grandes (`fact_venta_detalle`, `fact_producto`) filtra siempre por fecha o mes.
4. Devuelve montos en USD redondeados y porcentajes con un decimal.
5. Si la pregunta es ambigua (qué mes, qué zona), asume el último mes cerrado y dilo en la respuesta.
6. No expongas datos personales (cédulas). Nombres de vendedores sí se pueden mostrar.
