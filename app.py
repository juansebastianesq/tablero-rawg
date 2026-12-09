import streamlit as st
import requests
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

# ---------------------------------------------------------
# CONFIGURACIÓN DE PÁGINA Y PALETA OFICIAL DEL CURSO
# ---------------------------------------------------------
st.set_page_config(
    page_title="Tablero de Videojuegos — API RAWG",
    layout="wide",
)

GRIS_CONTEXTO = "#B9C3D1"
AZUL_DESTAQUE = "#1C4C9A"
PALETA_MULTI = ["#E69F00", "#56B4E9", "#009E73", "#0072B2"]

# ---------------------------------------------------------
# 1. LECTURA SEGURA DEL TOKEN
# ---------------------------------------------------------
try:
    TOKEN = st.secrets["mi_token"]
except Exception:
    st.error(
        "No se encontró el token 'mi_token'. "
        "Verifica que exista en .streamlit/secrets.toml (en local) o en Secrets (en Streamlit Cloud)."
    )
    st.stop()

if not TOKEN or TOKEN in ["AQUI_VA_TU_TOKEN", "PEGA_AQUI_TU_TOKEN_DE_RAWG"]:
    st.error("El token configurado es de ejemplo. Coloca tu API Key real de RAWG.")
    st.stop()


# ---------------------------------------------------------
# 2. CONSULTA A LA API CON CACHÉ Y LIMPIEZA
# ---------------------------------------------------------
@st.cache_data(ttl=3600, show_spinner="Consultando videojuegos en la API de RAWG...")
def cargar_datos_rawg(api_key: str) -> pd.DataFrame:
    url = "https://api.rawg.io/api/games"
    registros = []

    for pagina in range(1, 9):
        parametros = {
            "key": api_key,
            "page": pagina,
            "page_size": 40,
            "metacritic": "1,100",
            "ordering": "-ratings_count",
        }
        try:
            respuesta = requests.get(url, params=parametros, timeout=15)
        except requests.exceptions.RequestException as e:
            raise RuntimeError(f"Error de conexión con la API de RAWG: {e}")

        if respuesta.status_code == 401:
            raise RuntimeError("Token inválido o revocado (Error 401). Revisa tu llave de RAWG.")
        elif respuesta.status_code != 200:
            raise RuntimeError(f"La API devolvió un error inesperado (código {respuesta.status_code}).")

        juegos = respuesta.json().get("results", [])
        for juego in juegos:
            generos = juego.get("genres", [])
            genero_principal = generos[0]["name"] if generos else None
            registros.append({
                "nombre": juego.get("name"),
                "fecha_lanzamiento": juego.get("released"),
                "genero": genero_principal,
                "metacritic": juego.get("metacritic"),
                "calificacion_usuarios": juego.get("rating"),
                "horas_juego": juego.get("playtime"),
                "total_resenas": juego.get("ratings_count"),
            })

    df = pd.DataFrame(registros)

    # Limpieza y conversión de tipos
    df["fecha_lanzamiento"] = pd.to_datetime(df["fecha_lanzamiento"], errors="coerce")
    for col in ["metacritic", "calificacion_usuarios", "horas_juego", "total_resenas"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    df = df.dropna(
        subset=["nombre", "fecha_lanzamiento", "genero", "metacritic", "calificacion_usuarios", "horas_juego"]
    )
    df = df[(df["calificacion_usuarios"] > 0) & (df["horas_juego"] > 0)].copy()
    df["anio"] = df["fecha_lanzamiento"].dt.year.astype(int)

    # 7 géneros principales + "Otros" = 8 grupos categóricos
    top_generos = df["genero"].value_counts().nlargest(7).index
    df["genero"] = df["genero"].where(df["genero"].isin(top_generos), "Otros")

    return df.reset_index(drop=True)


try:
    df = cargar_datos_rawg(TOKEN)
except Exception as e:
    st.error(f"No fue posible cargar los datos desde RAWG: {e}")
    st.stop()

if df.empty:
    st.warning("La API no devolvió registros válidos después de la limpieza.")
    st.stop()

# ---------------------------------------------------------
# 3. CONTROLES EN LA BARRA LATERAL
# ---------------------------------------------------------
st.sidebar.header("Filtros del tablero")
st.sidebar.caption("Ajusta los controles para actualizar los indicadores y las cuatro gráficas.")

anio_min = int(df["anio"].min())
anio_max = int(df["anio"].max())
rango_anios = st.sidebar.slider(
    "Rango de años de lanzamiento",
    min_value=anio_min,
    max_value=anio_max,
    value=(anio_min, anio_max),
)

lista_generos = sorted(df["genero"].unique().tolist())
generos_seleccionados = st.sidebar.multiselect(
    "Géneros de videojuegos",
    options=lista_generos,
    default=lista_generos,
)

mc_minimo = st.sidebar.slider(
    "Puntaje mínimo de Metacritic (puntos)",
    min_value=int(df["metacritic"].min()),
    max_value=int(df["metacritic"].max()),
    value=int(df["metacritic"].min()),
)

# Aplicar filtros
df_filtrado = df[
    (df["anio"] >= rango_anios[0])
    & (df["anio"] <= rango_anios[1])
    & (df["genero"].isin(generos_seleccionados))
    & (df["metacritic"] >= mc_minimo)
].copy()

# ---------------------------------------------------------
# ENCABEZADO Y MANEJO DE ERRORES SI EL FILTRO QUEDA VACÍO
# ---------------------------------------------------------
st.title("Panorama de videojuegos más reseñados: crítica vs. jugadores")
st.caption(
    f"Fuente: API pública de RAWG | Mostrando títulos lanzados entre {rango_anios[0]} y {rango_anios[1]}."
)

if df_filtrado.empty:
    st.warning(
        "No hay videojuegos que coincidan con la combinación de filtros seleccionada. "
        "Amplía el rango de años, selecciona al menos un género o baja el puntaje mínimo de Metacritic."
    )
    st.stop()

# ---------------------------------------------------------
# 4. INDICADORES SUPERIORES (st.metric)
# ---------------------------------------------------------
col_m1, col_m2, col_m3, col_m4 = st.columns(4)

col_m1.metric(
    label="Videojuegos analizados",
    value=f"{len(df_filtrado):,}",
    delta=f"{len(df_filtrado) / len(df) * 100:.0f}% del catálogo",
)
col_m2.metric(
    label="Metacritic promedio",
    value=f"{df_filtrado['metacritic'].mean():.1f} pts",
    delta=f"{df_filtrado['metacritic'].mean() - df['metacritic'].mean():+.1f} vs. total",
)
col_m3.metric(
    label="Calificación usuarios",
    value=f"{df_filtrado['calificacion_usuarios'].mean():.2f} / 5",
    delta=f"{df_filtrado['calificacion_usuarios'].mean() - df['calificacion_usuarios'].mean():+.2f} vs. total",
)
col_m4.metric(
    label="Duración promedio",
    value=f"{df_filtrado['horas_juego'].mean():.1f} h",
    delta=f"{df_filtrado['horas_juego'].mean() - df['horas_juego'].mean():+.1f} h vs. total",
)

st.divider()

# ---------------------------------------------------------
# 5. CUATRO GRÁFICAS (4 TIPOS DE PREGUNTA)
# ---------------------------------------------------------
fila1_col1, fila1_col2 = st.columns(2)
fila2_col1, fila2_col2 = st.columns(2)

# --- GRÁFICA 1: DISTRIBUCIÓN (Histograma Metacritic) ---
with fila1_col1:
    mediana_mc = df_filtrado["metacritic"].median()
    pct_sobresaliente = (df_filtrado["metacritic"] >= 85).mean() * 100
    titulo_g1 = (
        f"La mitad supera {mediana_mc:.0f} pts en Metacritic y {pct_sobresaliente:.0f}% "
        f"alcanza nivel sobresaliente (≥ 85)"
    )

    df_dist = df_filtrado.copy()
    df_dist["nivel"] = df_dist["metacritic"].apply(
        lambda x: "Sobresaliente (≥ 85 pts)" if x >= 85 else "Resto del catálogo (< 85 pts)"
    )

    fig1 = px.histogram(
        df_dist,
        x="metacritic",
        color="nivel",
        nbins=20,
        color_discrete_map={
            "Sobresaliente (≥ 85 pts)": AZUL_DESTAQUE,
            "Resto del catálogo (< 85 pts)": GRIS_CONTEXTO,
        },
        labels={
            "metacritic": "Puntaje Metacritic (puntos, 0–100)",
            "count": "Cantidad de videojuegos (títulos)",
            "nivel": "Nivel de crítica",
        },
        title=titulo_g1,
    )
    fig1.add_vline(
        x=mediana_mc,
        line_dash="dash",
        line_color=AZUL_DESTAQUE,
        annotation_text=f"Mediana: {mediana_mc:.0f} pts",
        annotation_position="top left",
    )
    fig1.update_layout(
        yaxis_title="Cantidad de videojuegos (títulos)",
        bargap=0.08,
        legend_title_text="",
        legend=dict(orientation="h", yanchor="bottom", y=-0.28, xanchor="center", x=0.5),
        margin=dict(t=60, b=60),
    )
    st.plotly_chart(fig1, use_container_width=True)

# --- GRÁFICA 2: COMPARACIÓN (Barras horizontales por género) ---
with fila1_col2:
    resumen_gen = (
        df_filtrado.groupby("genero", as_index=False)
        .agg(metacritic_prom=("metacritic", "mean"), juegos=("nombre", "count"))
        .sort_values("metacritic_prom", ascending=True)
    )
    lider = resumen_gen.iloc[-1]
    titulo_g2 = (
        f"{lider['genero']} lidera la crítica con {lider['metacritic_prom']:.1f} pts "
        f"promedio ({int(lider['juegos'])} títulos)"
    )

    colores_barras = [
        AZUL_DESTAQUE if g == lider["genero"] else GRIS_CONTEXTO
        for g in resumen_gen["genero"]
    ]

    fig2 = go.Figure(
        go.Bar(
            x=resumen_gen["metacritic_prom"],
            y=resumen_gen["genero"],
            orientation="h",
            marker_color=colores_barras,
            text=resumen_gen["metacritic_prom"].round(1),
            textposition="outside",
            hovertemplate="<b>%{y}</b><br>Metacritic promedio: %{x:.1f} pts<extra></extra>",
        )
    )
    fig2.update_layout(
        title=titulo_g2,
        xaxis_title="Metacritic promedio (puntos, 0–100)",
        yaxis_title="Género principal (categoría)",
        xaxis=dict(range=[0, min(105, resumen_gen["metacritic_prom"].max() + 12)]),
        showlegend=False,
        margin=dict(t=60, b=60),
    )
    st.plotly_chart(fig2, use_container_width=True)

# --- GRÁFICA 3: RELACIÓN (Dispersión Metacritic vs Calificación usuarios) ---
with fila2_col1:
    if len(df_filtrado) >= 2 and df_filtrado["metacritic"].nunique() > 1 and df_filtrado["calificacion_usuarios"].nunique() > 1:
        corr = df_filtrado["metacritic"].corr(df_filtrado["calificacion_usuarios"])
        if corr >= 0.4:
            texto_corr = f"Crítica y usuarios coinciden (r = {corr:.2f}): mayor Metacritic implica mejor calificación"
        elif corr >= 0.15:
            texto_corr = f"Relación positiva moderada (r = {corr:.2f}) entre puntaje de crítica y usuarios"
        else:
            texto_corr = f"Crítica y usuarios divergen en este filtro (r = {corr:.2f})"
    else:
        texto_corr = "Comparativa puntual entre puntaje de crítica y calificación de usuarios"

    # Destacar los 4 géneros más frecuentes del filtro con la paleta oficial y el resto en gris
    top4_filtro = df_filtrado["genero"].value_counts().nlargest(4).index.tolist()
    df_rel = df_filtrado.copy()
    df_rel["grupo_color"] = df_rel["genero"].where(df_rel["genero"].isin(top4_filtro), "Resto de géneros")

    mapa_colores = {gen: PALETA_MULTI[i] for i, gen in enumerate(top4_filtro)}
    mapa_colores["Resto de géneros"] = GRIS_CONTEXTO

    fig3 = px.scatter(
        df_rel,
        x="metacritic",
        y="calificacion_usuarios",
        color="grupo_color",
        color_discrete_map=mapa_colores,
        hover_name="nombre",
        hover_data={"anio": True, "horas_juego": True, "grupo_color": False, "genero": True},
        labels={
            "metacritic": "Puntaje Metacritic (puntos, 0–100)",
            "calificacion_usuarios": "Calificación de usuarios (estrellas, 0–5)",
            "grupo_color": "Género",
        },
        title=texto_corr,
        opacity=0.82,
    )
    fig3.update_traces(marker=dict(size=9))
    fig3.update_layout(
        legend_title_text="Género",
        legend=dict(orientation="h", yanchor="bottom", y=-0.30, xanchor="center", x=0.5),
        margin=dict(t=60, b=70),
    )
    st.plotly_chart(fig3, use_container_width=True)

# --- GRÁFICA 4: EVOLUCIÓN (Promedio anual de Metacritic) ---
with fila2_col2:
    por_anio = (
        df_filtrado.groupby("anio", as_index=False)
        .agg(metacritic_prom=("metacritic", "mean"), juegos=("nombre", "count"))
        .sort_values("anio")
    )
    prom_periodo = df_filtrado["metacritic"].mean()

    if len(por_anio) >= 2:
        mejor_a = por_anio.loc[por_anio["metacritic_prom"].idxmax()]
        peor_a = por_anio.loc[por_anio["metacritic_prom"].idxmin()]
        titulo_g4 = (
            f"El pico de calidad fue en {int(mejor_a['anio'])} ({mejor_a['metacritic_prom']:.1f} pts) "
            f"y el mínimo en {int(peor_a['anio'])} ({peor_a['metacritic_prom']:.1f} pts)"
        )
    else:
        unico = por_anio.iloc[0]
        titulo_g4 = f"En {int(unico['anio'])} el promedio de la crítica fue {unico['metacritic_prom']:.1f} pts"

    fig4 = go.Figure()
    fig4.add_trace(
        go.Scatter(
            x=por_anio["anio"],
            y=por_anio["metacritic_prom"],
            mode="lines+markers",
            line=dict(color=AZUL_DESTAQUE, width=2.5),
            marker=dict(size=7, color=AZUL_DESTAQUE),
            customdata=por_anio["juegos"],
            hovertemplate=(
                "<b>Año %{x}</b><br>"
                "Metacritic promedio: %{y:.1f} pts<br>"
                "Títulos en muestra: %{customdata}<extra></extra>"
            ),
        )
    )
    fig4.add_hline(
        y=prom_periodo,
        line_dash="dot",
        line_color=GRIS_CONTEXTO,
        annotation_text=f"Promedio del periodo: {prom_periodo:.1f} pts",
        annotation_position="bottom right",
    )
    fig4.update_layout(
        title=titulo_g4,
        xaxis_title="Año de lanzamiento (año)",
        yaxis_title="Metacritic promedio (puntos, 0–100)",
        showlegend=False,
        margin=dict(t=60, b=60),
    )
    st.plotly_chart(fig4, use_container_width=True)