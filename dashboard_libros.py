from datetime import datetime, timedelta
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

URL_CSV = (
    "https://docs.google.com/spreadsheets/d/"
    "1C3TIWWyNhyB-PVZHuTcS4Vhib3onPMf-LPTa8ckrR-4/export?format=csv&gid=2003040125"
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

MAX_INTENTOS_FALLIDOS = 5
SEGUNDOS_BLOQUEO = 120


# =====================================================================
# SEGURIDAD: HASH PBKDF2, PERFILES Y CONTROL DE INTENTOS
# =====================================================================
def verificar_clave(clave_ingresada: str, valor_guardado: str) -> bool:
    """
    Verifica una contraseña contra:
    - Formato hash recomendado: pbkdf2_sha256$<iteraciones>$<salt_hex>$<hash_hex>
    - O contraseña plana de respaldo (si no empieza con pbkdf2_sha256$).
    """
    if not isinstance(valor_guardado, str) or not valor_guardado:
        return False

    if valor_guardado.startswith("pbkdf2_sha256$"):
        partes = valor_guardado.split("$")
        if len(partes) != 4:
            return False
        _, iter_str, salt_hex, hash_hex = partes
        try:
            iteraciones = int(iter_str)
            salt = bytes.fromhex(salt_hex)
            hash_esperado = bytes.fromhex(hash_hex)
        except ValueError:
            return False

        hash_calculado = hashlib.pbkdf2_hmac(
            "sha256",
            clave_ingresada.encode("utf-8"),
            salt,
            iteraciones,
        )
        return hmac.compare_digest(hash_calculado, hash_esperado)

    return hmac.compare_digest(clave_ingresada, valor_guardado)


def obtener_perfil_usuario(usuario: str) -> str:
    """Devuelve 'admin' o 'lector' según [perfiles] en st.secrets."""
    perfiles = st.secrets.get("perfiles", {})
    perfiles_norm = {
        str(k).strip().lower(): str(v).strip().lower()
        for k, v in dict(perfiles).items()
    }
    rol = perfiles_norm.get(usuario, "lector")
    return rol if rol in {"admin", "lector"} else "lector"


def verificar_acceso() -> bool:
    """Control de acceso para hasta 4 usuarios con protección contra fuerza bruta."""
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

    intentos_fallidos = int(st.session_state.get("intentos_fallidos", 0))
    bloqueado_hasta = st.session_state.get("bloqueado_hasta")
    ahora = datetime.now()

    if bloqueado_hasta and ahora < bloqueado_hasta:
        restantes = int((bloqueado_hasta - ahora).total_seconds()) + 1
        st.error(
            f"⏳ Demasiados intentos fallidos. Espera **{restantes} segundos** antes de volver a intentarlo."
        )
        return False
    elif bloqueado_hasta and ahora >= bloqueado_hasta:
        st.session_state["intentos_fallidos"] = 0
        st.session_state.pop("bloqueado_hasta", None)
        intentos_fallidos = 0

    st.markdown(
        """
        <style>
            .login-header {
                background: linear-gradient(120deg, #1E1B4B 0%, #312E81 55%, #4338CA 100%);
                color: #FFFFFF;
                padding: 1.5rem;
                border-radius: 14px;
                text-align: center;
                margin-bottom: 1.25rem;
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
                if usuario in usuarios_norm and verificar_clave(
                    clave, usuarios_norm[usuario]
                ):
                    st.session_state["autenticado"] = True
                    st.session_state["usuario_actual"] = usuario
                    st.session_state["perfil_actual"] = obtener_perfil_usuario(
                        usuario
                    )
                    st.session_state["intentos_fallidos"] = 0
                    st.session_state.pop("bloqueado_hasta", None)
                    st.session_state["hora_login"] = datetime.now().strftime(
                        "%d/%m/%Y %H:%M:%S"
                    )
                    st.rerun()
                else:
                    intentos_fallidos += 1
                    st.session_state["intentos_fallidos"] = intentos_fallidos
                    if intentos_fallidos >= MAX_INTENTOS_FALLIDOS:
                        st.session_state["bloqueado_hasta"] = datetime.now() + timedelta(
                            seconds=SEGUNDOS_BLOQUEO
                        )
                        st.error(
                            f"🚫 Límite de {MAX_INTENTOS_FALLIDOS} intentos alcanzado. Acceso pausado por {SEGUNDOS_BLOQUEO} segundos."
                        )
                    else:
                        restantes_intentos = MAX_INTENTOS_FALLIDOS - intentos_fallidos
                        st.error(
                            f"❌ Usuario o contraseña incorrectos. Intentos restantes: **{restantes_intentos}**."
                        )

    return False


if not verificar_acceso():
    st.stop()

perfil_actual = st.session_state.get("perfil_actual", "lector")
es_admin = perfil_actual == "admin"
usuario_actual = st.session_state.get("usuario_actual", "")


# =====================================================================
# ESTILOS Y UTILIDADES DE DATOS
# =====================================================================
st.markdown(
    """
    <style>
        .block-container {
            padding-top: 1.4rem;
            padding-bottom: 2.5rem;
            max-width: 1360px;
        }
        .hero-box {
            background: linear-gradient(120deg, #1E1B4B 0%, #312E81 55%, #4338CA 100%);
            color: #FFFFFF;
            padding: 1.35rem 1.7rem;
            border-radius: 14px;
            margin-bottom: 1.15rem;
            box-shadow: 0 10px 25px -12px rgba(30, 27, 75, 0.45);
        }
        .hero-box h1 {
            color: #FFFFFF !important;
            font-size: 1.7rem !important;
            font-weight: 700 !important;
            margin: 0 0 0.25rem 0 !important;
            padding: 0 !important;
        }
        .hero-box p {
            color: #E0E7FF;
            margin: 0;
            font-size: 0.93rem;
        }
        .kpi-card {
            background: #FFFFFF;
            border: 1px solid #E2E8F0;
            border-radius: 12px;
            padding: 1rem 1.2rem;
            box-shadow: 0 2px 8px rgba(15, 23, 42, 0.04);
            border-top: 4px solid #4F46E5;
        }
        .kpi-card.emerald { border-top-color: #059669; }
        .kpi-card.amber { border-top-color: #D97706; }
        .kpi-card.slate { border-top-color: #64748B; }
        .kpi-label {
            font-size: 0.78rem;
            font-weight: 600;
            text-transform: uppercase;
            letter-spacing: 0.04em;
            color: #64748B;
            margin-bottom: 0.35rem;
        }
        .kpi-value {
            font-size: 1.65rem;
            font-weight: 700;
            color: #0F172A;
            line-height: 1.15;
        }
        .kpi-sub {
            font-size: 0.82rem;
            color: #475569;
            margin-top: 0.25rem;
        }
        .section-card {
            background: #FFFFFF;
            border: 1px solid #E2E8F0;
            border-radius: 12px;
            padding: 1.1rem 1.35rem 0.85rem 1.35rem;
            box-shadow: 0 2px 8px rgba(15, 23, 42, 0.04);
            margin-bottom: 1rem;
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


def obtener_columna_libro(df: pd.DataFrame) -> str | None:
    for col in df.columns:
        if col.strip().upper() == "LIBRO":
            return col
    return "LIBRO" if "LIBRO" in df.columns else None


def extraer_libros_fila(valor: str) -> list[str]:
    """Separa múltiples libros por coma, punto y coma o barra sin crear combinaciones."""
    if pd.isna(valor):
        return ["SIN ESPECIFICAR"]
    partes = [
        re.sub(r"\s+", " ", p.strip().upper())
        for p in re.split(r"[,;/]", str(valor))
        if p.strip()
    ]
    return partes if partes else ["SIN ESPECIFICAR"]


@st.cache_data(ttl=60, show_spinner="Sincronizando con Google Sheets...")
def cargar_datos():
    df = pd.read_csv(URL_CSV, dtype=str)
    df.columns = [str(c).strip() for c in df.columns]

    col_libro = obtener_columna_libro(df)
    if col_libro:
        df["_libros_lista"] = df[col_libro].apply(extraer_libros_fila)
    else:
        df["_libros_lista"] = [["SIN ESPECIFICAR"]] * len(df)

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
    auditoria_df: pd.DataFrame,
) -> bytes:
    buffer = BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        tabla_limpia.to_excel(writer, index=False, sheet_name="Detalle")
        resumen_libros.to_excel(writer, index=False, sheet_name="Resumen_Libros")
        resumen_fechas.to_excel(writer, index=False, sheet_name="Resumen_Fechas")
        auditoria_df.to_excel(writer, index=False, sheet_name="Auditoria_Reporte")

        for nombre_hoja, frame in [
            ("Detalle", tabla_limpia),
            ("Resumen_Libros", resumen_libros),
            ("Resumen_Fechas", resumen_fechas),
            ("Auditoria_Reporte", auditoria_df),
        ]:
            ws = writer.sheets[nombre_hoja]
            for idx, col in enumerate(frame.columns, start=1):
                max_len = max(
                    [len(str(col))]
                    + [
                        len(str(v))
                        for v in frame[col].head(200).tolist()
                        if pd.notna(v)
                    ]
                )
                letra_col = ws.cell(row=1, column=idx).column_letter
                ws.column_dimensions[letra_col].width = min(max(max_len + 4, 12), 50)

    return buffer.getvalue()


# =====================================================================
# CARGA DE DATOS
# =====================================================================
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

# Inicializar estado de filtros rápidos
if "usar_fechas" not in st.session_state:
    st.session_state["usar_fechas"] = False
if "rango_fechas" not in st.session_state:
    st.session_state["rango_fechas"] = None
if "libros_sel" not in st.session_state:
    st.session_state["libros_sel"] = []
if "busqueda_rapida" not in st.session_state:
    st.session_state["busqueda_rapida"] = ""


def aplicar_preset_fecha(preset: str):
    hoy = datetime.today().date()
    fechas_validas = df["_fecha"].dropna()
    min_f = fechas_validas.min() if not fechas_validas.empty else hoy
    max_f = max(fechas_validas.max() if not fechas_validas.empty else hoy, hoy)

    if preset == "todo":
        st.session_state["usar_fechas"] = False
        st.session_state["rango_fechas"] = None
    elif preset == "hoy":
        st.session_state["usar_fechas"] = True
        st.session_state["rango_fechas"] = (hoy, hoy)
    elif preset == "7d":
        ini = max(hoy - timedelta(days=6), min_f)
        st.session_state["usar_fechas"] = True
        st.session_state["rango_fechas"] = (ini, max_f)
    elif preset == "mes":
        ini = max(hoy.replace(day=1), min_f)
        st.session_state["usar_fechas"] = True
        st.session_state["rango_fechas"] = (ini, max_f)


def limpiar_todos_filtros():
    st.session_state["usar_fechas"] = False
    st.session_state["rango_fechas"] = None
    st.session_state["libros_sel"] = []
    st.session_state["busqueda_rapida"] = ""


# =====================================================================
# BARRA LATERAL: SESIÓN, PERFIL Y FILTROS
# =====================================================================
etiqueta_perfil = "🛡️ Administrador" if es_admin else "👁️ Lector"
st.sidebar.markdown(
    f"👤 Sesión: **{usuario_actual}**  \n"
    f"Perfil: **{etiqueta_perfil}**"
)
if st.sidebar.button("🚪 Cerrar sesión", use_container_width=True):
    for k in ["autenticado", "usuario_actual", "perfil_actual", "hora_login"]:
        st.session_state.pop(k, None)
    st.rerun()

st.sidebar.markdown("---")
st.sidebar.markdown("### 🎛️ Filtros de Reporte")
if "ultima_sync" in st.session_state:
    st.sidebar.caption(f"🟢 Sincronizado: {st.session_state['ultima_sync']}")

c_ref, c_lim = st.sidebar.columns(2)
if c_ref.button("🔄 Actualizar", use_container_width=True):
    st.cache_data.clear()
    st.rerun()
if c_lim.button("🧹 Limpiar", use_container_width=True):
    limpiar_todos_filtros()
    st.rerun()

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
    default=[x for x in st.session_state["libros_sel"] if x in opciones_libros],
    placeholder="Todos los libros",
)
st.session_state["libros_sel"] = libros_sel

st.sidebar.markdown("**Atajos de fecha**")
p1, p2, p3, p4 = st.sidebar.columns(4)
if p1.button("Todo", use_container_width=True):
    aplicar_preset_fecha("todo")
    st.rerun()
if p2.button("Hoy", use_container_width=True):
    aplicar_preset_fecha("hoy")
    st.rerun()
if p3.button("7d", use_container_width=True):
    aplicar_preset_fecha("7d")
    st.rerun()
if p4.button("Mes", use_container_width=True):
    aplicar_preset_fecha("mes")
    st.rerun()

usar_fechas = st.sidebar.checkbox(
    "Filtrar por rango de fechas",
    value=st.session_state["usar_fechas"],
)
st.session_state["usar_fechas"] = usar_fechas

fecha_ini = None
fecha_fin = None

if usar_fechas:
    fechas_validas = df["_fecha"].dropna()
    hoy = datetime.today().date()
    min_f = fechas_validas.min() if not fechas_validas.empty else hoy
    max_f = max(fechas_validas.max() if not fechas_validas.empty else hoy, hoy)

    rango_actual = st.session_state.get("rango_fechas")
    if (
        isinstance(rango_actual, tuple)
        and len(rango_actual) == 2
        and rango_actual[0] is not None
        and rango_actual[1] is not None
    ):
        ini_def = max(min(rango_actual[0], max_f), min_f)
        fin_def = max(min(rango_actual[1], max_f), min_f)
        if ini_def > fin_def:
            ini_def = fin_def
        valor_rango = (ini_def, fin_def)
    else:
        valor_rango = (min_f, max_f)

    rango = st.sidebar.date_input(
        "Rango de fechas",
        value=valor_rango,
        min_value=min_f,
        max_value=max_f,
    )
    if isinstance(rango, tuple) and len(rango) == 2:
        fecha_ini, fecha_fin = rango
        st.session_state["rango_fechas"] = (fecha_ini, fecha_fin)
    elif isinstance(rango, tuple) and len(rango) == 1:
        fecha_ini = fecha_fin = rango[0]
        st.session_state["rango_fechas"] = (fecha_ini, fecha_fin)

busqueda = (
    st.sidebar.text_input(
        "Búsqueda rápida",
        value=st.session_state["busqueda_rapida"],
        placeholder="Nombre, correo, teléfono...",
    )
    .strip()
    .lower()
)
st.session_state["busqueda_rapida"] = busqueda


# =====================================================================
# APLICAR FILTROS Y CÁLCULO EXACTO DE UNIDADES
# =====================================================================
mascara = pd.Series([True] * len(df), index=df.index)
if libros_sel:
    mascara &= df["_libros_lista"].apply(
        lambda lista: any(lib in libros_sel for lib in lista)
    )
if usar_fechas and fecha_ini and fecha_fin:
    mascara &= (
        df["_fecha"].notna()
        & (df["_fecha"] >= fecha_ini)
        & (df["_fecha"] <= fecha_fin)
    )

df_filtrado = df[mascara].copy()
tabla_limpia = df_filtrado.drop(columns=["_libros_lista", "_fecha"], errors="ignore")

if busqueda:
    coincide_texto = tabla_limpia.apply(
        lambda fila: any(busqueda in str(val).lower() for val in fila if pd.notna(val)),
        axis=1,
    )
    df_filtrado = df_filtrado[coincide_texto].copy()
    tabla_limpia = tabla_limpia[coincide_texto].copy()

# Si hay libros seleccionados en el filtro, contamos solo esos libros dentro de las filas filtradas;
# si no hay filtro de libros, contamos cada libro individual de todas las filas filtradas.
if libros_sel:
    libros_a_contar = [
        lib
        for lista in df_filtrado["_libros_lista"]
        for lib in lista
        if lib in libros_sel
    ]
else:
    libros_a_contar = [
        lib for lista in df_filtrado["_libros_lista"] for lib in lista
    ]

serie_libros_individuales = pd.Series(libros_a_contar, dtype="str")

total_unidades_libros = len(serie_libros_individuales)
cant_history = int((serie_libros_individuales == "HISTORY").sum())
cant_biology = int((serie_libros_individuales == "BIOLOGY").sum())
cant_otros = int(
    serie_libros_individuales[
        ~serie_libros_individuales.isin(["HISTORY", "BIOLOGY"])
    ].count()
)

pct_h = (
    f"{cant_history / total_unidades_libros * 100:.1f}% de unidades"
    if total_unidades_libros > 0
    else "0.0% de unidades"
)
pct_b = (
    f"{cant_biology / total_unidades_libros * 100:.1f}% de unidades"
    if total_unidades_libros > 0
    else "0.0% de unidades"
)
pct_o = (
    f"{cant_otros / total_unidades_libros * 100:.1f}% de unidades"
    if total_unidades_libros > 0
    else "0.0% de unidades"
)


# =====================================================================
# ENCABEZADO Y KPIs
# =====================================================================
st.markdown(
    f"""
    <div class="hero-box">
        <h1>📖 Panel de Ventas · Libros</h1>
        <p>Reportes en tiempo real desde Google Sheets · Usuario: <b>{usuario_actual}</b> ({etiqueta_perfil})</p>
    </div>
    """,
    unsafe_allow_html=True,
)

k1, k2, k3, k4 = st.columns(4)
with k1:
    st.markdown(
        f'<div class="kpi-card"><div class="kpi-label">Total Libros</div><div class="kpi-value">{total_unidades_libros}</div><div class="kpi-sub">{len(df_filtrado)} filas coincidentes</div></div>',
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
        f'<div class="kpi-card slate"><div class="kpi-label">Otros / Sin dato</div><div class="kpi-value">{cant_otros}</div><div class="kpi-sub">{pct_o}</div></div>',
        unsafe_allow_html=True,
    )

st.markdown("<br>", unsafe_allow_html=True)


# =====================================================================
# RESÚMENES Y TENDENCIA DESGLOSADA
# =====================================================================
resumen_libros = (
    serie_libros_individuales.value_counts()
    .rename_axis("Libro")
    .reset_index(name="Ventas")
)
if not resumen_libros.empty and total_unidades_libros > 0:
    resumen_libros["Porcentaje (%)"] = (
        resumen_libros["Ventas"] / total_unidades_libros * 100
    ).round(1)
    resumen_libros["Etiqueta"] = resumen_libros.apply(
        lambda r: f"{int(r['Ventas'])} ({r['Porcentaje (%)']}%)", axis=1
    )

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
else:
    resumen_fechas = pd.DataFrame(
        columns=["Fecha", "Ventas", "Acumulado", "Fecha_Etiqueta"]
    )

# Desglose diario por libro individual
filas_desglose = []
for _, fila in df_filtrado.iterrows():
    f_val = fila["_fecha"]
    if pd.isna(f_val) or f_val is None:
        continue
    for lib in fila["_libros_lista"]:
        if libros_sel and lib not in libros_sel:
            continue
        filas_desglose.append({"Fecha": f_val, "Libro": lib})

if filas_desglose:
    df_desglose = pd.DataFrame(filas_desglose)
    pivote_libros = (
        df_desglose.groupby(["Fecha", "Libro"])
        .size()
        .unstack(fill_value=0)
        .sort_index()
    )
    pivote_libros["Fecha_Etiqueta"] = pivote_libros.index.map(formatear_fecha_es)
else:
    pivote_libros = pd.DataFrame()


# =====================================================================
# PESTAÑAS DE VISUALIZACIÓN Y EXPORTACIÓN
# =====================================================================
tab_graficos, tab_tendencia, tab_datos = st.tabs(
    ["📊 Gráficos y Resumen", "📈 Desglose por Libro", "📋 Registros y Exportación"]
)

with tab_graficos:
    g1, g2 = st.columns([1.05, 1.25])

    with g1:
        st.markdown('<div class="section-card">', unsafe_allow_html=True)
        st.markdown("**Ventas por Libro (Unidades Individuales)**")
        if not resumen_libros.empty:
            orden_libros = resumen_libros.sort_values("Ventas", ascending=True)
            color_map = {
                "HISTORY": "#059669",
                "BIOLOGY": "#D97706",
                "SIN ESPECIFICAR": "#64748B",
            }
            colores_barras = [
                color_map.get(lib, "#4F46E5") for lib in orden_libros["Libro"]
            ]

            fig_libros = go.Figure(
                go.Bar(
                    x=orden_libros["Ventas"],
                    y=orden_libros["Libro"],
                    orientation="h",
                    text=orden_libros["Etiqueta"],
                    textposition="outside",
                    cliponaxis=False,
                    marker=dict(color=colores_barras, cornerradius=6),
                )
            )
            max_x = max(int(orden_libros["Ventas"].max()) + 1, 2)
            fig_libros.update_layout(
                height=250,
                margin=dict(l=10, r=75, t=14, b=10),
                paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor="rgba(0,0,0,0)",
                xaxis=dict(
                    range=[0, max_x],
                    dtick=1 if max_x <= 10 else None,
                    gridcolor="#E2E8F0",
                    zeroline=False,
                    title="",
                ),
                yaxis=dict(title="", tickfont=dict(size=12, color="#0F172A")),
            )
            st.plotly_chart(
                fig_libros,
                use_container_width=True,
                config={"displayModeBar": False},
            )
            st.dataframe(
                resumen_libros[["Libro", "Ventas", "Porcentaje (%)"]],
                use_container_width=True,
                hide_index=True,
            )
        else:
            st.info("No hay datos para mostrar con los filtros actuales.")
        st.markdown("</div>", unsafe_allow_html=True)

    with g2:
        st.markdown('<div class="section-card">', unsafe_allow_html=True)
        st.markdown("**Evolución Diaria y Acumulada**")
        if not resumen_fechas.empty:
            fig_fechas = go.Figure()

            fig_fechas.add_trace(
                go.Scatter(
                    x=resumen_fechas["Fecha_Etiqueta"],
                    y=resumen_fechas["Acumulado"],
                    name="Acumulado",
                    mode="lines+markers+text",
                    text=resumen_fechas["Acumulado"].astype(str),
                    textposition="top center",
                    fill="tozeroy",
                    fillcolor="rgba(79, 70, 229, 0.12)",
                    line=dict(color="#4F46E5", width=3, shape="spline"),
                    marker=dict(
                        size=10, color="#4F46E5", line=dict(color="#FFFFFF", width=2)
                    ),
                )
            )

            fig_fechas.add_trace(
                go.Bar(
                    x=resumen_fechas["Fecha_Etiqueta"],
                    y=resumen_fechas["Ventas"],
                    name="Registros del día",
                    text=resumen_fechas["Ventas"].astype(str),
                    textposition="inside",
                    insidetextanchor="middle",
                    textfont=dict(color="#FFFFFF", size=11),
                    marker=dict(color="#059669", cornerradius=5),
                    width=0.28 if len(resumen_fechas) == 1 else 0.42,
                )
            )

            max_f = max(int(resumen_fechas["Acumulado"].max()) + 1, 2)
            fig_fechas.update_layout(
                height=365,
                margin=dict(l=10, r=10, t=32, b=10),
                paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor="rgba(0,0,0,0)",
                barmode="overlay",
                legend=dict(
                    orientation="h",
                    yanchor="bottom",
                    y=1.02,
                    xanchor="right",
                    x=1,
                ),
                yaxis=dict(
                    range=[0, max_f],
                    dtick=1 if max_f <= 10 else None,
                    gridcolor="#E2E8F0",
                    zeroline=False,
                ),
                xaxis=dict(
                    title="",
                    type="category",
                    tickfont=dict(size=12, color="#0F172A"),
                ),
            )
            st.plotly_chart(
                fig_fechas,
                use_container_width=True,
                config={"displayModeBar": False},
            )
        else:
            st.info("No hay fechas válidas para graficar en este rango.")
        st.markdown("</div>", unsafe_allow_html=True)

with tab_tendencia:
    st.markdown('<div class="section-card">', unsafe_allow_html=True)
    st.markdown("**Unidades Vendidas por Fecha y Libro Individual**")
    if not pivote_libros.empty:
        cols_libros = [c for c in pivote_libros.columns if c != "Fecha_Etiqueta"]
        color_map = {
            "HISTORY": "#059669",
            "BIOLOGY": "#D97706",
            "SIN ESPECIFICAR": "#64748B",
        }
        fig_desglose = go.Figure()
        for col_lib in cols_libros:
            fig_desglose.add_trace(
                go.Bar(
                    x=pivote_libros["Fecha_Etiqueta"],
                    y=pivote_libros[col_lib],
                    name=col_lib,
                    text=pivote_libros[col_lib].astype(str),
                    textposition="auto",
                    marker=dict(
                        color=color_map.get(col_lib, "#4F46E5"), cornerradius=5
                    ),
                )
            )
        fig_desglose.update_layout(
            barmode="group",
            height=340,
            margin=dict(l=10, r=10, t=30, b=10),
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            xaxis=dict(title="", type="category"),
            yaxis=dict(title="Unidades", gridcolor="#E2E8F0", zeroline=False),
        )
        st.plotly_chart(
            fig_desglose,
            use_container_width=True,
            config={"displayModeBar": False},
        )
        st.dataframe(
            pivote_libros.set_index("Fecha_Etiqueta").reset_index().rename(
                columns={"Fecha_Etiqueta": "Fecha"}
            ),
            use_container_width=True,
            hide_index=True,
        )
    else:
        st.info("No hay datos con fecha para mostrar el desglose por libro.")
    st.markdown("</div>", unsafe_allow_html=True)

with tab_datos:
    st.markdown('<div class="section-card">', unsafe_allow_html=True)
    st.markdown("**Detalle de registros**")
    st.dataframe(tabla_limpia, use_container_width=True, hide_index=True)

    if es_admin:
        if not tabla_limpia.empty:
            etiqueta_archivo = (
                "_".join([x.lower() for x in libros_sel]) if libros_sel else "todos"
            )
            sello_tiempo = datetime.now().strftime("%Y%m%d_%H%M")
            rango_texto = (
                f"{fecha_ini} a {fecha_fin}"
                if (usar_fechas and fecha_ini and fecha_fin)
                else "Todo el historial"
            )
            auditoria_df = pd.DataFrame(
                [
                    {
                        "Generado_En": datetime.now().strftime("%d/%m/%Y %H:%M:%S"),
                        "Usuario": usuario_actual,
                        "Perfil": perfil_actual,
                        "Filtro_Libros": ", ".join(libros_sel) if libros_sel else "Todos",
                        "Filtro_Fechas": rango_texto,
                        "Busqueda": busqueda if busqueda else "Ninguna",
                        "Total_Unidades_Libros": total_unidades_libros,
                        "Filas_Exportadas": len(tabla_limpia),
                    }
                ]
            )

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
                auditoria_df,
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
            "🔒 Tu perfil de **Lector** permite consultar los datos, pero la descarga de reportes está reservada para **Administrador**."
        )
    st.markdown("</div>", unsafe_allow_html=True)
