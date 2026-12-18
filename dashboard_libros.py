from datetime import datetime
import hashlib
import hmac
from io import BytesIO
import re
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

st.set_page_config(
    page_title="Ventas de Libros · Studio",
    page_icon="📖",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Columnas sensibles a enmascarar para 'lector' (se excluye nombre/cliente a propósito)
COLUMNAS_SENSIBLES_KEYWORDS = (
    "correo",
    "email",
    "mail",
    "tel",
    "cel",
    "whatsapp",
    "direccion",
    "dirección",
    "cedula",
    "cédula",
    "dni",
    "ruc",
    "documento",
    "identificacion",
    "identificación",
)


def obtener_perfil_usuario(usuario: str) -> str:
    """Devuelve 'admin' o 'lector' según la tabla [perfiles] en st.secrets."""
    perfiles = st.secrets.get("perfiles", {})
    perfiles_norm = {
        str(k).strip().lower(): str(v).strip().lower()
        for k, v in dict(perfiles).items()
    }
    rol = perfiles_norm.get(usuario, "lector")
    return rol if rol in {"admin", "lector"} else "lector"


def verificar_acceso() -> bool:
    """Control de acceso para un máximo de 4 usuarios configurados en st.secrets."""
    if st.session_state.get("autenticado"):
        if "perfil_actual" not in st.session_state:
            st.session_state["perfil_actual"] = obtener_perfil_usuario(
                st.session_state.get("usuario_actual", "")
            )
        return True

    usuarios_autorizados = st.secrets.get("usuarios", {})
    if not usuarios_autorizados:
        st.error(
            "⚠️ Sistema de seguridad activo, pero aún no hay usuarios configurados en **Secrets** de Streamlit Cloud."
        )
        st.stop()

    st.markdown(
        """
        <style>
            .login-header {
                background: linear-gradient(120deg, #1E1B4B 0%, #312E81 55%, #4338CA 100%);
                color: #FFFFFF;
                padding: 1.5rem;
                border-radius: 16px;
                text-align: center;
                margin-bottom: 1.25rem;
                box-shadow: 0 12px 28px -12px rgba(30, 27, 75, 0.5);
            }
            .login-header h2 {
                color: #FFFFFF !important;
                margin: 0 0 0.3rem 0 !important;
                font-size: 1.5rem !important;
            }
            .login-header p {
                color: #E0E7FF;
                margin: 0;
                font-size: 0.9rem;
            }
        </style>
        """,
        unsafe_allow_html=True,
    )

    _, col_centro, _ = st.columns([1, 1.35, 1])
    with col_centro:
        st.markdown(
            """
            <div class="login-header">
                <h2>🔒 Acceso Restringido</h2>
                <p>Panel de Ventas · Libros · Uso interno autorizado</p>
            </div>
            """,
            unsafe_allow_html=True,
        )
        with st.form("form_login", clear_on_submit=False):
            usuario = (
                st.text_input("Usuario", placeholder="Ej. usuario1").strip().lower()
            )
            clave = st.text_input(
                "Contraseña", type="password", placeholder="••••••••"
            )
            entrar = st.form_submit_button(
                "Ingresar al panel", use_container_width=True
            )

            if entrar:
                usuarios_norm = {
                    str(k).strip().lower(): str(v)
                    for k, v in dict(usuarios_autorizados).items()
                }
                if usuario in usuarios_norm and hmac.compare_digest(
                    clave, usuarios_norm[usuario]
                ):
                    st.session_state["autenticado"] = True
                    st.session_state["usuario_actual"] = usuario
                    st.session_state["perfil_actual"] = obtener_perfil_usuario(
                        usuario
                    )
                    st.rerun()
                else:
                    st.error("❌ Usuario o contraseña incorrectos.")

    return False


if not verificar_acceso():
    st.stop()

perfil_actual = st.session_state.get("perfil_actual", "lector")
es_admin = perfil_actual == "admin"


URL_CSV = (
    "https://docs.google.com/spreadsheets/d/"
    "1C3TIWWyNhyB-PVZHuTcS4Vhib3onPMf-LPTa8ckrR-4/edit?resourcekey=&gid=2003040125#gid=2003040125"
)

MESES_ES = {
    1: "ene",
    2: "feb",
    3: "mar",
    4: "abr",
    5: "may",
    6: "jun",
    7: "jul",
    8: "ago",
    9: "sep",
    10: "oct",
    11: "nov",
    12: "dic",
}

st.markdown(
    """
    <style>
        .block-container {
            padding-top: 1.4rem;
            padding-bottom: 2.5rem;
            max-width: 1380px;
        }
        .hero-box {
            background: linear-gradient(125deg, #0F172A 0%, #312E81 52%, #4F46E5 100%);
            color: #FFFFFF;
            padding: 1.5rem 1.85rem;
            border-radius: 18px;
            margin-bottom: 1.25rem;
            box-shadow: 0 14px 30px -16px rgba(15, 23, 42, 0.65);
            border: 1px solid rgba(255, 255, 255, 0.12);
        }
        .hero-box h1 {
            color: #FFFFFF !important;
            font-size: 1.8rem !important;
            font-weight: 700 !important;
            margin: 0 0 0.3rem 0 !important;
            padding: 0 !important;
            letter-spacing: -0.02em;
        }
        .hero-box p {
            color: #E0E7FF;
            margin: 0;
            font-size: 0.94rem;
        }
        .kpi-card {
            background: var(--secondary-background-color);
            border: 1px solid rgba(148, 163, 184, 0.22);
            border-radius: 16px;
            padding: 1.05rem 1.25rem;
            box-shadow: 0 6px 18px -12px rgba(15, 23, 42, 0.35);
            position: relative;
            overflow: hidden;
        }
        .kpi-card::before {
            content: "";
            position: absolute;
            top: 0;
            left: 0;
            right: 0;
            height: 4px;
            background: #6366F1;
        }
        .kpi-card.emerald::before { background: #10B981; }
        .kpi-card.amber::before { background: #F59E0B; }
        .kpi-card.slate::before { background: #64748B; }
        .kpi-label {
            font-size: 0.74rem;
            font-weight: 700;
            text-transform: uppercase;
            letter-spacing: 0.06em;
            opacity: 0.72;
            margin-bottom: 0.35rem;
        }
        .kpi-value {
            font-size: 1.75rem;
            font-weight: 800;
            line-height: 1.1;
            letter-spacing: -0.02em;
        }
        .kpi-sub {
            font-size: 0.82rem;
            opacity: 0.78;
            margin-top: 0.3rem;
        }
        .section-card {
            background: var(--secondary-background-color);
            border: 1px solid rgba(148, 163, 184, 0.22);
            border-radius: 16px;
            padding: 1.15rem 1.35rem 0.95rem 1.35rem;
            box-shadow: 0 6px 20px -14px rgba(15, 23, 42, 0.35);
            margin-bottom: 1rem;
        }
        .section-title {
            font-size: 1rem;
            font-weight: 700;
            margin-bottom: 0.15rem;
            letter-spacing: -0.01em;
        }
        .section-sub {
            font-size: 0.8rem;
            opacity: 0.72;
            margin-bottom: 0.75rem;
        }
        .bar-row {
            margin-bottom: 0.72rem;
        }
        .bar-meta {
            display: flex;
            justify-content: space-between;
            align-items: center;
            font-size: 0.85rem;
            margin-bottom: 0.26rem;
        }
        .bar-name {
            display: inline-flex;
            align-items: center;
            gap: 0.45rem;
            font-weight: 700;
        }
        .bar-dot {
            width: 10px;
            height: 10px;
            border-radius: 999px;
            display: inline-block;
        }
        .bar-stats {
            opacity: 0.9;
            font-variant-numeric: tabular-nums;
        }
        .bar-track {
            width: 100%;
            height: 8px;
            border-radius: 999px;
            background: rgba(148, 163, 184, 0.2);
            overflow: hidden;
        }
        .bar-fill {
            height: 100%;
            border-radius: 999px;
        }
        .matrix-table {
            width: 100%;
            border-collapse: separate;
            border-spacing: 0 6px;
            font-size: 0.85rem;
        }
        .matrix-table th {
            text-align: center;
            font-size: 0.75rem;
            text-transform: uppercase;
            letter-spacing: 0.05em;
            opacity: 0.75;
            padding: 0.25rem 0.4rem;
        }
        .matrix-table th:first-child {
            text-align: left;
        }
        .matrix-table td {
            text-align: center;
            padding: 0.5rem 0.45rem;
            background: rgba(148, 163, 184, 0.08);
            font-variant-numeric: tabular-nums;
        }
        .matrix-table td:first-child {
            text-align: left;
            font-weight: 700;
            border-radius: 10px 0 0 10px;
        }
        .matrix-table td:last-child {
            border-radius: 0 10px 10px 0;
        }
        .matrix-pill {
            display: inline-block;
            min-width: 28px;
            padding: 0.15rem 0.45rem;
            border-radius: 999px;
            font-weight: 700;
            font-size: 0.8rem;
        }
    </style>
    """,
    unsafe_allow_html=True,
)


def parsear_fecha(valor):
    if pd.isna(valor):
        return None
    texto = str(valor).strip()
    if not texto:
        return None
    for formato in ("%d-%m-%Y", "%d/%m/%Y", "%d/%m/%Y %H:%M:%S", "%Y-%m-%d"):
        try:
            return datetime.strptime(texto, formato).date()
        except ValueError:
            continue
    dt = pd.to_datetime(texto, dayfirst=True, errors="coerce")
    return dt.date() if pd.notna(dt) else None


def formatear_fecha_es(d) -> str:
    if pd.isna(d) or d is None:
        return ""
    return f"{d.day:02d} {MESES_ES.get(d.month, '')} {d.year}".strip()


def buscar_columna(df: pd.DataFrame, objetivo_upper: str) -> str | None:
    for col in df.columns:
        if col.strip().upper() == objetivo_upper:
            return col
    return objetivo_upper if objetivo_upper in df.columns else None


def normalizar_campo_texto(valor) -> str:
    """Normaliza Grado y Letra para filtrado limpio sin perder vacíos."""
    if pd.isna(valor):
        return "SIN ESPECIFICAR"
    texto = str(valor).strip().upper()
    if not texto or texto in {"NONE", "NAN", "NULL", "-"}:
        return "SIN ESPECIFICAR"
    return texto


def extraer_libros_fila(valor: str) -> list[str]:
    """Separa múltiples libros por coma sin crear categorías combinadas."""
    if pd.isna(valor):
        return ["SIN ESPECIFICAR"]
    partes = [p.strip().upper() for p in str(valor).split(",") if p.strip()]
    return partes if partes else ["SIN ESPECIFICAR"]


def ordenar_opciones(valores: set[str]) -> list[str]:
    """Ordena grados/letras numéricamente si aplica y deja 'SIN ESPECIFICAR' al final."""
    sin_esp = "SIN ESPECIFICAR" in valores
    limpios = [v for v in valores if v != "SIN ESPECIFICAR"]

    def clave_orden(val: str):
        m = re.match(r"^(\d+)(.*)$", val)
        if m:
            return (0, int(m.group(1)), m.group(2))
        return (1, 0, val)

    ordenados = sorted(limpios, key=clave_orden)
    if sin_esp:
        ordenados.append("SIN ESPECIFICAR")
    return ordenados


def es_columna_sensible(nombre_col: str) -> bool:
    col_lower = nombre_col.strip().lower()
    if any(k in col_lower for k in ("nombre", "cliente")):
        return False
    return any(kw in col_lower for kw in COLUMNAS_SENSIBLES_KEYWORDS)


def enmascarar_valor(valor, nombre_col: str) -> str:
    """Enmascara datos sensibles manteniendo referencia parcial no identificable."""
    if pd.isna(valor):
        return ""
    texto = str(valor).strip()
    if not texto:
        return ""

    col_lower = nombre_col.strip().lower()

    if "@" in texto or any(k in col_lower for k in ("correo", "email", "mail")):
        if "@" in texto:
            usuario_mail, dominio = texto.split("@", 1)
            prefijo = usuario_mail[0] if usuario_mail else "*"
            return f"{prefijo}***@{dominio}"
        return f"{texto[:2]}***"

    solo_digitos = re.sub(r"\D", "", texto)
    if any(
        k in col_lower
        for k in ("tel", "cel", "whatsapp", "cedula", "cédula", "dni", "ruc", "documento")
    ):
        if len(solo_digitos) >= 4:
            return f"****{solo_digitos[-4:]}"
        return "****"

    palabras = texto.split()
    return " ".join(f"{p[0]}***" if len(p) > 1 else "*" for p in palabras)


def aplicar_privacidad_por_rol(
    df_tabla: pd.DataFrame, admin: bool
) -> tuple[pd.DataFrame, list[str]]:
    if admin:
        return df_tabla.copy(), []

    df_seguro = df_tabla.copy()
    cols_protegidas = []
    for col in df_seguro.columns:
        if es_columna_sensible(col):
            cols_protegidas.append(col)
            df_seguro[col] = df_seguro[col].apply(lambda v: enmascarar_valor(v, col))
    return df_seguro, cols_protegidas


def construir_clave_duplicado(
    fila: pd.Series, cols_identidad: list[str], libros: list[str]
) -> str:
    """Genera una huella corta para detectar posibles reenvíos del formulario."""
    partes_id = [
        str(fila.get(c, "")).strip().lower()
        for c in cols_identidad
        if pd.notna(fila.get(c, ""))
    ]
    base = "|".join(
        [
            ",".join(partes_id),
            "|".join(sorted(libros)),
            str(fila.get("_grado", "")),
            str(fila.get("_letra", "")),
            str(fila.get("_fecha", "")),
        ]
    )
    return hashlib.sha1(base.encode("utf-8")).hexdigest()[:12]


def render_barras_progreso(
    df_items: pd.DataFrame,
    col_nombre: str,
    col_valor: str,
    col_pct: str,
    color_map: dict[str, str] | None = None,
    color_default: str = "#6366F1",
    color_sin_dato: str = "#64748B",
):
    """Renderiza barras horizontales fijas (sin clic ni zoom)."""
    for _, row in df_items.iterrows():
        nombre = str(row[col_nombre])
        valor = int(row[col_valor])
        pct = float(row[col_pct])
        ancho = max(pct, 4.0) if valor > 0 else 0.0
        if nombre == "SIN ESPECIFICAR":
            color = color_sin_dato
        elif color_map and nombre in color_map:
            color = color_map[nombre]
        else:
            color = color_default

        st.markdown(
            f"""
            <div class="bar-row">
                <div class="bar-meta">
                    <span class="bar-name">
                        <span class="bar-dot" style="background:{color};"></span>
                        {nombre}
                    </span>
                    <span class="bar-stats"><b>{valor}</b> · {pct:.1f}%</span>
                </div>
                <div class="bar-track">
                    <div class="bar-fill" style="width:{ancho:.1f}%; background:{color};"></div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )


@st.cache_data(ttl=180, show_spinner="Sincronizando con Google Sheets...")
def cargar_datos():
    df = pd.read_csv(URL_CSV, dtype=str)
    df.columns = [str(c).strip() for c in df.columns]

    col_libro = buscar_columna(df, "LIBRO")
    if col_libro:
        df["_libros_lista"] = df[col_libro].apply(extraer_libros_fila)
    else:
        df["_libros_lista"] = [["SIN ESPECIFICAR"]] * len(df)

    col_grado = buscar_columna(df, "GRADO")
    df["_grado"] = (
        df[col_grado].apply(normalizar_campo_texto) if col_grado else "SIN ESPECIFICAR"
    )

    col_letra = buscar_columna(df, "LETRA")
    df["_letra"] = (
        df[col_letra].apply(normalizar_campo_texto) if col_letra else "SIN ESPECIFICAR"
    )

    fechas_compra = (
        df["Fecha De Compra"].apply(parsear_fecha)
        if "Fecha De Compra" in df.columns
        else pd.Series([None] * len(df))
    )
    fechas_marca = (
        df["Marca temporal"].apply(parsear_fecha)
        if "Marca temporal" in df.columns
        else pd.Series([None] * len(df))
    )
    df["_fecha"] = fechas_compra.combine_first(fechas_marca)
    return df


def generar_excel(
    tabla_limpia: pd.DataFrame,
    resumen_libros: pd.DataFrame,
    resumen_fechas: pd.DataFrame,
    resumen_grado_letra: pd.DataFrame,
) -> bytes:
    buffer = BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        tabla_limpia.to_excel(writer, index=False, sheet_name="Detalle")
        resumen_libros.to_excel(writer, index=False, sheet_name="Resumen_Libros")
        resumen_fechas.to_excel(writer, index=False, sheet_name="Resumen_Fechas")
        resumen_grado_letra.to_excel(
            writer, index=False, sheet_name="Resumen_Grado_Letra"
        )

        # Ajuste rápido de anchos usando muestra acotada para mantener agilidad con 3,000+ filas
        muestra_max = 120 if len(tabla_limpia) > 1500 else 200
        for nombre_hoja, frame in [
            ("Detalle", tabla_limpia),
            ("Resumen_Libros", resumen_libros),
            ("Resumen_Fechas", resumen_fechas),
            ("Resumen_Grado_Letra", resumen_grado_letra),
        ]:
            ws = writer.sheets[nombre_hoja]
            for idx, col in enumerate(frame.columns, start=1):
                max_len = max(
                    [len(str(col))]
                    + [
                        len(str(v))
                        for v in frame[col].head(muestra_max).tolist()
                        if pd.notna(v)
                    ]
                )
                letra_col = ws.cell(row=1, column=idx).column_letter
                ws.column_dimensions[letra_col].width = min(max(max_len + 4, 12), 45)

    return buffer.getvalue()


# --- Carga de datos ---
try:
    df_nuevo = cargar_datos()
    st.session_state["ultimo_df"] = df_nuevo
    st.session_state["ultima_sync"] = datetime.now().strftime("%d/%m/%Y %H:%M:%S")
except Exception as e:
    if "ultimo_df" in st.session_state:
        st.warning(f"Sin conexión nueva ({e}). Mostrando último respaldo.")
    else:
        st.error(f"No se pudo conectar con Google Sheets: {e}")
        st.stop()

df = st.session_state["ultimo_df"].copy()

# --- Barra lateral ---
etiqueta_perfil = "🛡️ Administrador" if es_admin else "👁️ Lector"
st.sidebar.markdown(
    f"👤 Sesión: **{st.session_state.get('usuario_actual', '')}**  \n"
    f"Perfil: **{etiqueta_perfil}**"
)
if st.sidebar.button("🚪 Cerrar sesión", use_container_width=True):
    st.session_state["autenticado"] = False
    st.session_state.pop("usuario_actual", None)
    st.session_state.pop("perfil_actual", None)
    st.rerun()

st.sidebar.markdown("---")
st.sidebar.markdown("### 🎛️ Filtros de Reporte")
if "ultima_sync" in st.session_state:
    st.sidebar.caption(f"🟢 Sincronizado: {st.session_state['ultima_sync']}")

if st.sidebar.button("🔄 Actualizar datos", use_container_width=True):
    st.cache_data.clear()
    st.rerun()

st.sidebar.markdown("---")

libros_base = ["HISTORY", "BIOLOGY"]
todos_los_libros = {
    lib
    for lista in df["_libros_lista"]
    for lib in lista
    if lib != "SIN ESPECIFICAR"
}
otros_libros = sorted([x for x in todos_los_libros if x not in libros_base])
opciones_libros = libros_base + otros_libros
if any("SIN ESPECIFICAR" in lista for lista in df["_libros_lista"]):
    opciones_libros.append("SIN ESPECIFICAR")

libros_sel = st.sidebar.multiselect(
    "Filtrar por libro",
    options=opciones_libros,
    default=[],
    placeholder="Todos los libros",
)

opciones_grado = ordenar_opciones(set(df["_grado"].dropna().unique()))
grados_sel = st.sidebar.multiselect(
    "Filtrar por Grado",
    options=opciones_grado,
    default=[],
    placeholder="Todos los grados",
)

opciones_letra = ordenar_opciones(set(df["_letra"].dropna().unique()))
letras_sel = st.sidebar.multiselect(
    "Filtrar por Letra",
    options=opciones_letra,
    default=[],
    placeholder="Todas las letras",
)

usar_fechas = st.sidebar.checkbox("Filtrar por rango de fechas", value=False)
fecha_ini = None
fecha_fin = None

if usar_fechas:
    fechas_validas = df["_fecha"].dropna()
    if not fechas_validas.empty:
        min_f, max_f = fechas_validas.min(), fechas_validas.max()
    else:
        min_f = max_f = datetime.today().date()

    rango = st.sidebar.date_input(
        "Rango de fechas",
        value=(min_f, max_f),
        min_value=min_f,
        max_value=max_f,
    )
    if isinstance(rango, tuple) and len(rango) == 2:
        fecha_ini, fecha_fin = rango
    elif isinstance(rango, tuple) and len(rango) == 1:
        fecha_ini = fecha_fin = rango[0]

placeholder_busqueda = (
    "Nombre, correo, teléfono..." if es_admin else "Nombre, libro, grado, letra..."
)
busqueda = (
    st.sidebar.text_input(
        "Búsqueda rápida",
        placeholder=placeholder_busqueda,
    )
    .strip()
    .lower()
)

# --- Aplicar filtros ---
mascara = pd.Series([True] * len(df), index=df.index)
if libros_sel:
    mascara &= df["_libros_lista"].apply(
        lambda lista: any(lib in libros_sel for lib in lista)
    )
if grados_sel:
    mascara &= df["_grado"].isin(grados_sel)
if letras_sel:
    mascara &= df["_letra"].isin(letras_sel)
if usar_fechas and fecha_ini and fecha_fin:
    mascara &= (
        df["_fecha"].notna()
        & (df["_fecha"] >= fecha_ini)
        & (df["_fecha"] <= fecha_fin)
    )

df_filtrado = df[mascara].copy()
cols_internas = ["_libros_lista", "_fecha", "_grado", "_letra"]
tabla_limpia = df_filtrado.drop(columns=cols_internas, errors="ignore")

tabla_visible, cols_enmascaradas = aplicar_privacidad_por_rol(tabla_limpia, es_admin)

if busqueda:
    coincide_texto = tabla_visible.apply(
        lambda fila: any(busqueda in str(val).lower() for val in fila if pd.notna(val)),
        axis=1,
    )
    df_filtrado = df_filtrado[coincide_texto].copy()
    tabla_limpia = tabla_limpia[coincide_texto].copy()
    tabla_visible = tabla_visible[coincide_texto].copy()

# --- Detección de posibles duplicados (sin tocar Google Sheets) ---
posibles_duplicados = 0
duplicados_mask = pd.Series([False] * len(tabla_limpia), index=tabla_limpia.index)
if not tabla_limpia.empty:
    cols_id = [
        c
        for c in tabla_limpia.columns
        if any(
            k in c.lower()
            for k in ("correo", "email", "recibo", "factura", "folio", "nombre", "cliente")
        )
    ]
    claves = [
        construir_clave_duplicado(
            df_filtrado.loc[idx], cols_id, df_filtrado.loc[idx, "_libros_lista"]
        )
        for idx in df_filtrado.index
    ]
    conteo_claves = pd.Series(claves).value_counts()
    duplicados_mask = pd.Series(claves, index=tabla_limpia.index).map(conteo_claves).fillna(0) > 1
    posibles_duplicados = int(duplicados_mask.sum())

# --- Encabezado ---
st.markdown(
    f"""
    <div class="hero-box">
        <h1>📖 Panel de Ventas · Libros</h1>
        <p>Reportes en tiempo real desde Google Sheets · Perfil activo: {etiqueta_perfil}</p>
    </div>
    """,
    unsafe_allow_html=True,
)

if es_admin and posibles_duplicados > 0:
    st.warning(
        f"⚠️ Se detectaron **{posibles_duplicados}** filas con coincidencia probable de reenvío "
        "(mismo libro, grado/letra, fecha y datos de referencia). Revisa la pestaña **Registros y Exportación**."
    )

# --- KPIs ---
serie_libros_individuales = (
    df_filtrado["_libros_lista"].explode().dropna().astype(str)
    if not df_filtrado.empty
    else pd.Series([], dtype="str")
)

total_unidades_libros = len(serie_libros_individuales)
cant_history = int((serie_libros_individuales == "HISTORY").sum())
cant_biology = int((serie_libros_individuales == "BIOLOGY").sum())
cant_otros = int(
    serie_libros_individuales[
        ~serie_libros_individuales.isin(["HISTORY", "BIOLOGY"])
    ].count()
)

pct_h = (
    f"{cant_history / total_unidades_libros * 100:.1f}% del total"
    if total_unidades_libros > 0
    else "0.0% del total"
)
pct_b = (
    f"{cant_biology / total_unidades_libros * 100:.1f}% del total"
    if total_unidades_libros > 0
    else "0.0% del total"
)

k1, k2, k3, k4 = st.columns(4)
with k1:
    st.markdown(
        f'<div class="kpi-card"><div class="kpi-label">Total Libros</div><div class="kpi-value">{total_unidades_libros}</div><div class="kpi-sub">Unidades filtradas</div></div>',
        unsafe_allow_html=True,
    )
with k2:
    st.markdown(
        f'<div class="kpi-card emerald"><div class="kpi-label">HISTORY</div><div class="kpi-value">{cant_history}</div><div class="kpi-sub">{pct_h}</div></div>',
        unsafe_allow_html=True,
    )
with k3:
    st.markdown(
        f'<div class="kpi-card amber"><div class="kpi-label">BIOLOGY</div><div class="kpi-value">{cant_biology}</div><div class="kpi-sub">{pct_b}</div></div>',
        unsafe_allow_html=True,
    )
with k4:
    st.markdown(
        f'<div class="kpi-card slate"><div class="kpi-label">Otros / Sin dato</div><div class="kpi-value">{cant_otros}</div><div class="kpi-sub">Otras categorías</div></div>',
        unsafe_allow_html=True,
    )

st.markdown("<br>", unsafe_allow_html=True)

# --- Resúmenes vectorizados ---
resumen_libros = (
    serie_libros_individuales.value_counts()
    .rename_axis("Libro")
    .reset_index(name="Ventas")
)
if not resumen_libros.empty and total_unidades_libros > 0:
    resumen_libros["Porcentaje (%)"] = (
        resumen_libros["Ventas"] / total_unidades_libros * 100
    ).round(1)

fechas_series = df_filtrado["_fecha"].dropna()
if not fechas_series.empty:
    resumen_fechas = (
        fechas_series.value_counts()
        .sort_index()
        .rename_axis("Fecha")
        .reset_index(name="Ventas")
    )
    resumen_fechas["Acumulado"] = resumen_fechas["Ventas"].cumsum()
    resumen_fechas["Fecha_Etiqueta"] = resumen_fechas["Fecha"].apply(formatear_fecha_es)
    total_dias_ventas = int(resumen_fechas["Ventas"].sum())
    resumen_fechas["Porcentaje (%)"] = (
        resumen_fechas["Ventas"] / total_dias_ventas * 100
        if total_dias_ventas > 0
        else 0.0
    ).round(1)
else:
    resumen_fechas = pd.DataFrame(
        columns=["Fecha", "Ventas", "Acumulado", "Fecha_Etiqueta", "Porcentaje (%)"]
    )

if not df_filtrado.empty and total_unidades_libros > 0:
    df_gl = (
        df_filtrado[["_grado", "_letra", "_libros_lista"]]
        .explode("_libros_lista")
        .rename(columns={"_grado": "Grado", "_letra": "Letra", "_libros_lista": "Libro"})
    )
    resumen_grado_letra = (
        df_gl.groupby(["Grado", "Letra"], as_index=False)
        .size()
        .rename(columns={"size": "Ventas"})
    )
    resumen_grado_letra["Grupo"] = resumen_grado_letra.apply(
        lambda r: (
            f"{r['Grado']} · {r['Letra']}"
            if r["Grado"] != "SIN ESPECIFICAR" or r["Letra"] != "SIN ESPECIFICAR"
            else "SIN ESPECIFICAR"
        ),
        axis=1,
    )
    resumen_grado_letra["Porcentaje (%)"] = (
        resumen_grado_letra["Ventas"] / total_unidades_libros * 100
    ).round(1)
    resumen_grado_letra = resumen_grado_letra.sort_values(
        by=["Ventas", "Grado", "Letra"], ascending=[False, True, True]
    ).reset_index(drop=True)
else:
    df_gl = pd.DataFrame(columns=["Grado", "Letra", "Libro"])
    resumen_grado_letra = pd.DataFrame(
        columns=["Grado", "Letra", "Ventas", "Grupo", "Porcentaje (%)"]
    )

# --- Pestañas ---
tab_graficos, tab_datos = st.tabs(
    ["📊 Gráficos y Resumen", "📋 Registros y Exportación"]
)

with tab_graficos:
    g1, g2 = st.columns([1.02, 1.28])

    with g1:
        st.markdown(
            '<div class="section-card">'
            '<div class="section-title">Ventas por Libro</div>'
            '<div class="section-sub">Participación visual y desglose por título</div>',
            unsafe_allow_html=True,
        )
        if not resumen_libros.empty:
            color_map = {
                "HISTORY": "#10B981",
                "BIOLOGY": "#F59E0B",
                "SIN ESPECIFICAR": "#64748B",
            }
            colores_donut = [
                color_map.get(lib, "#6366F1") for lib in resumen_libros["Libro"]
            ]

            fig_donut = go.Figure(
                go.Pie(
                    labels=resumen_libros["Libro"],
                    values=resumen_libros["Ventas"],
                    hole=0.64,
                    sort=False,
                    textinfo="percent",
                    textposition="inside",
                    textfont=dict(color="#FFFFFF", size=12),
                    marker=dict(
                        colors=colores_donut,
                        line=dict(color="rgba(15, 23, 42, 0.35)", width=2),
                    ),
                    hoverinfo="skip",
                )
            )
            fig_donut.add_annotation(
                text=f"<b>{total_unidades_libros}</b><br><span style='font-size:11px;color:#94A3B8'>libros</span>",
                x=0.5,
                y=0.5,
                showarrow=False,
                font=dict(size=22, color="#F8FAFC"),
            )
            fig_donut.update_layout(
                height=230,
                margin=dict(l=8, r=8, t=8, b=8),
                paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor="rgba(0,0,0,0)",
                showlegend=False,
            )
            st.plotly_chart(
                fig_donut,
                use_container_width=True,
                config={"staticPlot": True, "displayModeBar": False},
            )

            render_barras_progreso(
                resumen_libros,
                col_nombre="Libro",
                col_valor="Ventas",
                col_pct="Porcentaje (%)",
                color_map=color_map,
            )
        else:
            st.info("No hay datos para mostrar con los filtros actuales.")
        st.markdown("</div>", unsafe_allow_html=True)

    with g2:
        st.markdown(
            '<div class="section-card">'
            '<div class="section-title">Evolución Diaria y Acumulada</div>'
            '<div class="section-sub">Vista fija de ventas por fecha y acumulado</div>',
            unsafe_allow_html=True,
        )
        if not resumen_fechas.empty:
            fig_fechas = go.Figure()

            fig_fechas.add_trace(
                go.Bar(
                    x=resumen_fechas["Fecha_Etiqueta"],
                    y=resumen_fechas["Ventas"],
                    name="Ventas del día",
                    text=resumen_fechas["Ventas"].astype(str),
                    textposition="outside",
                    cliponaxis=False,
                    textfont=dict(color="#34D399", size=11),
                    marker=dict(
                        color="rgba(16, 185, 129, 0.85)",
                        line=dict(color="#10B981", width=1.5),
                        cornerradius=8,
                    ),
                )
            )

            fig_fechas.add_trace(
                go.Scatter(
                    x=resumen_fechas["Fecha_Etiqueta"],
                    y=resumen_fechas["Acumulado"],
                    name="Acumulado",
                    mode="lines+markers+text",
                    text=resumen_fechas["Acumulado"].astype(str),
                    textposition="top center",
                    textfont=dict(color="#C7D2FE", size=12),
                    fill="tozeroy",
                    fillcolor="rgba(99, 102, 241, 0.14)",
                    line=dict(color="#818CF8", width=3, shape="spline"),
                    marker=dict(
                        size=10, color="#6366F1", line=dict(color="#FFFFFF", width=2)
                    ),
                )
            )

            max_f = max(int(resumen_fechas["Acumulado"].max()) + 2, 3)
            fig_fechas.update_layout(
                height=245,
                margin=dict(l=8, r=12, t=32, b=8),
                paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor="rgba(0,0,0,0)",
                barmode="group",
                bargap=0.35,
                dragmode=False,
                legend=dict(
                    orientation="h",
                    yanchor="bottom",
                    y=1.02,
                    xanchor="right",
                    x=1,
                ),
                yaxis=dict(
                    range=[0, max_f],
                    dtick=1 if max_f <= 12 else None,
                    gridcolor="rgba(148, 163, 184, 0.16)",
                    zeroline=False,
                    fixedrange=True,
                ),
                xaxis=dict(
                    title="",
                    type="category",
                    fixedrange=True,
                    tickfont=dict(size=12),
                ),
            )
            st.plotly_chart(
                fig_fechas,
                use_container_width=True,
                config={"staticPlot": True, "displayModeBar": False},
            )

            render_barras_progreso(
                resumen_fechas.sort_values("Fecha", ascending=False),
                col_nombre="Fecha_Etiqueta",
                col_valor="Ventas",
                col_pct="Porcentaje (%)",
                color_default="#10B981",
            )
        else:
            st.info("No hay fechas válidas para graficar en este rango.")
        st.markdown("</div>", unsafe_allow_html=True)

    b1, b2 = st.columns([1.15, 1])

    with b1:
        st.markdown(
            '<div class="section-card">'
            '<div class="section-title">Ventas por Grado y Letra</div>'
            '<div class="section-sub">Barras fijas por combinación académica</div>',
            unsafe_allow_html=True,
        )
        if not resumen_grado_letra.empty:
            render_barras_progreso(
                resumen_grado_letra,
                col_nombre="Grupo",
                col_valor="Ventas",
                col_pct="Porcentaje (%)",
                color_default="#6366F1",
            )
        else:
            st.info("No hay datos de Grado y Letra para mostrar con los filtros actuales.")
        st.markdown("</div>", unsafe_allow_html=True)

    with b2:
        st.markdown(
            '<div class="section-card">'
            '<div class="section-title">Matriz Libro × Grado</div>'
            '<div class="section-sub">Tabla fija sin movimiento al hacer clic</div>',
            unsafe_allow_html=True,
        )
        if not df_gl.empty:
            matriz = pd.crosstab(df_gl["Grado"], df_gl["Libro"])
            grados_ordenados = [
                g for g in ordenar_opciones(set(matriz.index)) if g in matriz.index
            ]
            libros_cols = [c for c in ["HISTORY", "BIOLOGY"] if c in matriz.columns] + [
                c for c in sorted(matriz.columns) if c not in {"HISTORY", "BIOLOGY"}
            ]
            matriz = matriz.reindex(index=grados_ordenados, columns=libros_cols, fill_value=0)
            max_val = max(int(matriz.values.max()), 1)

            encabezados = "".join(f"<th>{col}</th>" for col in matriz.columns)
            filas_html = []
            for grado, fila in matriz.iterrows():
                celdas = []
                for libro, val in fila.items():
                    v = int(val)
                    if v == 0:
                        estilo = "background:rgba(148,163,184,0.12);color:#94A3B8;"
                    elif libro == "HISTORY":
                        estilo = "background:rgba(16,185,129,0.22);color:#34D399;"
                    elif libro == "BIOLOGY":
                        estilo = "background:rgba(245,158,11,0.22);color:#FBBF24;"
                    else:
                        alpha = 0.18 + 0.35 * (v / max_val)
                        estilo = f"background:rgba(99,102,241,{alpha:.2f});color:#E0E7FF;"
                    celdas.append(f'<td><span class="matrix-pill" style="{estilo}">{v}</span></td>')
                filas_html.append(f"<tr><td>{grado}</td>{''.join(celdas)}</tr>")

            st.markdown(
                f'<table class="matrix-table"><thead><tr><th>Grado</th>{encabezados}</tr></thead><tbody>{"".join(filas_html)}</tbody></table>',
                unsafe_allow_html=True,
            )
        else:
            st.info("No hay datos suficientes para armar la matriz.")
        st.markdown("</div>", unsafe_allow_html=True)

with tab_datos:
    st.markdown(
        '<div class="section-card">'
        '<div class="section-title">Detalle de registros</div>'
        '<div class="section-sub">Registros filtrados según permisos de tu perfil</div>',
        unsafe_allow_html=True,
    )

    if not es_admin and cols_enmascaradas:
        st.caption(
            f"🛡️ Privacidad activa: nombres de cliente visibles; columnas enmascaradas ({', '.join(cols_enmascaradas)})."
        )

    solo_dup = False
    if es_admin and posibles_duplicados > 0:
        solo_dup = st.checkbox(
            f"Mostrar solo posibles duplicados ({posibles_duplicados})",
            value=False,
        )

    tabla_mostrar = tabla_visible[duplicados_mask] if solo_dup else tabla_visible
    st.dataframe(tabla_mostrar, use_container_width=True, hide_index=True)

    if es_admin:
        if not tabla_limpia.empty:
            partes_nombre = []
            if libros_sel:
                partes_nombre.append("_".join([x.lower() for x in libros_sel]))
            if grados_sel:
                partes_nombre.append("g_" + "_".join([x.lower() for x in grados_sel]))
            if letras_sel:
                partes_nombre.append("l_" + "_".join([x.lower() for x in letras_sel]))
            etiqueta_archivo = "_".join(partes_nombre) if partes_nombre else "todos"
            sello_tiempo = datetime.now().strftime("%Y%m%d_%H%M")

            d1, d2 = st.columns(2)
            csv_bytes = tabla_limpia.to_csv(index=False).encode("utf-8-sig")
            d1.download_button(
                label="⬇️ Descargar informe en CSV",
                data=csv_bytes,
                file_name=f"informe_{etiqueta_archivo}_{sello_tiempo}.csv",
                mime="text/csv",
                use_container_width=True,
            )

            excel_bytes = generar_excel(
                tabla_limpia,
                resumen_libros[["Libro", "Ventas", "Porcentaje (%)"]],
                resumen_fechas[["Fecha", "Ventas", "Acumulado"]],
                resumen_grado_letra[["Grado", "Letra", "Ventas", "Porcentaje (%)"]],
            )
            d2.download_button(
                label="⬇️ Descargar informe en Excel (.xlsx)",
                data=excel_bytes,
                file_name=f"informe_{etiqueta_archivo}_{sello_tiempo}.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                use_container_width=True,
            )
        else:
            st.caption("No hay registros para exportar con los filtros actuales.")
    else:
        st.info(
            "🔒 Tu perfil de **Lector** permite ver los nombres de clientes y consultar los reportes, pero la descarga de archivos está reservada para **Administrador**."
        )
    st.markdown("</div>", unsafe_allow_html=True)
