import streamlit as st
import duckdb
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import time
from datetime import datetime

# ==========================================
# CONFIGURACIÓN DE PÁGINA
# ==========================================
st.set_page_config(
    page_title="Dashboard Comercial - FARMCORP",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded"
)

# ==========================================
# CSS PERSONALIZADO
# ==========================================
st.markdown("""
<style>
    .kpi-card {
        background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
        padding: 20px;
        border-radius: 15px;
        color: white;
        text-align: center;
        box-shadow: 0 4px 15px rgba(0,0,0,0.1);
        margin: 10px 0;
    }
    .kpi-card h2 { color: white !important; margin: 0; font-size: 2.2rem !important; }
    .kpi-card p { color: rgba(255,255,255,0.9) !important; margin: 5px 0 0 0; font-size: 0.95rem; }
    .kpi-card.green { background: linear-gradient(135deg, #11998e 0%, #38ef7d 100%); }
    .kpi-card.orange { background: linear-gradient(135deg, #f093fb 0%, #f5576c 100%); }
    .kpi-card.blue { background: linear-gradient(135deg, #4facfe 0%, #00f2fe 100%); }
    
    .perf-badge {
        background: linear-gradient(90deg, #00c6ff, #0072ff);
        color: white;
        padding: 6px 14px;
        border-radius: 20px;
        font-weight: bold;
        display: inline-block;
        margin: 5px;
        font-size: 0.85rem;
    }
    .perf-badge.fast { background: linear-gradient(90deg, #11998e, #38ef7d); }
    
    .main-header {
        background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
        color: white;
        padding: 2rem;
        border-radius: 15px;
        margin-bottom: 2rem;
        text-align: center;
    }
    .main-header h1 { color: white !important; margin: 0; }
    
    .filter-active {
        background: linear-gradient(90deg, #f093fb, #f5576c);
        color: white;
        padding: 4px 12px;
        border-radius: 15px;
        font-size: 0.85rem;
        display: inline-block;
        margin: 3px;
    }
    
    .dataframe-styled {
        border-radius: 10px;
        overflow: hidden;
    }
</style>
""", unsafe_allow_html=True)

# ==========================================
# CONEXIÓN A DUCKDB
# ==========================================
RUTA_DUCKDB = r"C:\Users\franklin.canadas\OneDrive - FARMCORP S.A\Escritorio\DesarrolosBI\appComercial\ETL_DUCKDB\ventas_historico_farmcorp.duckdb"

@st.cache_resource
def conectar_duckdb():
    return duckdb.connect(RUTA_DUCKDB, read_only=True)

def ejecutar_consulta_medida(con, query):
    inicio = time.perf_counter()
    df = con.execute(query).df()
    fin = time.perf_counter()
    return df, (fin - inicio) * 1000

# ==========================================
# FUNCIÓN CLAVE: CONSTRUIR WHERE DINÁMICO
# ==========================================
def construir_filtro(filtros):
    """Construye la cláusula WHERE dinámica basada en los filtros seleccionados."""
    condiciones = []
    
    if filtros.get('mes_min') and filtros.get('mes_max'):
        condiciones.append(f"AnioMes BETWEEN {filtros['mes_min']} AND {filtros['mes_max']}")
    
    if filtros.get('bodegas') and len(filtros['bodegas']) > 0:
        bodegas_str = ",".join(str(b) for b in filtros['bodegas'])
        condiciones.append(f"id_bodega IN ({bodegas_str})")
    
    if filtros.get('usuarios') and len(filtros['usuarios']) > 0:
        usuarios_str = ",".join(f"'{u}'" for u in filtros['usuarios'])
        condiciones.append(f"usuario_factura IN ({usuarios_str})")
    
    if filtros.get('productos') and len(filtros['productos']) > 0:
        productos_str = ",".join(str(p) for p in filtros['productos'])
        condiciones.append(f"id_producto IN ({productos_str})")
    
    if filtros.get('venta_min') is not None:
        condiciones.append(f"venta_neta >= {filtros['venta_min']}")
    
    if filtros.get('venta_max') is not None:
        condiciones.append(f"venta_neta <= {filtros['venta_max']}")
    
    if condiciones:
        return "WHERE " + " AND ".join(condiciones)
    return ""

# ==========================================
# SIDEBAR: FILTROS + CONFIGURACIÓN
# ==========================================
con = conectar_duckdb()

with st.sidebar:
    st.markdown("##  Configuración")
    tema = st.radio("Modo de visualización", ["🌙 Modo Oscuro", "☀️ Modo Claro"], horizontal=True)
    
    st.markdown("---")
    st.markdown("## 🔍 Filtros de Datos")
    
    # Obtener rangos y opciones disponibles
    meses_disp = con.execute("SELECT DISTINCT AnioMes FROM fact_ventas_usuario ORDER BY AnioMes").df()['AnioMes'].tolist()
    bodegas_disp = con.execute("SELECT DISTINCT id_bodega FROM fact_ventas_usuario ORDER BY id_bodega").df()['id_bodega'].tolist()
    usuarios_disp = con.execute("SELECT DISTINCT usuario_factura FROM fact_ventas_usuario ORDER BY usuario_factura").df()['usuario_factura'].tolist()
    productos_disp = con.execute("SELECT DISTINCT id_producto FROM fact_ventas_usuario ORDER BY id_producto").df()['id_producto'].tolist()
    venta_stats = con.execute("SELECT MIN(venta_neta), MAX(venta_neta) FROM fact_ventas_usuario").fetchall()[0]
    
    # Botón de reset
    if st.button("🔄 Resetear Filtros", use_container_width=True):
        for key in ['mes_range', 'bodegas', 'usuarios', 'productos', 'venta_range']:
            if key in st.session_state:
                del st.session_state[key]
        st.rerun()
    
    # Filtro 1: Rango de Meses
    st.markdown("### 📅 Rango de Meses")
    if len(meses_disp) >= 2:
        mes_range = st.select_slider(
            "Selecciona el rango:",
            options=meses_disp,
            value=(meses_disp[0], meses_disp[-1]),
            format_func=lambda x: f"{str(x)[:4]}-{str(x)[4:]}"
        )
        filtros = {
            'mes_min': mes_range[0],
            'mes_max': mes_range[1]
        }
    else:
        filtros = {}
    
    # Filtro 2: Bodegas
    st.markdown("### 🏬 Bodegas")
    bodegas_sel = st.multiselect(
        "Selecciona bodegas:",
        options=bodegas_disp,
        default=[],
        help="Dejar vacío para incluir todas"
    )
    filtros['bodegas'] = bodegas_sel
    
    # Filtro 3: Usuarios
    st.markdown("### 👥 Usuarios")
    usuarios_sel = st.multiselect(
        "Selecciona usuarios:",
        options=usuarios_disp,
        default=[],
        help="Dejar vacío para incluir todos"
    )
    filtros['usuarios'] = usuarios_sel
    
    # Filtro 4: Productos
    st.markdown("### 📦 Productos")
    productos_sel = st.multiselect(
        "Selecciona productos:",
        options=productos_disp[:50],  # Limitar a 50 para no saturar UI
        default=[],
        help="Máximo 50 productos mostrados. Dejar vacío para todos"
    )
    filtros['productos'] = productos_sel
    
    # Filtro 5: Rango de Venta
    st.markdown("### 💰 Rango de Venta Neta")
    venta_range = st.slider(
        "Venta neta:",
        min_value=float(venta_stats[0]) if venta_stats[0] else 0.0,
        max_value=float(venta_stats[1]) if venta_stats[1] else 1000.0,
        value=(float(venta_stats[0]) if venta_stats[0] else 0.0, float(venta_stats[1]) if venta_stats[1] else 1000.0),
        format="%.2f"
    )
    filtros['venta_min'] = venta_range[0]
    filtros['venta_max'] = venta_range[1]
    
    # Construir cláusula WHERE
    where_clause = construir_filtro(filtros)
    
    # Mostrar resumen de filtros activos
    st.markdown("---")
    st.markdown("### 📊 Filtros Activos")
    
    filtros_activos_count = 0
    if filtros.get('mes_min') != meses_disp[0] or filtros.get('mes_max') != meses_disp[-1]:
        st.markdown(f'<span class="filter-active">📅 {filtros["mes_min"]} - {filtros["mes_max"]}</span>', unsafe_allow_html=True)
        filtros_activos_count += 1
    if bodegas_sel:
        st.markdown(f'<span class="filter-active">🏬 {len(bodegas_sel)} bodegas</span>', unsafe_allow_html=True)
        filtros_activos_count += 1
    if usuarios_sel:
        st.markdown(f'<span class="filter-active">👥 {len(usuarios_sel)} usuarios</span>', unsafe_allow_html=True)
        filtros_activos_count += 1
    if productos_sel:
        st.markdown(f'<span class="filter-active">📦 {len(productos_sel)} productos</span>', unsafe_allow_html=True)
        filtros_activos_count += 1
    
    if filtros_activos_count == 0:
        st.info("ℹ️ Mostrando todos los datos (sin filtros)")
    
    # Obtener total de registros filtrados
    query_count = f"SELECT COUNT(*) as total FROM fact_ventas_usuario {where_clause}"
    total_filtrado = con.execute(query_count).fetchone()[0]
    total_general = con.execute("SELECT COUNT(*) FROM fact_ventas_usuario").fetchone()[0]
    
    st.metric(
        "📈 Registros Filtrados",
        f"{total_filtrado:,}",
        delta=f"{(total_filtrado/total_general*100):.1f}% del total"
    )
    
    st.markdown("---")
    st.markdown("### 🚀 Secciones")
    seccion = st.radio(
        "Navegación",
        ["📈 Resumen General", "👥 Análisis de Usuarios", "🏬 Análisis por Bodega", "📦 Análisis por Producto", "⚡ Rendimiento"],
        index=0
    )

# ==========================================
# HEADER PRINCIPAL
# ==========================================
st.markdown("""
<div class="main-header">
    <h1> Dashboard Comercial - FARMCORP</h1>
    <p>Análisis de ventas con filtros dinámicos en tiempo real</p>
</div>
""", unsafe_allow_html=True)

# ==========================================
# SECCIÓN: RESUMEN GENERAL
# ==========================================
if seccion == " Resumen General":
    
    # KPIs con filtros aplicados
    query_venta = f"SELECT SUM(venta_neta) as total, SUM(cantidad_vendida) as unidades, SUM(utilidad_bruta_neta) as utilidad FROM fact_ventas_usuario {where_clause}"
    df_kpi1, t1 = ejecutar_consulta_medida(con, query_venta)
    
    query_usuarios = f"SELECT COUNT(DISTINCT usuario_factura) as total FROM fact_ventas_usuario {where_clause}"
    df_kpi2, t2 = ejecutar_consulta_medida(con, query_usuarios)
    
    query_bodegas = f"SELECT COUNT(DISTINCT id_bodega) as total FROM fact_ventas_usuario {where_clause}"
    df_kpi3, t3 = ejecutar_consulta_medida(con, query_bodegas)
    
    query_productos = f"SELECT COUNT(DISTINCT id_producto) as total FROM fact_ventas_usuario {where_clause}"
    df_kpi4, t4 = ejecutar_consulta_medida(con, query_productos)
    
    col1, col2, col3, col4 = st.columns(4)
    
    with col1:
        st.markdown(f"""
        <div class="kpi-card">
            <h2>${df_kpi1['total'].iloc[0]:,.0f}</h2>
            <p>💰 Venta Neta</p>
        </div>
        """, unsafe_allow_html=True)
        st.markdown(f'<span class="perf-badge fast">⚡ {t1:.2f} ms</span>', unsafe_allow_html=True)
    
    with col2:
        st.markdown(f"""
        <div class="kpi-card green">
            <h2>{df_kpi2['total'].iloc[0]:,}</h2>
            <p>👥 Usuarios</p>
        </div>
        """, unsafe_allow_html=True)
        st.markdown(f'<span class="perf-badge fast">⚡ {t2:.2f} ms</span>', unsafe_allow_html=True)
    
    with col3:
        st.markdown(f"""
        <div class="kpi-card orange">
            <h2>{df_kpi3['total'].iloc[0]:,}</h2>
            <p>🏬 Bodegas</p>
        </div>
        """, unsafe_allow_html=True)
        st.markdown(f'<span class="perf-badge fast">⚡ {t3:.2f} ms</span>', unsafe_allow_html=True)
    
    with col4:
        st.markdown(f"""
        <div class="kpi-card blue">
            <h2>{df_kpi1['utilidad'].iloc[0]:,.0f}</h2>
            <p>💵 Utilidad Bruta</p>
        </div>
        """, unsafe_allow_html=True)
        st.markdown(f'<span class="perf-badge fast">⚡ {t1:.2f} ms</span>', unsafe_allow_html=True)
    
    st.markdown("---")
    
    # Evolución mensual (respeta filtros de bodega/usuario/producto, pero no el de mes)
    where_sin_mes = construir_filtro({k:v for k,v in filtros.items() if k not in ['mes_min', 'mes_max']})
    
    df_evolucion, t_evol = ejecutar_consulta_medida(con, f"""
        SELECT 
            AnioMes,
            SUM(venta_neta) as venta_neta,
            SUM(cantidad_vendida) as cantidad_total,
            SUM(utilidad_bruta_neta) as utilidad_total
        FROM fact_ventas_usuario
        {where_sin_mes}
        GROUP BY AnioMes
        ORDER BY AnioMes
    """)
    
    st.subheader("📈 Evolución Mensual")
    col_g1, col_g2 = st.columns(2)
    
    with col_g1:
        fig1 = px.line(df_evolucion, x='AnioMes', y='venta_neta',
                       title='💰 Venta Neta por Mes', markers=True,
                       color_discrete_sequence=['#667eea'])
        fig1.update_layout(template='plotly_dark' if 'Oscuro' in tema else 'plotly_white')
        st.plotly_chart(fig1, use_container_width=True)
    
    with col_g2:
        fig2 = px.bar(df_evolucion, x='AnioMes', y='utilidad_total',
                      title='💵 Utilidad Bruta por Mes',
                      color_discrete_sequence=['#38ef7d'])
        fig2.update_layout(template='plotly_dark' if 'Oscuro' in tema else 'plotly_white')
        st.plotly_chart(fig2, use_container_width=True)
    
    st.markdown(f'<span class="perf-badge">⚡ Tiempo consulta evolución: {t_evol:.2f} ms</span>', unsafe_allow_html=True)

# ==========================================
# SECCIÓN: ANÁLISIS DE USUARIOS
# ==========================================
elif seccion == "👥 Análisis de Usuarios":
    st.subheader("🏆 Top Usuarios por Venta")
    
    df_top_usuarios, t_top = ejecutar_consulta_medida(con, f"""
        SELECT 
            usuario_factura,
            SUM(venta_neta) as venta_total,
            SUM(cantidad_vendida) as unidades,
            SUM(utilidad_bruta_neta) as utilidad,
            COUNT(DISTINCT id_producto) as productos_vendidos
        FROM fact_ventas_usuario
        {where_clause}
        GROUP BY usuario_factura
        ORDER BY venta_total DESC
        LIMIT 20
    """)
    
    col_t1, col_t2 = st.columns(2)
    
    with col_t1:
        fig_top = px.bar(df_top_usuarios.head(10), x='venta_total', y='usuario_factura',
                         orientation='h', title='🏆 Top 10 Usuarios',
                         color='venta_total', color_continuous_scale='Viridis')
        fig_top.update_layout(template='plotly_dark' if 'Oscuro' in tema else 'plotly_white')
        st.plotly_chart(fig_top, use_container_width=True)
    
    with col_t2:
        fig_pie = px.pie(df_top_usuarios.head(10), values='venta_total', names='usuario_factura',
                         title='🥧 Distribución Top 10')
        fig_pie.update_layout(template='plotly_dark' if 'Oscuro' in tema else 'plotly_white')
        st.plotly_chart(fig_pie, use_container_width=True)
    
    st.markdown(f'<span class="perf-badge">⚡ Tiempo: {t_top:.2f} ms</span>', unsafe_allow_html=True)
    
    st.subheader("📋 Detalle Completo")
    st.dataframe(df_top_usuarios, use_container_width=True, hide_index=True)

# ==========================================
# SECCIÓN: ANÁLISIS POR BODEGA
# ==========================================
elif seccion == "🏬 Análisis por Bodega":
    st.subheader("🏬 Rendimiento por Bodega")
    
    df_bodegas, t_bod = ejecutar_consulta_medida(con, f"""
        SELECT 
            id_bodega,
            COUNT(DISTINCT AnioMes) as meses_activos,
            SUM(venta_neta) as venta_total,
            SUM(cantidad_vendida) as unidades_totales,
            COUNT(DISTINCT usuario_factura) as usuarios_activos,
            SUM(utilidad_bruta_neta) as utilidad_total
        FROM fact_ventas_usuario
        {where_clause}
        GROUP BY id_bodega
        ORDER BY venta_total DESC
    """)
    
    col_b1, col_b2 = st.columns(2)
    
    with col_b1:
        fig_bod = px.bar(df_bodegas.head(15), x='id_bodega', y='venta_total',
                         title='🏆 Top 15 Bodegas', color='venta_total',
                         color_continuous_scale='Blues')
        fig_bod.update_layout(template='plotly_dark' if 'Oscuro' in tema else 'plotly_white')
        st.plotly_chart(fig_bod, use_container_width=True)
    
    with col_b2:
        fig_scatter = px.scatter(df_bodegas, x='usuarios_activos', y='venta_total',
                                 size='unidades_totales', color='meses_activos',
                                 hover_name='id_bodega', title='📊 Bodegas: Usuarios vs Ventas',
                                 color_continuous_scale='Sunset')
        fig_scatter.update_layout(template='plotly_dark' if 'Oscuro' in tema else 'plotly_white')
        st.plotly_chart(fig_scatter, use_container_width=True)
    
    st.markdown(f'<span class="perf-badge">⚡ Tiempo: {t_bod:.2f} ms</span>', unsafe_allow_html=True)
    st.dataframe(df_bodegas, use_container_width=True, hide_index=True)

# ==========================================
# SECCIÓN: ANÁLISIS POR PRODUCTO (NUEVA)
# ==========================================
elif seccion == "📦 Análisis por Producto":
    st.subheader("📦 Rendimiento por Producto")
    
    df_productos, t_prod = ejecutar_consulta_medida(con, f"""
        SELECT 
            id_producto,
            COUNT(DISTINCT AnioMes) as meses_vendidos,
            SUM(venta_neta) as venta_total,
            SUM(cantidad_vendida) as unidades_totales,
            COUNT(DISTINCT usuario_factura) as compradores,
            SUM(utilidad_bruta_neta) as utilidad_total
        FROM fact_ventas_usuario
        {where_clause}
        GROUP BY id_producto
        ORDER BY venta_total DESC
        LIMIT 50
    """)
    
    col_p1, col_p2 = st.columns(2)
    
    with col_p1:
        fig_prod = px.bar(df_productos.head(20), x='venta_total', y='id_producto',
                          orientation='h', title='🏆 Top 20 Productos',
                          color='venta_total', color_continuous_scale='Plasma')
        fig_prod.update_layout(template='plotly_dark' if 'Oscuro' in tema else 'plotly_white')
        st.plotly_chart(fig_prod, use_container_width=True)
    
    with col_p2:
        fig_prod2 = px.scatter(df_productos, x='unidades_totales', y='venta_total',
                               size='compradores', color='meses_vendidos',
                               hover_name='id_producto', title='📊 Productos: Unidades vs Venta',
                               color_continuous_scale='Turbo')
        fig_prod2.update_layout(template='plotly_dark' if 'Oscuro' in tema else 'plotly_white')
        st.plotly_chart(fig_prod2, use_container_width=True)
    
    st.markdown(f'<span class="perf-badge">⚡ Tiempo: {t_prod:.2f} ms</span>', unsafe_allow_html=True)
    st.dataframe(df_productos, use_container_width=True, hide_index=True)

# ==========================================
# SECCIÓN: RENDIMIENTO
# ==========================================
elif seccion == "⚡ Rendimiento":
    st.subheader("⚡ Benchmark con Filtros Activos")
    st.info("ℹ️ Estas consultas se ejecutan aplicando los filtros que tienes activos en el sidebar")
    
    consultas_benchmark = {
        "SELECT * (Full Scan)": f"SELECT * FROM fact_ventas_usuario {where_clause}",
        "COUNT(*) Total": f"SELECT COUNT(*) FROM fact_ventas_usuario {where_clause}",
        "SUM por Mes": f"SELECT AnioMes, SUM(venta_neta) FROM fact_ventas_usuario {where_clause} GROUP BY AnioMes",
        "Top 10 Usuarios": f"""
            SELECT usuario_factura, SUM(venta_neta) 
            FROM fact_ventas_usuario {where_clause}
            GROUP BY usuario_factura 
            ORDER BY SUM(venta_neta) DESC LIMIT 10
        """,
        "Agregación Compleja": f"""
            SELECT AnioMes,
                COUNT(DISTINCT id_bodega) as bodegas,
                COUNT(DISTINCT usuario_factura) as usuarios,
                SUM(venta_neta) as venta,
                AVG(venta_neta) as venta_prom
            FROM fact_ventas_usuario {where_clause}
            GROUP BY AnioMes
        """
    }
    
    resultados = []
    progress_bar = st.progress(0)
    status_text = st.empty()
    
    for i, (nombre, query) in enumerate(consultas_benchmark.items()):
        status_text.text(f"⏳ Ejecutando: {nombre}...")
        _, tiempo_ms = ejecutar_consulta_medida(con, query)
        resultados.append({"Consulta": nombre, "Tiempo (ms)": round(tiempo_ms, 2)})
        progress_bar.progress((i + 1) / len(consultas_benchmark))
    
    status_text.text("✅ Benchmark completado")
    
    df_benchmark = pd.DataFrame(resultados)
    
    fig_perf = px.bar(df_benchmark, x='Consulta', y='Tiempo (ms)',
                      title='🏁 Tiempos de Ejecución con Filtros',
                      color='Tiempo (ms)', color_continuous_scale='RdYlGn_r')
    fig_perf.update_layout(template='plotly_dark' if 'Oscuro' in tema else 'plotly_white')
    st.plotly_chart(fig_perf, use_container_width=True)
    
    st.dataframe(df_benchmark, use_container_width=True, hide_index=True)
    
    col_m1, col_m2, col_m3 = st.columns(3)
    with col_m1:
        st.metric("⚡ Más Rápida", f"{df_benchmark['Tiempo (ms)'].min():.2f} ms")
    with col_m2:
        st.metric("🐢 Más Lenta", f"{df_benchmark['Tiempo (ms)'].max():.2f} ms")
    with col_m3:
        st.metric("📊 Promedio", f"{df_benchmark['Tiempo (ms)'].mean():.2f} ms")

# ==========================================
# FOOTER
# ==========================================
st.markdown("---")
st.markdown(f"""
<div style='text-align: center; color: gray; font-size: 0.85rem;'>
    📊 Dashboard Comercial FARMCORP | 
    🕐 Última actualización: {datetime.now().strftime('%d/%m/%Y %H:%M')} | 
    💾 Fuente: DuckDB
</div>
""", unsafe_allow_html=True)