import streamlit as st
from supabase import create_client, Client
import pandas as pd
from datetime import datetime
import pytz
import time

# --- CONFIGURACIÓN INICIAL COMPACTA ---
st.set_page_config(page_title="Ayuda Penco", layout="wide", page_icon="🇨🇱")
chile_time = pytz.timezone('America/Santiago')

# Estilos CSS
st.markdown("""
    <style>
        .block-container {padding-top: 3rem; padding-bottom: 0rem;}
        h1 {font-size: 1.5rem !important;}
        h3 {font-size: 1.2rem !important; margin-bottom: 0px;}
        .stAlert {padding: 0.5rem !important;}
        div[data-testid="stMetricValue"] {font-size: 1.2rem !important;}
    </style>
""", unsafe_allow_html=True)

# --- VALIDADOR DE RUT (MÓDULO 11) ---
def validar_rut_chileno(rut_limpio):
    # Recibe RUT limpio (sin puntos ni guion), ej: "12345678K"
    try:
        if len(rut_limpio) < 2: return False
        cuerpo = rut_limpio[:-1]
        dv = rut_limpio[-1].upper()
        
        # Validar que el cuerpo sean solo números
        if not cuerpo.isdigit(): return False
        
        # Algoritmo Módulo 11
        suma = 0
        multiplo = 2
        for c in reversed(cuerpo):
            suma += int(c) * multiplo
            multiplo += 1
            if multiplo == 8: multiplo = 2
            
        res = 11 - (suma % 11)
        dvr = 'K' if res == 10 else '0' if res == 11 else str(res)
        
        return dv == dvr
    except:
        return False

# --- GESTIÓN DE SESIÓN (LOGIN) ---
if 'rol' not in st.session_state:
    st.session_state['rol'] = None
if 'datos_usuario' not in st.session_state:
    st.session_state['datos_usuario'] = {}

def login_funcionario(nombre, centro, password):
    # CONTRASEÑA DE FUNCIONARIOS
    if password == "penco2026": 
        st.session_state['rol'] = 'funcionario'
        st.session_state['datos_usuario'] = {'nombre': nombre, 'centro': centro}
        st.rerun()
    else:
        st.error("Contraseña incorrecta")

def login_visita():
    st.session_state['rol'] = 'visita'
    st.session_state['datos_usuario'] = {'nombre': 'Visitante', 'centro': 'Solo Lectura'}
    st.rerun()

def logout():
    st.session_state['rol'] = None
    st.session_state['datos_usuario'] = {}
    st.rerun()

# --- PANTALLA DE LOGIN (SI NO ESTÁ LOGUEADO) ---
if st.session_state['rol'] is None:
    st.title("🔐 Acceso al Sistema de Ayuda - Penco")
    
    tab1, tab2 = st.tabs(["👤 SOY FUNCIONARIO", "👀 SOY VISITA"])
    
    with tab1:
        st.write("Ingrese sus credenciales para gestionar entregas.")
        with st.form("login_form"):
            nombre_func = st.text_input("Su Nombre y Apellido")
            # Lista estandarizada de centros
            centro_func = st.selectbox("Centro de Acopio", [
                "Liceo Pencopolitano", 
                "Gimnasio Municipal Penco",
                "Gimnasio Municipal Lirquen",
                "Escuela Italia",
                "Escuela Isla de Pascua", 
                "Escuela Penco", 
                "Bomberos Lirquén",
                "Sede Social Lirquén",
                "Otro"
            ])
            pass_func = st.text_input("Contraseña", type="password")
            
            if st.form_submit_button("INGRESAR AL SISTEMA", type="primary"):
                if nombre_func and pass_func:
                    login_funcionario(nombre_func, centro_func, pass_func)
                else:
                    st.warning("Debe ingresar nombre y contraseña")
    
    with tab2:
        st.info("El modo visita permite consultar beneficiarios y ayudas entregadas, pero NO permite realizar registros.")
        if st.button("INGRESAR COMO VISITA"):
            login_visita()
            
    st.stop() # DETIENE EL CÓDIGO AQUÍ SI NO HAY LOGIN

# ==============================================================================
# A PARTIR DE AQUÍ CORRE EL SISTEMA PRINCIPAL (SOLO SI YA INGRESÓ)
# ==============================================================================

# --- CONEXIÓN A BASE DE DATOS ---
@st.cache_resource
def init_connection():
    try:
        url = st.secrets["supabase"]["url"]
        key = st.secrets["supabase"]["key"]
        return create_client(url, key)
    except Exception as e:
        st.error(f"Error de conexión: Revisa el archivo secrets.toml. Detalle: {e}")
        st.stop()

supabase = init_connection()

# --- BARRA LATERAL (CONFIGURACIÓN AUTOMÁTICA) ---
with st.sidebar:
    st.header("⚙️ Configuración")
    
    # Recuperamos los datos del Login
    datos = st.session_state['datos_usuario']
    
    # Mostramos los datos (Bloqueados para que no los cambien si son funcionarios)
    disable_fields = True 
    centro_actual = st.text_input("Centro de Acopio", value=datos.get('centro'), disabled=disable_fields)
    usuario_actual = st.text_input("Funcionario Responsable", value=datos.get('nombre'), disabled=disable_fields)
    
    st.divider()
    
    # Indicador de Rol
    if st.session_state['rol'] == 'funcionario':
        st.success(f"🟢 ACTIVO: {datos.get('nombre')}")
    else:
        st.warning("🟠 MODO VISITA (Solo Lectura)")
        
    st.caption(f"🕒 Hora Sistema: {datetime.now(chile_time).strftime('%H:%M')}")
    
    st.divider()
    if st.button("Cerrar Sesión"):
        logout()

st.title("I. Municipalidad de Penco - Gestión de Ayudas")

# --- BUSCADOR COMPACTO ---
col_input, col_btn = st.columns([5, 1])
with col_input:
    rut_input_raw = st.text_input("Buscador", placeholder="Ingrese RUT aquí...", label_visibility="collapsed")
with col_btn:
    btn_buscar = st.button("BUSCAR", type="primary", use_container_width=True)

# Función de limpieza
def limpiar_rut(rut):
    return rut.replace(".", "").replace("-", "").strip().upper()

# --- LÓGICA PRINCIPAL ---
if rut_input_raw:
    rut_limpio = limpiar_rut(rut_input_raw)
    
    # --- [NUEVO] VALIDACIÓN MATEMÁTICA DEL RUT ---
    es_rut_valido = validar_rut_chileno(rut_limpio)
    
    if not es_rut_valido:
        st.error("⚠️ RUT INVÁLIDO: El dígito verificador no coincide matemáticamente. Verifique si escribió bien el número.")
    else:
        # 1. BUSCAR DATOS
        try:
            response = supabase.table("beneficiarios").select("*").eq("rut", rut_limpio).execute()
            datos_persona = response.data
        except Exception as e:
            st.error("Error de conexión.")
            st.stop()

        if len(datos_persona) > 0:
            p = datos_persona[0]
            
            # --- NUEVA VISTA COMPACTA DE DATOS ---
            with st.container(border=True):
                c1, c2, c3, c4 = st.columns([1.5, 3, 2, 1])
                c1.markdown(f"**RUT:** {p['rut']}")
                c2.markdown(f"**Nombre:** {p['nombre']}")
                c3.markdown(f"**Dirección:** {p['direccion']}")
                c4.markdown(f"**Fam:** {p['cant_familia']}")
                
                if not p['afectado']:
                    st.warning("⚠️ RUT NO FIGURA EN LISTA OFICIAL DE DAMNIFICADOS.")

            # --- VALIDACIÓN CRUZADA DE DIRECCIÓN ---
            try:
                vecinos = supabase.table("beneficiarios").select("rut, nombre").eq("direccion", p['direccion']).execute()
                lista_ruts_casa = [v['rut'] for v in vecinos.data]
                
                if lista_ruts_casa:
                    # Obtenemos entregas (incluyendo el campo 'anulado' si existe)
                    entregas_casa = supabase.table("entregas").select("*").in_("rut_beneficiario", lista_ruts_casa).execute()
                    df_casa = pd.DataFrame(entregas_casa.data)
                    
                    if not df_casa.empty:
                        # [NUEVO] Filtrar anulados para no levantar falsas alertas
                        if 'anulado' in df_casa.columns:
                            df_casa = df_casa[df_casa['anulado'] != True]

                        df_casa['fecha_entrega'] = pd.to_datetime(df_casa['fecha_entrega']).dt.tz_convert(chile_time)
                        hoy = datetime.now(chile_time).date()
                        entregas_hoy_casa = df_casa[df_casa['fecha_entrega'].dt.date == hoy]
                        
                        if not entregas_hoy_casa.empty:
                            st.error(f"🛑 ALERTA DE DIRECCIÓN: En '{p['direccion']}' ya se entregó ayuda HOY.")
                            st.dataframe(
                                entregas_hoy_casa[['rut_beneficiario', 'item', 'centro_acopio', 'fecha_entrega']],
                                hide_index=True,
                                column_config={
                                    "rut_beneficiario": "RUT que retiró",
                                    "fecha_entrega": st.column_config.DatetimeColumn("Hora", format="HH:mm")
                                }
                            )
            except Exception as e:
                pass 

        else:
            # --- REGISTRO DE NUEVO (SOLO FUNCIONARIOS) ---
            st.warning(f"RUT {rut_limpio} no encontrado.")
            
            if st.session_state['rol'] == 'funcionario':
                with st.form("form_nuevo"):
                    st.markdown("**Registrar Nueva Ficha**")
                    c1, c2 = st.columns(2)
                    new_nombre = c1.text_input("Nombre")
                    new_rut = c2.text_input("RUT", value=rut_limpio, disabled=True)
                    c3, c4, c5 = st.columns([2, 2, 1])
                    new_direccion = c3.text_input("Dirección")
                    new_sector = c4.text_input("Sector")
                    new_fam = c5.number_input("Familia", 1, 15, 1)
                    
                    if st.form_submit_button("💾 Guardar", type="primary"):
                        if new_nombre and new_direccion:
                            datos = {
                                "rut": rut_limpio, "nombre": new_nombre, 
                                "direccion": new_direccion, "sector": new_sector,
                                "cant_familia": new_fam, "afectado": True,
                                "fecha_registro": datetime.now(chile_time).isoformat()
                            }
                            supabase.table("beneficiarios").insert(datos).execute()
                            st.rerun()
            else:
                st.info("🔒 Solo los funcionarios pueden registrar nuevas personas. Contacte al encargado.")

        # --- HISTORIAL Y ENTREGA ---
        if len(datos_persona) > 0:
            
            # Cargar historial (incluyendo columna anulado)
            historial = supabase.table("entregas").select("*").eq("rut_beneficiario", rut_limpio).order("fecha_entrega", desc=True).execute()
            df = pd.DataFrame(historial.data)

            st.markdown("---")
            
            # SI ES FUNCIONARIO VE EL FORMULARIO, SI ES VISITA SOLO VE HISTORIAL
            if st.session_state['rol'] == 'funcionario':
                c_historial, c_form = st.columns([3, 2])
            else:
                c_historial = st.container() # Ocupa todo el ancho si es visita
                c_form = None

            with c_historial:
                st.write("📋 **Historial Personal**")
                
                if not df.empty:
                    # Normalizar columna anulado si no existe
                    if 'anulado' not in df.columns:
                        df['anulado'] = False
                    df['anulado'] = df['anulado'].fillna(False)

                    # [NUEVO] Lógica Visual: Marcar como (ANULADA) en el texto para transparencia
                    df.loc[df['anulado'] == True, 'item'] = df.loc[df['anulado'] == True, 'item'].astype(str) + " (🚫 ANULADA)"
                    
                    df['fecha_entrega'] = pd.to_datetime(df['fecha_entrega']).dt.tz_convert(chile_time)
                    
                    st.dataframe(
                        df[['fecha_entrega', 'item', 'cantidad', 'centro_acopio', 'usuario_responsable']],
                        use_container_width=True, hide_index=True, height=250,
                        column_config={
                            "fecha_entrega": st.column_config.DatetimeColumn("Fecha/Hora", format="DD-MM HH:mm"),
                            "item": "Ayuda",
                            "cantidad": st.column_config.NumberColumn("Cant", width="small"),
                            "centro_acopio": "Centro",
                            "usuario_responsable": "Funcionario"
                        }
                    )
                    
                    # [NUEVO] BOTÓN DE ANULACIÓN (Solo Funcionarios y solo para items activos)
                    if st.session_state['rol'] == 'funcionario':
                        # Filtramos solo las que NO están anuladas para poder anularlas
                        df_activas = df[df['anulado'] == False]
                        if not df_activas.empty:
                            with st.expander("🗑️ Gestionar / Anular Últimas Entregas"):
                                st.caption("Si hubo un error, puede anular la entrega aquí. Quedará el registro tachado.")
                                for index, row in df_activas.head(5).iterrows():
                                    col_txt, col_btn_del = st.columns([3, 1])
                                    fecha_fmt = row['fecha_entrega'].strftime("%H:%M")
                                    col_txt.text(f"{fecha_fmt} - {row['item']} ({row['cantidad']})")
                                    if col_btn_del.button("ANULAR", key=f"del_{row['id']}"):
                                        # Lógica de borrado lógico
                                        supabase.table("entregas").update({"anulado": True}).eq("id", row['id']).execute()
                                        st.toast(f"Entrega anulada correctamente.")
                                        time.sleep(1)
                                        st.rerun()

                else:
                    st.info("Sin retiros anteriores.")

            # SOLO MOSTRAMOS EL FORMULARIO DE ENTREGA A FUNCIONARIOS
            if st.session_state['rol'] == 'funcionario':
                with c_form:
                    st.write("📦 **Entregar Ayuda**")
                    with st.container(border=True):
                        items_db = supabase.table("catalogo_ayuda").select("nombre_item").execute()
                        lista = [i['nombre_item'] for i in items_db.data] + ["➕ OTRO..."]
                        
                        sel_item = st.selectbox("Item", lista, label_visibility="collapsed")
                        nuevo_txt = ""
                        if sel_item == "➕ OTRO...":
                            nuevo_txt = st.text_input("Nombre nuevo prod.")
                        
                        c_cant, c_btn = st.columns([1, 2])
                        cant = c_cant.number_input("Cant", 1, 10, 1, label_visibility="collapsed")
                        
                        if c_btn.button("CONFIRMAR ENTREGA", type="primary", use_container_width=True):
                            final_item = nuevo_txt.strip().title() if sel_item.startswith("➕") else sel_item
                            
                            if sel_item.startswith("➕") and not final_item:
                                st.error("Escriba nombre.")
                            else:
                                if sel_item.startswith("➕"):
                                    try: supabase.table("catalogo_ayuda").insert({"nombre_item": final_item}).execute()
                                    except: pass

                                datos_entrega = {
                                    "rut_beneficiario": rut_limpio,
                                    "item": final_item,
                                    "cantidad": cant,
                                    "centro_acopio": centro_actual, # Toma el dato automático del Login
                                    "usuario_responsable": usuario_actual, # Toma el dato automático del Login
                                    "fecha_entrega": datetime.now(chile_time).isoformat(),
                                    "anulado": False # Por defecto nace activa
                                }
                                supabase.table("entregas").insert(datos_entrega).execute()
                                st.toast(f"✅ Entregado: {final_item}")
                                time.sleep(1)
                                st.rerun()

# --- SECCIÓN DE ESTADÍSTICAS (SOLO ADMINISTRADORES) ---
# Solo visible si es funcionario (las visitas no ven esto)
if st.session_state['rol'] == 'funcionario':
    st.markdown("---")
    with st.expander("📊 Ver Estadísticas y Reportes (Solo Jefes)"):
        clave_admin = st.text_input("Ingrese clave de administrador", type="password")
        
        if clave_admin == "penco2026": 
            st.success("Acceso concedido")
            datos_globales = supabase.table("entregas").select("*").execute()
            df_global = pd.DataFrame(datos_globales.data)
            
            if not df_global.empty:
                # [NUEVO] Filtramos las anuladas para que no ensucien la estadística
                if 'anulado' in df_global.columns:
                    df_global = df_global[df_global['anulado'] != True]
                    
                df_global['fecha_entrega'] = pd.to_datetime(df_global['fecha_entrega']).dt.tz_convert(chile_time)
                
                st.subheader("📍 Entregas por Centro de Acopio")
                conteo_centros = df_global['centro_acopio'].value_counts()
                st.bar_chart(conteo_centros)
                
                st.subheader("🏆 Familias con mayor cantidad de retiros")
                top_familias = df_global['rut_beneficiario'].value_counts().head(10)
                st.table(top_familias.rename("Cantidad de Retiros"))
                
                st.subheader("📦 Total de Insumos Entregados (Global)")
                total_items = df_global.groupby('item')['cantidad'].sum().sort_values(ascending=False)
                st.dataframe(total_items, use_container_width=True)
                
                csv = df_global.to_csv(index=False).encode('utf-8')
                st.download_button("📥 Descargar Reporte Completo (CSV)", data=csv, file_name="reporte_entregas_penco.csv", mime="text/csv")
            else:
                st.info("Aún no hay datos de entregas para generar reportes.")
        elif clave_admin:
            st.error("Clave incorrecta")
