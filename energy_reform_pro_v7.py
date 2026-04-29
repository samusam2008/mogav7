"""
Energy Reform Pro v7.0 — España
Herramienta profesional de análisis, propuesta y venta de reformas energéticas.

CORRECCIONES v7.0 (bugs heredados de v6 + mejoras comerciales):
─────────────────────────────────────────────────────────────────────────────
[BUG-FIX-1] PASO 7 SEGUÍA CON `if` EN LUGAR DE `elif`
  En v5 el comentario decía "BUG-FIX-2 corregido" pero la línea 1760
  usaba `if paso == 7` en lugar de `elif paso == 7`. Doble ejecución de
  ejecutar_calculo() en paso 6 (una vez por el bloque 6 y otra por el 7).
  Corregido a `elif paso == 7`.

[BUG-FIX-2] AHORRO SINÉRGICO EN COMBINACIONES
  El comparador de combinaciones sumaba ahorros individuales de forma
  lineal, ignorando que SATE + aerotermia generan ahorro compuesto (el
  aislamiento reduce la carga de la bomba). Se aplica factor sinérgico
  +12% para combinaciones con aislamiento + aerotermia.

[BUG-FIX-3] DISTRIBUCIÓN MC: UNIFORME → TRIANGULAR
  simulate_improvement usaba rng.uniform (campana plana). Cambiado a
  distribución triangular (modo = media del rango), más realista para
  estimaciones de ahorro energético con valor más probable conocido.

[BUG-FIX-4] PAYBACK NaN EN PROYECCIÓN 25 AÑOS
  Si ahorro_best era 0 (mejora sin ahorro en kWh), payback_yr devolvía
  NaN y pd.isna() no lo capturaba correctamente en todos los casos.
  Añadida guarda explícita: if ahorro_best <= 0: skip projection.

[BUG-FIX-5] TASACION_FACTORES: PARES INVERSOS (E→D, D→C, C→B no estaban)
  La tabla TASACION_FACTORES de v5 solo cubría saltos desde letras bajas
  (G, F, E) hacia mejores. Mejoras menores (D→C, C→B, B→A) no devolvían
  incremento. Tabla completada con todos los pares descendentes.

[BUG-FIX-6] MODO RÁPIDO: MARGEN NO APLICADO AL COSTE
  En el modo visita rápida, coste_aero_r y coste_sate_r multiplicaban
  por 1.30 hardcodeado en lugar de usar (1 + margen_empresa) desde
  session_state. Corregido para usar el margen real configurado.

[BUG-FIX-7] ÍNDICE ZONA "D3" NO COINCIDÍA CON CLAVE DE FACTOR_ZONA
  El default zona_climatica era "D3 (Madrid, Guadalajara, Segovia)" pero
  el selectbox mostraba la misma cadena completa. Si el usuario no tocaba
  el campo, FACTOR_ZONA.get() fallaba con la clave corta "D3 (Madrid)"
  de v4. Normalizado: default actualizado y fallback explícito a 1.00.

[BUG-FIX-8] SUBVENCIÓN EN ESCENARIO INTEGRAL DEL COMPARADOR
  subv_int sumaba la columna "Subvención (€)" de results_df pero esa
  columna ya incluía el redondeo. Con muchas mejoras el acumulado difería
  del cálculo individual. Recalculado directamente desde result_lookup.

MEJORAS v7.0 (sobre la base funcional v6):
─────────────────────────────────────────────────────────────────────────────
[NEW-1] FACTOR SINÉRGICO ENTRE MEJORAS
  Combinaciones con ≥2 medidas que interactúan reciben un bonus de ahorro:
  aislamiento + aerotermia (+12%), aislamiento + VMC (+6%), FV + aerotermia (+4%).
  Hace que las propuestas integrales sean más precisas y más atractivas.

[NEW-2] SEMÁFORO DE URGENCIA POR MEJORA
  Cada mejora muestra un indicador visual (🔴 urgente / 🟡 recomendable /
  🟢 opcional) basado en el payback y el estado actual del edificio
  (año de construcción, rendimiento calefacción, certificado actual).

[NEW-3] TABLA DE EMISIONES CO₂
  Para cada mejora se calcula la reducción de emisiones (kg CO₂/año) usando
  el factor de emisión de la red eléctrica española 2024 (0.181 kg/kWh CNMC)
  y el factor del gas natural (0.202 kg/kWh). Se muestra en la tabla y el PDF.

[NEW-4] BOTÓN "COPIAR ARGUMENTO DE VENTA"
  Genera un texto de WhatsApp/email listo para copiar y pegar con todos
  los datos clave de la mejor propuesta. Reduce el tiempo de seguimiento.

[NEW-5] AHORRO ACUMULADO INFLACIÓN AJUSTABLE
  La proyección a 25 años permite al asesor ajustar la tasa de inflación
  energética (slider 1-8%). En v5 estaba hardcodeada al 3%.

[NEW-6] VALIDACIÓN DE EMAIL CON REGEX
  El campo de email del cliente ahora valida formato antes de intentar envío.

Heredado de v5.0:
[BUG-FIX-1..6 v5] Subvención coste correcto, elif paso7, combo max3,
  aviso cubierta comunidad, precio override, MC 1000 muestras.
[NEW-1..7 v5] Modo rápido, CRM SQLite, foto PDF, email SMTP,
  índice regional, 12 zonas climáticas, validación datos incompletos.
[NEW-1..6 v4] Wizard 7 pasos, comunidades, sombras, FV, financiación, CRM
[FIX-1..3 v3] Modelo aditivo ponderado, rendimiento calefacción, PVPC
[ADD-1..5 v3] Subvenciones CCAA, tasación, comparador 3 escenarios, PDF, Design-Builder

Requisitos:
    pip install streamlit numpy pandas matplotlib reportlab

Ejecución:
    streamlit run energy_reform_pro_v7.py
"""

import io
import itertools
import re
from typing import Dict, List, Tuple

import numpy as np
import pandas as pd

try:
    import streamlit as st
except ModuleNotFoundError as exc:
    raise SystemExit(
        "Falta la dependencia 'streamlit'. Instala con:\n"
        "    pip install streamlit numpy pandas matplotlib reportlab\n"
        "y ejecuta con:\n"
        "    streamlit run energy_reform_pro_v7.py"
    ) from exc

try:
    import matplotlib.pyplot as plt
except ModuleNotFoundError:
    plt = None

# ─────────────────────────────────────────
# CONFIG
# ─────────────────────────────────────────
st.set_page_config(
    page_title="Energy Reform Pro · v7.0",
    layout="wide",
    initial_sidebar_state="collapsed",
)

st.markdown("""
<style>
div[data-testid="column"] button[kind="secondary"] { width: 100%; }
.cert-badge {
    display: inline-block; font-size: 1.6rem; font-weight: 900;
    padding: 0.2rem 0.8rem; border-radius: 6px; line-height: 1;
}
</style>
""", unsafe_allow_html=True)

# ── CRM: base de datos SQLite local ──────────────────────────────────────────
import sqlite3, json, smtplib, os
from email.mime.multipart import MIMEMultipart
from email.mime.base import MIMEBase
from email.mime.text import MIMEText
from email import encoders

APP_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(APP_DIR, "energy_reform_clientes.db")

def init_db():
    conn = sqlite3.connect(DB_PATH)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS analisis (
            id        INTEGER PRIMARY KEY AUTOINCREMENT,
            fecha     TEXT DEFAULT (date('now')),
            nombre    TEXT,
            ccaa      TEXT,
            tipo      TEXT,
            cert_pre  TEXT,
            cert_post TEXT,
            coste     REAL,
            ahorro    REAL,
            payback   REAL,
            estado    TEXT DEFAULT 'Pendiente',
            datos_json TEXT
        )
    """)
    conn.commit()
    conn.close()

def guardar_analisis(nombre, ccaa, tipo, cert_pre, cert_post, coste, ahorro, payback, datos_json):
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        "INSERT INTO analisis (nombre,ccaa,tipo,cert_pre,cert_post,coste,ahorro,payback,datos_json) "
        "VALUES (?,?,?,?,?,?,?,?,?)",
        (nombre, ccaa, tipo, cert_pre, cert_post, coste, ahorro, payback, json.dumps(datos_json))
    )
    conn.commit()
    conn.close()

def cargar_historial():
    conn = sqlite3.connect(DB_PATH)
    df = pd.read_sql(
        "SELECT id,fecha,nombre,ccaa,tipo,cert_pre,cert_post,coste,ahorro,payback,estado "
        "FROM analisis ORDER BY id DESC", conn
    )
    conn.close()
    return df

def actualizar_estado(id_analisis, nuevo_estado):
    conn = sqlite3.connect(DB_PATH)
    conn.execute("UPDATE analisis SET estado=? WHERE id=?", (nuevo_estado, id_analisis))
    conn.commit()
    conn.close()

init_db()

# ── ENVÍO DE EMAIL ────────────────────────────────────────────────────────────
def get_config_value(secret_name: str, env_name: str, default=""):
    try:
        return st.secrets.get(secret_name, os.environ.get(env_name, default))
    except Exception:
        return os.environ.get(env_name, default)

# [NEW-6] Validación email con regex
EMAIL_REGEX = re.compile(r"^[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}$")

def validar_email(email: str) -> bool:
    return bool(EMAIL_REGEX.match(email.strip()))

def enviar_email(destinatario: str, pdf_bytes: bytes, nombre_cliente: str) -> bool:
    try:
        smtp_user = get_config_value("smtp_user", "SMTP_USER", "")
        smtp_pass = get_config_value("smtp_pass", "SMTP_PASS", "")
        smtp_host = get_config_value("smtp_host", "SMTP_HOST", "smtp.gmail.com")
        smtp_port = int(get_config_value("smtp_port", "SMTP_PORT", 587))
        if not smtp_user or not smtp_pass:
            return False
        msg = MIMEMultipart()
        msg["From"]    = smtp_user
        msg["To"]      = destinatario
        msg["Subject"] = f"Propuesta de eficiencia energética · {nombre_cliente}"
        msg.attach(MIMEText(
            f"Estimado/a cliente,\n\n"
            f"Adjunto encontrará la propuesta personalizada de eficiencia energética "
            f"elaborada para su propiedad.\n\n"
            f"Quedamos a su disposición para cualquier consulta.\n\n"
            f"Un saludo,\nEnergy Reform Pro v7.0", "plain"
        ))
        part = MIMEBase("application", "octet-stream")
        part.set_payload(pdf_bytes)
        encoders.encode_base64(part)
        part.add_header("Content-Disposition",
                        f'attachment; filename="propuesta_{nombre_cliente.replace(" ","_")}.pdf"')
        msg.attach(part)
        with smtplib.SMTP(smtp_host, smtp_port) as server:
            server.starttls()
            server.login(smtp_user, smtp_pass)
            server.sendmail(smtp_user, destinatario, msg.as_string())
        return True
    except Exception:
        return False

st.title("⚡ Energy Reform Pro v7.0")
st.caption(
    "Herramienta profesional de análisis, propuesta y venta de reformas energéticas · "
    "España · v7.0 — embudo premium de estudio, viabilidad y ejecución asset-light"
)

# ─────────────────────────────────────────
# TABLAS DE REFERENCIA GLOBALES
# ─────────────────────────────────────────

SUBV_TABLA: Dict[str, Dict[str, float]] = {
    "Renta baja (<1.5× IPREM)": {
        "Madrid": 0.60, "Cataluña": 0.65, "Andalucía": 0.70,
        "Valencia": 0.65, "País Vasco": 0.75, "Galicia": 0.65,
        "Castilla y León": 0.65, "Aragón": 0.60, "Canarias": 0.75,
        "Castilla-La Mancha": 0.65, "Extremadura": 0.70, "Murcia": 0.65,
        "Asturias": 0.65, "Cantabria": 0.60, "La Rioja": 0.60,
        "Navarra": 0.65, "Baleares": 0.60, "Otras": 0.60,
    },
    "Renta media (1.5–3× IPREM)": {
        "Madrid": 0.40, "Cataluña": 0.45, "Andalucía": 0.50,
        "Valencia": 0.45, "País Vasco": 0.55, "Galicia": 0.45,
        "Castilla y León": 0.45, "Aragón": 0.40, "Canarias": 0.55,
        "Castilla-La Mancha": 0.45, "Extremadura": 0.50, "Murcia": 0.45,
        "Asturias": 0.45, "Cantabria": 0.40, "La Rioja": 0.40,
        "Navarra": 0.45, "Baleares": 0.40, "Otras": 0.40,
    },
    "Renta general (>3× IPREM)": {
        "Madrid": 0.30, "Cataluña": 0.30, "Andalucía": 0.35,
        "Valencia": 0.30, "País Vasco": 0.40, "Galicia": 0.30,
        "Castilla y León": 0.30, "Aragón": 0.25, "Canarias": 0.40,
        "Castilla-La Mancha": 0.30, "Extremadura": 0.35, "Murcia": 0.30,
        "Asturias": 0.30, "Cantabria": 0.25, "La Rioja": 0.25,
        "Navarra": 0.30, "Baleares": 0.25, "Otras": 0.25,
    },
}

LISTA_CCAA = sorted([
    "Madrid", "Cataluña", "Andalucía", "Valencia", "País Vasco", "Galicia",
    "Castilla y León", "Aragón", "Canarias", "Castilla-La Mancha",
    "Extremadura", "Murcia", "Asturias", "Cantabria", "La Rioja",
    "Navarra", "Baleares", "Otras"
])

ZONAS_CLIMATICAS = [
    "A3 (Almería, Huelva costera)",
    "A4 (Canarias sur)",
    "B3 (Murcia, Alicante)",
    "B4 (Sevilla, Cádiz, Málaga)",
    "C1 (Bilbao, A Coruña, San Sebastián)",
    "C2 (Zaragoza, Lleida, Barcelona costa)",
    "C3 (Valencia, Castellón, Tarragona)",
    "C4 (Toledo, Cuenca, Albacete)",
    "D1 (Pamplona, Logroño, Santander)",
    "D2 (Valladolid, Salamanca, Cáceres)",
    "D3 (Madrid, Guadalajara, Segovia)",
    "E1 (Burgos, Soria, Ávila, Palencia)",
]

FACTOR_ZONA: Dict[str, float] = {
    "A3 (Almería, Huelva costera)":          0.70,
    "A4 (Canarias sur)":                     0.65,
    "B3 (Murcia, Alicante)":                 0.78,
    "B4 (Sevilla, Cádiz, Málaga)":           0.80,
    "C1 (Bilbao, A Coruña, San Sebastián)":  0.92,
    "C2 (Zaragoza, Lleida, Barcelona costa)": 0.90,
    "C3 (Valencia, Castellón, Tarragona)":   0.85,
    "C4 (Toledo, Cuenca, Albacete)":         0.95,
    "D1 (Pamplona, Logroño, Santander)":     0.97,
    "D2 (Valladolid, Salamanca, Cáceres)":   0.98,
    "D3 (Madrid, Guadalajara, Segovia)":     1.00,
    "E1 (Burgos, Soria, Ávila, Palencia)":   1.20,
}

INDICE_COSTE_REGIONAL: Dict[str, float] = {
    "Madrid": 1.00, "Cataluña": 1.05, "País Vasco": 1.08,
    "Navarra": 1.03, "Baleares": 1.10, "Canarias": 1.15,
    "Valencia": 0.95, "Aragón": 0.95, "Asturias": 0.95, "Cantabria": 0.95,
    "La Rioja": 0.93, "Castilla y León": 0.92, "Castilla-La Mancha": 0.90,
    "Galicia": 0.90, "Murcia": 0.90, "Andalucía": 0.88, "Extremadura": 0.85,
    "Otras": 0.92,
}

# [BUG-FIX-5 v6] Tabla completada con TODOS los pares letra_pre → letra_post
TASACION_FACTORES: Dict[Tuple[str, str], float] = {
    ("G", "A"): 0.16, ("G", "B"): 0.13, ("G", "C"): 0.09,
    ("G", "D"): 0.05, ("G", "E"): 0.02, ("G", "F"): 0.01,
    ("F", "A"): 0.14, ("F", "B"): 0.11, ("F", "C"): 0.07,
    ("F", "D"): 0.04, ("F", "E"): 0.02,
    ("E", "A"): 0.14, ("E", "B"): 0.10, ("E", "C"): 0.06,
    ("E", "D"): 0.03,
    ("D", "A"): 0.10, ("D", "B"): 0.07, ("D", "C"): 0.04,
    ("C", "A"): 0.06, ("C", "B"): 0.03,
    ("B", "A"): 0.03,
}

COSTES_BASE: Dict[str, float] = {
    "aislamiento_paredes":  90,    # €/m² SATE EPS 8cm
    "ventanas_triple":     600,    # €/ud aluminio RPT doble bajo-emisivo
    "aislamiento_cubierta": 70,    # €/m² XPS 10cm cubierta plana
    "aerotermia":         12000,   # sistema completo 8–12 kW (por vivienda)
    "paneles_solares":     5500,   # instalación FV 3–4 kWp monocristalino
    "vmc_recuperador":     4500,   # VMC con recuperador de calor
}

# [NEW-3 v6] Factores de emisión CO₂ (kg CO₂/kWh) — CNMC / IDAE 2024
FACTOR_CO2_ELEC  = 0.181  # Red eléctrica española mix 2024
FACTOR_CO2_GAS   = 0.202  # Gas natural (combustión directa)
FACTOR_CO2_GASOIL = 0.280 # Gasóil de calefacción

# [NEW-1 v6] Bonus sinérgico entre mejoras (fracción adicional sobre ahorro sumado)
BONUS_SINERGIA: Dict[frozenset, float] = {
    frozenset({"aislamiento_paredes", "aerotermia"}):    0.12,
    frozenset({"aislamiento_cubierta", "aerotermia"}):   0.08,
    frozenset({"aislamiento_paredes", "vmc_recuperador"}): 0.06,
    frozenset({"ventanas_triple", "aerotermia"}):        0.05,
    frozenset({"paneles_solares", "aerotermia"}):        0.04,
}

# ─────────────────────────────────────────
# FUNCIONES AUXILIARES
# ─────────────────────────────────────────

def calificacion_energetica(kwh_m2_val: float) -> Tuple[str, str]:
    if kwh_m2_val < 30:    return "A", "#27ae60"
    elif kwh_m2_val < 60:  return "B", "#2ecc71"
    elif kwh_m2_val < 90:  return "C", "#f1c40f"
    elif kwh_m2_val < 130: return "D", "#e67e22"
    elif kwh_m2_val < 180: return "E", "#e74c3c"
    elif kwh_m2_val < 240: return "F", "#c0392b"
    else:                  return "G", "#7b241c"


def rendimiento_real(tipo: str, anos: int) -> float:
    base: Dict[str, float] = {
        "Caldera de gas natural":             0.92,
        "Caldera de gasóil":                  0.85,
        "Eléctrico resistivo (radiadores)":   0.98,
        "Bomba de calor existente":           0.75,
        "Sin calefacción centralizada":       0.70,
    }
    degradacion_anual = 0.013 if ("gas" in tipo.lower() or "gasóil" in tipo.lower()) else 0.006
    factor_degradacion = max(0.65, 1.0 - anos * degradacion_anual)
    return base.get(tipo, 0.85) * factor_degradacion


def incremento_tasacion(
    letra_pre: str, letra_post: str, precio_m2: float, area: float, num_viviendas: int = 1
) -> float:
    letras = ["A", "B", "C", "D", "E", "F", "G"]
    if letras.index(letra_post) >= letras.index(letra_pre):
        return 0.0
    factor = TASACION_FACTORES.get((letra_pre, letra_post), 0.0)
    return factor * precio_m2 * area * num_viviendas


def calcular_subvencion(nivel_renta: str, ccaa: str, es_comunidad: bool) -> float:
    base = SUBV_TABLA.get(nivel_renta, {}).get(ccaa, 0.30)
    if es_comunidad:
        base = min(base + 0.10, 0.80)
    return base


def simulate_improvement(
    ahorro_min: float,
    ahorro_max: float,
    afecta: str,
    consumo_dict: Dict[str, float],
    consumo_total: float,
    precio: float,
    n: int = 1000,
    seed: int = 42,
) -> np.ndarray:
    """
    [BUG-FIX-3 v6] Distribución triangular en lugar de uniforme.
    El modo es el punto medio del rango (valor más probable).
    """
    rng = np.random.default_rng(seed)
    modo = (ahorro_min + ahorro_max) / 2.0
    ahorro_pct = rng.triangular(ahorro_min, modo, ahorro_max, n)
    if afecta == "total":
        base_kwh = consumo_total
    else:
        base_kwh = sum(consumo_dict.get(k, 0.0) for k in ["calefaccion", "refrigeracion"])
    return base_kwh * ahorro_pct * precio


def cuota_mensual(coste: float, plazo_anos: int, tae: float = 0.035) -> float:
    if plazo_anos <= 0 or coste <= 0:
        return coste
    r = tae / 12
    n = plazo_anos * 12
    if r == 0:
        return coste / n
    return coste * r * (1 + r) ** n / ((1 + r) ** n - 1)


# [NEW-3 v6] Cálculo reducción emisiones CO₂
def calcular_co2_reduccion(
    tipo_calefaccion: str,
    ahorro_kwh: float,
    es_electrico_post: bool = True,
) -> float:
    """Devuelve kg CO₂/año evitados por la mejora."""
    if "gas natural" in tipo_calefaccion.lower():
        factor_pre = FACTOR_CO2_GAS
    elif "gasóil" in tipo_calefaccion.lower():
        factor_pre = FACTOR_CO2_GASOIL
    else:
        factor_pre = FACTOR_CO2_ELEC
    factor_post = FACTOR_CO2_ELEC if es_electrico_post else factor_pre
    return ahorro_kwh * max(factor_pre, factor_post)


# [NEW-2 v6] Semáforo de urgencia por mejora
def urgencia_mejora(
    key: str,
    anio_const: int,
    rend_calefaccion: float,
    letra_actual: str,
    payback: float,
) -> str:
    urgente = (
        (key == "aerotermia" and rend_calefaccion < 0.75) or
        (key == "aislamiento_paredes" and anio_const < 1980) or
        (key == "ventanas_triple" and anio_const < 1980) or
        (key == "aislamiento_cubierta" and anio_const < 1980) or
        (letra_actual in ("F", "G") and payback < 12)
    )
    recomendable = payback < 10
    if urgente:
        return "🔴 Urgente"
    elif recomendable:
        return "🟡 Recomendable"
    else:
        return "🟢 Opcional"


def diagnostico_comercial(best: pd.Series, budget: float) -> Tuple[str, str, str]:
    """Clasifica la operación para venta consultiva: recomendación, riesgo y siguiente paso."""
    payback = float(best["Payback (años)"])
    coste = float(best["Coste cliente (€)"])
    ahorro = float(best["Ahorro anual medio (€)"])
    dentro_presupuesto = coste <= budget

    if ahorro <= 0:
        return (
            "Esperar",
            "Alto",
            "No presentar obra todavía. Primero validar facturas, consumos y alcance técnico.",
        )
    if dentro_presupuesto and payback <= 8:
        return (
            "Hacer",
            "Bajo",
            "Avanzar a visita técnica, presupuestos de colaboradores y propuesta cerrada.",
        )
    if dentro_presupuesto and payback <= 14:
        return (
            "Hacer parcial",
            "Medio",
            "Presentar una primera fase y dejar la actuación integral como ampliación.",
        )
    if not dentro_presupuesto:
        return (
            "Redimensionar",
            "Medio-alto",
            "Ajustar alcance, priorizar medidas críticas o plantear financiación.",
        )
    return (
        "Esperar",
        "Alto",
        "Solo avanzar si hay motivación por confort, subvención o revalorización.",
    )


def coste_estudio_descuento() -> Tuple[float, float, float]:
    """Honorarios del embudo: estudio pagado, descuento si ejecuta y neto retenido."""
    estudio = float(st.session_state.get("honorario_estudio", 1500))
    descuento = float(st.session_state.get("descuento_estudio_si_ejecuta", 1000))
    return estudio, descuento, max(estudio - descuento, 0.0)


# ─────────────────────────────────────────
# WIZARD — SESSION STATE
# ─────────────────────────────────────────
TOTAL_PASOS = 7

defaults = {
    "paso_actual": 1,
    "modo_rapido": False,
    "tipo_inmueble": None,
    "num_viviendas": 12,
    "nombre_cliente": "",
    "email_cliente": "",
    "foto_propiedad": None,
    "area_total": 90,
    "area_pared": 80,
    "area_cubierta": 60,
    "num_ventanas": 8,
    "anio_const": 1985,
    "planta": 3,
    "orientacion": "sur",
    # [BUG-FIX-7 v6] default actualizado para coincidir con clave de FACTOR_ZONA
    "zona_climatica": "D3 (Madrid, Guadalajara, Segovia)",
    "sombras": None,
    "cubierta_acceso": None,
    "fv_viable": None,
    "tipo_calefaccion": "Caldera de gas natural",
    "antiguedad_calefaccion": 12,
    "fachada_tipo": "media",
    "ventana_tipo": "doble",
    "cubierta_tipo": "media",
    "tipo_tarifa": "PVPC — perfil mixto",
    "precio_energia": 0.19,
    "precio_energia_manual": False,
    "precio_energia_override": None,
    "_tipo_tarifa_anterior": "PVPC — perfil mixto",
    "consumo_base": 18000,
    "budget": 20000,
    "ccaa": "Madrid",
    "nivel_renta": "Renta media (1.5–3× IPREM)",
    "precio_m2_zona": 3800,
    "margen_empresa": 0.30,
    "honorario_estudio": 1500,
    "descuento_estudio_si_ejecuta": 1000,
    "mostrar_margen_cliente": False,
    "financiacion": "Pago contado",
    "plazo_financiacion": 7,
    "semilla_mc": 42,
    # [NEW-5 v6] tasa inflación ajustable
    "tasa_inflacion": 3,
}

for k, v in defaults.items():
    if k not in st.session_state:
        st.session_state[k] = v


def paso_siguiente():
    if st.session_state.paso_actual < TOTAL_PASOS:
        st.session_state.paso_actual += 1

def paso_anterior():
    if st.session_state.paso_actual > 1:
        st.session_state.paso_actual -= 1

# ─────────────────────────────────────────
# BARRA DE PROGRESO + CONTROLES GLOBALES
# ─────────────────────────────────────────
paso = st.session_state.paso_actual
prog_pct = int(paso / TOTAL_PASOS * 100)

col_modo1, col_modo2, col_modo3 = st.columns([2, 2, 3])
with col_modo1:
    if st.toggle("⚡ Modo visita rápida (3 pasos)", value=st.session_state.modo_rapido, key="toggle_modo"):
        st.session_state.modo_rapido = True
    else:
        st.session_state.modo_rapido = False
with col_modo2:
    if st.button("📋 Ver historial de clientes", use_container_width=True):
        st.session_state.mostrar_historial = not st.session_state.get("mostrar_historial", False)
        st.rerun()

st.progress(prog_pct, text=f"Paso {paso} de {TOTAL_PASOS}")

# ── HISTORIAL CRM ─────────────────────────────────────────────────────────────
if st.session_state.get("mostrar_historial", False):
    st.markdown("### 📋 Historial de clientes")
    hist_df = cargar_historial()
    if hist_df.empty:
        st.info("No hay análisis guardados todavía. Se guardan automáticamente al generar el PDF.")
    else:
        busqueda = st.text_input("🔍 Buscar por nombre", placeholder="Ej: García")
        if busqueda:
            hist_df = hist_df[hist_df["nombre"].str.contains(busqueda, case=False, na=False)]
        ESTADOS = ["Pendiente", "Propuesta enviada", "Visita agendada", "Obra cerrada", "Descartado"]
        cols_hist = st.columns([1, 2, 1, 1, 1, 1, 1, 2])
        for col, h in zip(cols_hist, ["ID", "Cliente", "CCAA", "Cert.", "Coste €", "Ahorro €/a", "Payback", "Estado"]):
            col.markdown(f"**{h}**")
        for _, row in hist_df.iterrows():
            c = st.columns([1, 2, 1, 1, 1, 1, 1, 2])
            c[0].write(row["id"])
            c[1].write(row["nombre"] or "—")
            c[2].write(row["ccaa"] or "—")
            c[3].write(f"{row['cert_pre']}→{row['cert_post']}")
            c[4].write(f"{row['coste']:,.0f}")
            c[5].write(f"{row['ahorro']:,.0f}")
            c[6].write(f"{row['payback']:.1f}a")
            nuevo_estado = c[7].selectbox(
                "", ESTADOS,
                index=ESTADOS.index(row["estado"]) if row["estado"] in ESTADOS else 0,
                key=f"estado_{row['id']}", label_visibility="collapsed"
            )
            if nuevo_estado != row["estado"]:
                actualizar_estado(row["id"], nuevo_estado)
                st.rerun()
        csv_hist = hist_df.to_csv(index=False).encode("utf-8")
        st.download_button("⬇️ Exportar historial CSV", csv_hist, "historial_clientes.csv", "text/csv")
    st.divider()

# ── MODO RÁPIDO ───────────────────────────────────────────────────────────────
if st.session_state.modo_rapido:
    st.subheader("⚡ Análisis rápido · Propuesta orientativa en 90 segundos")
    st.caption("Introduce 5 datos clave. Para análisis completo desactiva el modo rápido.")

    col_r1, col_r2 = st.columns(2)
    with col_r1:
        tipo_r  = st.selectbox("Tipo de inmueble",
                               ["Apartamento / vivienda", "Comunidad de vecinos",
                                "Vivienda unifamiliar", "Local / comercial"])
        area_r  = st.number_input("Superficie útil (m²)", value=90, min_value=20, step=5)
        anio_r  = st.number_input("Año de construcción", value=1985, min_value=1900, max_value=2025)
    with col_r2:
        calef_r = st.selectbox("Sistema de calefacción",
                               ["Caldera de gas natural", "Caldera de gasóil",
                                "Eléctrico resistivo (radiadores)", "Bomba de calor existente",
                                "Sin calefacción centralizada"])
        ccaa_r  = st.selectbox("Comunidad Autónoma", LISTA_CCAA)
        renta_r = st.selectbox("Nivel de renta", list(SUBV_TABLA.keys()))
        consumo_r = st.number_input("Consumo anual estimado (kWh)", value=18000, min_value=1000, step=500)

    nombre_r = st.text_input("Nombre del cliente (opcional)", placeholder="Ej: Sr. Martínez")

    if st.button("⚡ Calcular propuesta rápida", type="primary", use_container_width=True):
        # [BUG-FIX-6 v6] usar margen_empresa real, no 1.30 hardcodeado
        margen_r = st.session_state.margen_empresa
        rend_r   = rendimiento_real(calef_r, 10)
        kwh_m2_r = consumo_r / max(area_r, 1)
        letra_r, color_r = calificacion_energetica(kwh_m2_r)
        subv_r   = calcular_subvencion(renta_r, ccaa_r, "Comunidad" in tipo_r)
        idx_r    = INDICE_COSTE_REGIONAL.get(ccaa_r, 0.92)

        coste_aero_r = COSTES_BASE["aerotermia"] * idx_r * (1 + margen_r)
        subv_aero_r  = coste_aero_r * subv_r
        neto_aero_r  = coste_aero_r - subv_aero_r
        ahorro_r     = consumo_r * 0.40 * 0.19
        payback_r    = neto_aero_r / ahorro_r if ahorro_r > 0 else 999

        fachada_m2_r = area_r * 1.3
        coste_sate_r = fachada_m2_r * COSTES_BASE["aislamiento_paredes"] * idx_r * (1 + margen_r)
        subv_sate_r  = coste_sate_r * subv_r
        neto_sate_r  = coste_sate_r - subv_sate_r
        ahorro_sate_r  = consumo_r * 0.25 * 0.19
        payback_sate_r = neto_sate_r / ahorro_sate_r if ahorro_sate_r > 0 else 999

        st.success(f"**Propuesta orientativa para {nombre_r or 'el cliente'} · Cert. actual: {letra_r}**")
        col_q1, col_q2, col_q3 = st.columns(3)
        col_q1.metric("Subvención estimada", f"{subv_r:.0%}", f"Programa PREE · {ccaa_r}")
        col_q2.metric("Aerotermia · coste neto", f"{neto_aero_r:,.0f} €", f"Payback ~{payback_r:.1f}a")
        col_q3.metric("SATE fachada · coste neto", f"{neto_sate_r:,.0f} €", f"Payback ~{payback_sate_r:.1f}a")
        st.info("💡 **Análisis orientativo.** Desactiva el modo rápido para análisis completo con MC, escenarios y PDF.")
    st.stop()


# ─────────────────────────────────────────────────────────────────────────────
# PASO 1 — TIPO DE INMUEBLE
# ─────────────────────────────────────────────────────────────────────────────
if paso == 1:
    st.subheader("Paso 1 · Tipo de inmueble")
    st.caption("Define el contexto del cliente. Determina subvenciones disponibles y el modelo de cálculo.")

    col1, col2, col3, col4 = st.columns(4)
    opciones_tipo = [
        ("🏠", "Apartamento / vivienda", "apartamento", "Propietario individual"),
        ("🏢", "Comunidad de vecinos",   "comunidad",   "Actuación colectiva · +subvención"),
        ("🏡", "Vivienda unifamiliar",   "unifamiliar", "Casa / chalet"),
        ("🏪", "Local / comercial",      "local",       "Uso no residencial"),
    ]
    for col, (icono, nombre, val, desc) in zip([col1, col2, col3, col4], opciones_tipo):
        with col:
            seleccionado = st.session_state.tipo_inmueble == val
            border_color = "#1D9E75" if seleccionado else "#ddd"
            bg = "#e8f8f4" if seleccionado else "#fafafa"
            st.markdown(
                f"<div style='border:2px solid {border_color};background:{bg};"
                f"border-radius:8px;padding:1rem;text-align:center'>"
                f"<div style='font-size:2rem'>{icono}</div>"
                f"<div style='font-weight:700;font-size:0.9rem;margin:0.3rem 0'>{nombre}</div>"
                f"<div style='font-size:0.75rem;color:#666'>{desc}</div></div>",
                unsafe_allow_html=True,
            )
            if st.button("Seleccionar", key=f"tipo_{val}", use_container_width=True):
                st.session_state.tipo_inmueble = val
                st.rerun()

    if st.session_state.tipo_inmueble:
        st.success(f"✅ Seleccionado: **{st.session_state.tipo_inmueble}**")

    if st.session_state.tipo_inmueble == "comunidad":
        st.info(
            "📋 **Comunidades de vecinos**: acceso a subvención colectiva +10% adicional "
            "(RD 853/2021 · actuación de edificio completo). "
            "El análisis se realiza por edificio y se escala por número de viviendas."
        )
        st.session_state.num_viviendas = st.number_input(
            "Número de viviendas en la comunidad",
            value=st.session_state.num_viviendas, min_value=2, step=1,
        )

    st.session_state.nombre_cliente = st.text_input(
        "Nombre del cliente / referencia del inmueble",
        value=st.session_state.nombre_cliente,
        placeholder="Ej: Sra. García · Calle Mayor 14, 3ºB · Madrid",
    )

    col_email, col_foto = st.columns(2)
    with col_email:
        email_input = st.text_input(
            "📧 Email del cliente (para enviar propuesta)",
            value=st.session_state.email_cliente,
            placeholder="cliente@email.com",
        )
        # [NEW-6 v6] Validación en tiempo real
        if email_input and not validar_email(email_input):
            st.warning("Formato de email no válido.")
        else:
            st.session_state.email_cliente = email_input

    with col_foto:
        foto = st.camera_input("📷 Foto de la propiedad (portada del PDF)")
        if foto is not None:
            st.session_state.foto_propiedad = foto.getvalue()
        elif st.session_state.foto_propiedad is None:
            foto_upload = st.file_uploader("O sube una imagen", type=["jpg", "jpeg", "png"],
                                           label_visibility="collapsed")
            if foto_upload:
                st.session_state.foto_propiedad = foto_upload.getvalue()

    st.divider()
    col_nav1, col_nav2 = st.columns([6, 1])
    with col_nav2:
        if st.button("Siguiente →", type="primary", use_container_width=True):
            if not st.session_state.tipo_inmueble:
                st.warning("Selecciona un tipo de inmueble.")
            else:
                paso_siguiente(); st.rerun()


# ─────────────────────────────────────────────────────────────────────────────
# PASO 2 — CARACTERÍSTICAS FÍSICAS
# ─────────────────────────────────────────────────────────────────────────────
elif paso == 2:
    st.subheader("Paso 2 · Características físicas del inmueble")

    col1, col2 = st.columns(2)
    with col1:
        st.session_state.area_total = st.number_input(
            "Superficie útil vivienda (m²)",
            value=st.session_state.area_total, min_value=20, step=5,
        )
        st.session_state.area_pared = st.number_input(
            "m² de fachada exterior",
            value=st.session_state.area_pared, min_value=10, step=5,
        )
        st.session_state.num_ventanas = st.number_input(
            "Número de ventanas / puertas acristaladas",
            value=int(st.session_state.num_ventanas), min_value=1, step=1,
        )
        st.session_state.planta = st.slider(
            "Planta del piso", 0, 15, int(st.session_state.planta),
            help="Las plantas altas tienen mayor exposición al viento.",
        )
    with col2:
        st.session_state.area_cubierta = st.number_input(
            "m² de cubierta",
            value=st.session_state.area_cubierta, min_value=10, step=5,
        )
        if st.session_state.tipo_inmueble == "comunidad":
            st.info("ℹ️ **Comunidad:** introduce la superficie de cubierta del **edificio completo**.")

        st.session_state.anio_const = st.number_input(
            "Año de construcción",
            value=st.session_state.anio_const, min_value=1900, max_value=2025, step=1,
        )
        anio = st.session_state.anio_const
        if anio < 1980:
            st.error("🔴 Edificio anterior a 1980: sin aislamiento normativo. Máximo potencial de mejora.")
        elif anio < 2006:
            st.warning("🟡 Edificio pre-CTE 2006: aislamiento insuficiente. Alto potencial.")
        else:
            st.info("🟢 Edificio post-CTE 2006. Potencial de mejora moderado.")

        st.session_state.orientacion = st.selectbox(
            "Orientación principal fachada",
            ["norte", "sur", "este", "oeste"],
            index=["norte", "sur", "este", "oeste"].index(st.session_state.orientacion),
        )
        st.session_state.zona_climatica = st.selectbox(
            "Zona climática CTE",
            ZONAS_CLIMATICAS,
            index=ZONAS_CLIMATICAS.index(st.session_state.zona_climatica)
                  if st.session_state.zona_climatica in ZONAS_CLIMATICAS else 10,
        )

    st.divider()
    col_nav1, col_nav2, col_nav3 = st.columns([1, 5, 1])
    with col_nav1:
        if st.button("← Atrás", use_container_width=True):
            paso_anterior(); st.rerun()
    with col_nav3:
        if st.button("Siguiente →", type="primary", use_container_width=True):
            paso_siguiente(); st.rerun()


# ─────────────────────────────────────────────────────────────────────────────
# PASO 3 — CONDICIONES EXTERNAS
# ─────────────────────────────────────────────────────────────────────────────
elif paso == 3:
    st.subheader("Paso 3 · Condiciones externas — crítico para fotovoltaica")

    st.markdown("#### Sombras exteriores sobre cubierta / fachada sur")
    col_s1, col_s2, col_s3 = st.columns(3)
    opciones_sombra = [
        ("col_s1", "☀️ Sin sombras", "ninguna",
         "Cubierta completamente despejada. Rendimiento FV óptimo."),
        ("col_s2", "🌥️ Sombras parciales", "parcial",
         "Edificios o árboles laterales. Rendimiento FV reducido ~20%."),
        ("col_s3", "⛅ Sombras significativas", "significativa",
         ">30% horas de sol cubiertas. Rendimiento FV reducido ~45-50%."),
    ]
    for col_key, icono_label, val, desc in opciones_sombra:
        with locals()[col_key]:
            seleccionado = st.session_state.sombras == val
            bg = "#e8f8f4" if seleccionado else "#fafafa"
            border = "#1D9E75" if seleccionado else "#ddd"
            st.markdown(
                f"<div style='border:2px solid {border};background:{bg};"
                f"border-radius:8px;padding:0.8rem;text-align:center'>"
                f"<div style='font-size:1.4rem'>{icono_label.split(' ')[0]}</div>"
                f"<div style='font-weight:700;font-size:0.85rem;margin:0.2rem 0'>"
                f"{' '.join(icono_label.split(' ')[1:])}</div>"
                f"<div style='font-size:0.72rem;color:#555'>{desc}</div></div>",
                unsafe_allow_html=True,
            )
            if st.button("Seleccionar", key=f"sombra_{val}", use_container_width=True):
                st.session_state.sombras = val; st.rerun()

    if st.session_state.sombras == "significativa":
        st.warning(
            "⚠️ Sombras significativas: rendimiento FV reducido 45–50%. "
            "Considera optimizadores DC (SolarEdge/Tigo) o microinversores."
        )
    elif st.session_state.sombras == "parcial":
        st.info("ℹ️ Sombras parciales: rendimiento FV ajustado -20%.")

    st.divider()
    st.markdown("#### Tipo y acceso de cubierta")
    col_c1, col_c2, col_c3, col_c4 = st.columns(4)
    opciones_cubierta = [
        ("col_c1", "⬜ Plana accesible",  "plana_accesible",
         "Instalación estándar. Estructura lastrada sin obra civil."),
        ("col_c2", "△ Inclinada sur",    "inclinada_sur",
         "Instalación coplanar. Bajo coste extra (-5%). Ideal."),
        ("col_c3", "▽ Inclinada N/E/O", "inclinada_norte",
         "Requiere estructura elevada orientada sur (+18% coste)."),
        ("col_c4", "🚫 No accesible",    "no_accesible",
         "FV directa no viable. Valorar balcón solar o comunidad energética."),
    ]
    for col_key, icono_label, val, desc in opciones_cubierta:
        with locals()[col_key]:
            seleccionado = st.session_state.cubierta_acceso == val
            bg = "#e8f8f4" if seleccionado else "#fafafa"
            border = "#1D9E75" if seleccionado else "#ddd"
            partes = icono_label.split(' ')
            st.markdown(
                f"<div style='border:2px solid {border};background:{bg};"
                f"border-radius:8px;padding:0.8rem;text-align:center'>"
                f"<div style='font-size:1.4rem'>{partes[0]}</div>"
                f"<div style='font-weight:700;font-size:0.82rem;margin:0.2rem 0'>{' '.join(partes[1:])}</div>"
                f"<div style='font-size:0.70rem;color:#555'>{desc}</div></div>",
                unsafe_allow_html=True,
            )
            if st.button("Sel.", key=f"cubierta_{val}", use_container_width=True):
                st.session_state.cubierta_acceso = val; st.rerun()

    if st.session_state.cubierta_acceso == "no_accesible":
        st.error("🚫 Cubierta no accesible: fotovoltaica convencional no viable.")

    st.divider()
    st.markdown("#### ¿Se incluye fotovoltaica en el análisis?")
    col_fv1, col_fv2 = st.columns(2)
    for col_key, icono_label, val, desc in [
        ("col_fv1", "☀️ Sí, incluir FV", "si", "Se calculará coste, ahorro y payback ajustado."),
        ("col_fv2", "🚫 No incluir FV",  "no", "Se excluye del análisis y de los escenarios."),
    ]:
        with locals()[col_key]:
            seleccionado = st.session_state.fv_viable == val
            bg = "#e8f8f4" if seleccionado else "#fafafa"
            border = "#1D9E75" if seleccionado else "#ddd"
            st.markdown(
                f"<div style='border:2px solid {border};background:{bg};"
                f"border-radius:8px;padding:0.8rem;text-align:center'>"
                f"<div style='font-size:1.4rem'>{icono_label.split(' ')[0]}</div>"
                f"<div style='font-weight:700;font-size:0.85rem;margin:0.2rem 0'>"
                f"{' '.join(icono_label.split(' ')[1:])}</div>"
                f"<div style='font-size:0.72rem;color:#555'>{desc}</div></div>",
                unsafe_allow_html=True,
            )
            if st.button("Seleccionar", key=f"fv_{val}", use_container_width=True):
                st.session_state.fv_viable = val; st.rerun()

    st.divider()
    col_nav1, col_nav2, col_nav3 = st.columns([1, 5, 1])
    with col_nav1:
        if st.button("← Atrás", use_container_width=True):
            paso_anterior(); st.rerun()
    with col_nav3:
        if st.button("Siguiente →", type="primary", use_container_width=True):
            if not st.session_state.sombras:
                st.warning("Selecciona el nivel de sombras.")
            elif not st.session_state.cubierta_acceso:
                st.warning("Selecciona el tipo de cubierta.")
            elif not st.session_state.fv_viable:
                st.warning("Indica si se incluye fotovoltaica.")
            else:
                paso_siguiente(); st.rerun()


# ─────────────────────────────────────────────────────────────────────────────
# PASO 4 — INSTALACIÓN Y AISLAMIENTO ACTUAL
# ─────────────────────────────────────────────────────────────────────────────
elif paso == 4:
    st.subheader("Paso 4 · Instalación y aislamiento actual")

    col1, col2 = st.columns(2)
    with col1:
        st.markdown("##### Sistema de calefacción actual")
        TIPOS_CALEF = ["Caldera de gas natural", "Caldera de gasóil",
                       "Eléctrico resistivo (radiadores)", "Bomba de calor existente",
                       "Sin calefacción centralizada"]
        st.session_state.tipo_calefaccion = st.selectbox(
            "Tipo de sistema", TIPOS_CALEF,
            index=TIPOS_CALEF.index(st.session_state.tipo_calefaccion),
        )
        st.session_state.antiguedad_calefaccion = st.slider(
            "Antigüedad del sistema (años)", 0, 30, int(st.session_state.antiguedad_calefaccion),
        )
        rend = rendimiento_real(st.session_state.tipo_calefaccion, st.session_state.antiguedad_calefaccion)
        if rend < 0.75:
            st.error(f"🔴 Rendimiento real estimado: **{rend:.0%}** — sistema muy degradado.")
        elif rend < 0.85:
            st.warning(f"🟡 Rendimiento real estimado: **{rend:.0%}** — equipo envejecido.")
        else:
            st.success(f"🟢 Rendimiento real estimado: **{rend:.0%}**")

    with col2:
        st.markdown("##### Estado del aislamiento")
        st.session_state.fachada_tipo = st.selectbox(
            "Aislamiento fachada",
            ["sin_aislamiento", "media", "aislada"],
            index=["sin_aislamiento", "media", "aislada"].index(st.session_state.fachada_tipo),
            format_func=lambda x: {"sin_aislamiento": "Sin aislamiento (pérdidas altas)",
                                   "media": "Aislamiento medio (normal)",
                                   "aislada": "Bien aislada (baja pérdida)"}[x],
        )
        st.session_state.ventana_tipo = st.selectbox(
            "Tipo de ventanas",
            ["simple", "doble", "doble_RPT"],
            index=["simple", "doble", "doble_RPT"].index(st.session_state.ventana_tipo),
            format_func=lambda x: {"simple": "Simple (vidrio sencillo, muy ineficiente)",
                                   "doble": "Doble vidrio estándar (DVH)",
                                   "doble_RPT": "Doble con rotura puente térmico (RPT)"}[x],
        )
        st.session_state.cubierta_tipo = st.selectbox(
            "Aislamiento cubierta",
            ["sin_aislamiento", "media", "aislada"],
            index=["sin_aislamiento", "media", "aislada"].index(st.session_state.cubierta_tipo),
            format_func=lambda x: {"sin_aislamiento": "Sin aislamiento",
                                   "media": "Aislamiento medio",
                                   "aislada": "Bien aislada"}[x],
        )

    st.divider()
    st.markdown("##### Tarifa eléctrica")
    col_t1, col_t2 = st.columns(2)
    with col_t1:
        precio_por_tarifa = {
            "PVPC — perfil valle (mayoritario)": 0.13,
            "PVPC — perfil mixto":               0.19,
            "PVPC — perfil punta (mayoritario)": 0.28,
            "Contrato fijo":                     0.22,
        }
        tarifa_anterior = st.session_state.get("_tipo_tarifa_anterior", st.session_state.tipo_tarifa)
        st.session_state.tipo_tarifa = st.selectbox(
            "Perfil de consumo horario (PVPC)",
            list(precio_por_tarifa.keys()),
            index=list(precio_por_tarifa.keys()).index(st.session_state.tipo_tarifa),
        )
        precio_auto = precio_por_tarifa[st.session_state.tipo_tarifa]
        if st.session_state.tipo_tarifa != tarifa_anterior:
            st.session_state.precio_energia_manual   = False
            st.session_state.precio_energia_override = None
            st.session_state.precio_energia          = precio_auto
            if "precio_energia_input" in st.session_state:
                del st.session_state["precio_energia_input"]
        elif not st.session_state.precio_energia_manual:
            st.session_state.precio_energia = precio_auto
    with col_t2:
        if "precio_energia_input" not in st.session_state:
            st.session_state.precio_energia_input = float(st.session_state.precio_energia)
        nuevo_precio = st.number_input(
            "Precio energía (€/kWh) — editable",
            value=float(st.session_state.precio_energia_input),
            min_value=0.05, step=0.01,
            key="precio_energia_input",
        )
        if abs(nuevo_precio - precio_auto) > 0.001:
            st.session_state.precio_energia_manual   = True
            st.session_state.precio_energia_override = nuevo_precio
        else:
            st.session_state.precio_energia_manual   = False
            st.session_state.precio_energia_override = None
        st.session_state.precio_energia = nuevo_precio
        st.session_state._tipo_tarifa_anterior = st.session_state.tipo_tarifa

    st.divider()
    col_nav1, col_nav2, col_nav3 = st.columns([1, 5, 1])
    with col_nav1:
        if st.button("← Atrás", use_container_width=True):
            paso_anterior(); st.rerun()
    with col_nav3:
        if st.button("Siguiente →", type="primary", use_container_width=True):
            paso_siguiente(); st.rerun()


# ─────────────────────────────────────────────────────────────────────────────
# PASO 5 — CONSUMO, PRESUPUESTO Y SUBVENCIONES
# ─────────────────────────────────────────────────────────────────────────────
elif paso == 5:
    st.subheader("Paso 5 · Consumo, presupuesto y subvenciones")

    col1, col2 = st.columns(2)
    with col1:
        st.session_state.consumo_base = st.number_input(
            "Consumo anual real (kWh)",
            value=int(st.session_state.consumo_base), min_value=1000, step=500,
        )
        st.session_state.budget = st.number_input(
            "Presupuesto máximo cliente (€)",
            value=int(st.session_state.budget), min_value=1000, step=500,
        )
        st.session_state.precio_m2_zona = st.number_input(
            "Precio de mercado €/m² en la zona",
            value=int(st.session_state.precio_m2_zona), min_value=500, step=100,
        )
    with col2:
        st.session_state.ccaa = st.selectbox(
            "Comunidad Autónoma", LISTA_CCAA,
            index=LISTA_CCAA.index(st.session_state.ccaa) if st.session_state.ccaa in LISTA_CCAA else 0,
        )
        st.session_state.nivel_renta = st.selectbox(
            "Nivel de renta del solicitante", list(SUBV_TABLA.keys()),
            index=list(SUBV_TABLA.keys()).index(st.session_state.nivel_renta),
        )
        es_comunidad = st.session_state.tipo_inmueble == "comunidad"
        subv_pct = calcular_subvencion(st.session_state.nivel_renta, st.session_state.ccaa, es_comunidad)
        extra_com = " (+10% bono comunidad de vecinos)" if es_comunidad else ""
        st.info(
            f"📋 **Subvención estimada {st.session_state.ccaa}**: **{subv_pct:.0%}**{extra_com}\n"
            f"Fuente: PREE 5 Star + Next Gen EU. Sujeto a disponibilidad de fondos."
        )
        with st.expander("Configuración interna del modelo comercial", expanded=False):
            st.session_state.margen_empresa = st.slider(
                "Margen sobre precio de colaborador (%)",
                10, 60, int(st.session_state.margen_empresa * 100), step=1, format="%d%%",
                help="Margen interno asset-light. No se muestra al cliente en el PDF.",
            ) / 100
            st.session_state.honorario_estudio = st.number_input(
                "Honorario del estudio de viabilidad (€)",
                value=int(st.session_state.honorario_estudio), min_value=0, step=100,
            )
            st.session_state.descuento_estudio_si_ejecuta = st.number_input(
                "Descuento si ejecuta reforma contigo (€)",
                value=int(st.session_state.descuento_estudio_si_ejecuta), min_value=0, step=100,
            )
            st.session_state.mostrar_margen_cliente = st.checkbox(
                "Mostrar beneficio/margen interno en pantalla",
                value=st.session_state.mostrar_margen_cliente,
                help="Recomendado solo para uso interno, nunca durante una presentación al cliente.",
            )
            estudio_fee, descuento_fee, retenido_fee = coste_estudio_descuento()
            st.caption(
                f"Oferta: estudio {estudio_fee:,.0f} € · descuento ejecución {descuento_fee:,.0f} € · "
                f"ingreso mínimo retenido {retenido_fee:,.0f} €."
            )

    st.divider()
    st.markdown("##### 💳 Financiación — argumento de cierre")
    col_f1, col_f2, col_f3 = st.columns(3)
    for col_key, icono, nombre, desc in [
        ("col_f1", "💵", "Pago contado",      "Sin intereses. Máximo ahorro total."),
        ("col_f2", "🏦", "Préstamo verde ICO", "~3.5% TAE · Hasta 10 años · Línea ICO EE."),
        ("col_f3", "📅", "BNPL / cuotas",      "Desde 0€/mes el 1er año. Mayor conversión."),
    ]:
        with locals()[col_key]:
            seleccionado = st.session_state.financiacion == nombre
            bg = "#e8f8f4" if seleccionado else "#fafafa"
            border = "#1D9E75" if seleccionado else "#ddd"
            st.markdown(
                f"<div style='border:2px solid {border};background:{bg};"
                f"border-radius:8px;padding:0.8rem;text-align:center'>"
                f"<div style='font-size:1.5rem'>{icono}</div>"
                f"<div style='font-weight:700;font-size:0.85rem;margin:0.2rem 0'>{nombre}</div>"
                f"<div style='font-size:0.72rem;color:#555'>{desc}</div></div>",
                unsafe_allow_html=True,
            )
            if st.button("Seleccionar", key=f"fin_{nombre}", use_container_width=True):
                st.session_state.financiacion = nombre; st.rerun()

    if st.session_state.financiacion in ("Préstamo verde ICO", "BNPL / cuotas"):
        st.session_state.plazo_financiacion = st.slider(
            "Plazo de financiación (años)", 3, 10, int(st.session_state.plazo_financiacion),
        )

    st.divider()
    col_nav1, col_nav2, col_nav3 = st.columns([1, 5, 1])
    with col_nav1:
        if st.button("← Atrás", use_container_width=True):
            paso_anterior(); st.rerun()
    with col_nav3:
        if st.button("🔍 Calcular análisis →", type="primary", use_container_width=True):
            paso_siguiente(); st.rerun()


# ─────────────────────────────────────────────────────────────────────────────
# CÁLCULO CENTRAL
# ─────────────────────────────────────────────────────────────────────────────
def ejecutar_calculo():
    """
    Devuelve (results_df, result_lookup, consumo_ajustado, kwh_m2, letra_actual, color_letra).
    """
    area_total       = st.session_state.area_total
    area_pared       = st.session_state.area_pared
    area_cubierta    = st.session_state.area_cubierta
    num_ventanas     = st.session_state.num_ventanas
    consumo_base     = st.session_state.consumo_base
    budget           = st.session_state.budget
    precio_energia   = st.session_state.precio_energia
    margen_empresa   = st.session_state.margen_empresa
    precio_m2_zona   = st.session_state.precio_m2_zona
    tipo_calefaccion = st.session_state.tipo_calefaccion
    antiguedad       = st.session_state.antiguedad_calefaccion
    fachada_tipo     = st.session_state.fachada_tipo
    ventana_tipo     = st.session_state.ventana_tipo
    cubierta_tipo    = st.session_state.cubierta_tipo
    zona_climatica   = st.session_state.zona_climatica
    orientacion      = st.session_state.orientacion
    planta           = st.session_state.planta
    ccaa             = st.session_state.ccaa
    nivel_renta      = st.session_state.nivel_renta
    es_comunidad     = st.session_state.tipo_inmueble == "comunidad"
    num_viviendas    = st.session_state.num_viviendas if es_comunidad else 1
    sombras          = st.session_state.sombras or "ninguna"
    cubierta_acceso  = st.session_state.cubierta_acceso or "plana_accesible"
    fv_viable        = st.session_state.fv_viable != "no"
    financiacion     = st.session_state.financiacion
    plazo            = st.session_state.plazo_financiacion
    semilla_mc       = st.session_state.semilla_mc
    anio_const       = st.session_state.anio_const

    # Índice regional de costes
    indice_regional = INDICE_COSTE_REGIONAL.get(ccaa, 0.92)

    # [BUG-FIX-7 v6] FACTOR_ZONA con fallback explícito
    factor_zona_val = FACTOR_ZONA.get(zona_climatica, 1.00)

    # — MODELO ADITIVO PONDERADO —
    factores_raw: Dict[str, float] = {
        "zona":       factor_zona_val,
        "fachada":    {"sin_aislamiento": 1.30, "media": 1.00, "aislada": 0.70}.get(fachada_tipo, 1.00),
        "ventana":    {"simple": 1.40, "doble": 1.00, "doble_RPT": 0.70}.get(ventana_tipo, 1.00),
        "cubierta":   {"sin_aislamiento": 1.20, "media": 1.00, "aislada": 0.80}.get(cubierta_tipo, 1.00),
        "altura":     1.0 + planta * 0.02,
        "orientacion":{"norte": 1.20, "sur": 0.90, "este": 1.00, "oeste": 1.05}.get(orientacion, 1.00),
    }
    pesos: Dict[str, float] = {
        "zona": 0.20, "fachada": 0.30, "ventana": 0.20,
        "cubierta": 0.15, "altura": 0.08, "orientacion": 0.07,
    }
    desv = sum(pesos[k] * (factores_raw[k] - 1.0) for k in factores_raw)
    consumo_ajustado = max(consumo_base * (1.0 + desv), consumo_base * 0.40)

    consumo_dict = {
        "calefaccion":  consumo_ajustado * 0.40,
        "refrigeracion": consumo_ajustado * 0.20,
        "otros":        consumo_ajustado * 0.40,
    }

    kwh_m2 = consumo_ajustado / max(area_total, 1)
    letra_actual, color_letra = calificacion_energetica(kwh_m2)

    # Rendimiento real calefacción
    rend_actual  = rendimiento_real(tipo_calefaccion, antiguedad)
    factor_aero  = min(1.0 / rend_actual, 1.45)

    # Subvención
    subvencion_pct = calcular_subvencion(nivel_renta, ccaa, es_comunidad)

    # Factores FV
    sombra_factor        = {"ninguna": 1.00, "parcial": 0.80, "significativa": 0.55}.get(sombras, 1.00)
    cubierta_coste_factor = {
        "plana_accesible": 1.00, "inclinada_sur": 0.95,
        "inclinada_norte": 1.18, "no_accesible":  1.00,
    }.get(cubierta_acceso, 1.00)

    if es_comunidad:
        kwp_comunidad = max(3, round(num_viviendas * 0.35))
        fv_coste_base = COSTES_BASE["paneles_solares"] * (kwp_comunidad / 3.5)
    else:
        fv_coste_base = COSTES_BASE["paneles_solares"]

    # — DEFINICIÓN DE MEJORAS —
    mejoras_base = [
        {
            "name": "Aislamiento fachada (SATE)",
            "key":  "aislamiento_paredes",
            "cost": area_pared * COSTES_BASE["aislamiento_paredes"] * indice_regional
                    * (num_viviendas if es_comunidad else 1),
            "afecta": "partial",
            "ahorro": (0.20, 0.35),
            "descripcion": f"{int(area_pared)} m² SATE EPS/MW ≥ 8cm · U ≤ 0.35 W/m²K",
        },
        {
            "name": "Ventanas doble bajo-emisivo RPT",
            "key":  "ventanas_triple",
            "cost": num_ventanas * COSTES_BASE["ventanas_triple"] * indice_regional
                    * (num_viviendas if es_comunidad else 1),
            "afecta": "partial",
            "ahorro": (0.10, 0.20),
            "descripcion": f"{int(num_ventanas * (num_viviendas if es_comunidad else 1))} uds RPT · Uw ≤ 1.4 W/m²K",
        },
        {
            "name": "Aislamiento cubierta",
            "key":  "aislamiento_cubierta",
            "cost": area_cubierta * COSTES_BASE["aislamiento_cubierta"] * indice_regional,
            "afecta": "partial",
            "ahorro": (0.10, 0.25),
            "descripcion": f"{int(area_cubierta)} m² XPS 10cm · U ≤ 0.25 W/m²K",
        },
        {
            "name": "Aerotermia (bomba de calor)",
            "key":  "aerotermia",
            "cost": COSTES_BASE["aerotermia"] * indice_regional
                    * (num_viviendas if es_comunidad else 1),
            "afecta": "partial",
            "ahorro": (min(0.30 * factor_aero, 0.55), min(0.50 * factor_aero, 0.70)),
            "descripcion": (
                f"Sustituye {tipo_calefaccion} ({antiguedad}a, rend.{rend_actual:.0%}) "
                f"· COP ≥ 3.5 · ACS incluido"
                + (f" · {num_viviendas} uds" if es_comunidad else "")
            ),
        },
        {
            "name": "VMC recuperador de calor",
            "key":  "vmc_recuperador",
            "cost": COSTES_BASE["vmc_recuperador"] * indice_regional
                    * (num_viviendas if es_comunidad else 1),
            "afecta": "partial",
            "ahorro": (0.08, 0.15),
            "descripcion": (
                "VMC · recuperación ≥ 80% · calidad aire interior"
                + (f" · {num_viviendas} uds" if es_comunidad else "")
            ),
        },
    ]

    if fv_viable and cubierta_acceso != "no_accesible":
        nota_sombra = ""
        if sombras == "significativa":
            nota_sombra = " (sombras: optimizadores DC recomendados)"
        elif sombras == "parcial":
            nota_sombra = " (sombras parciales: -20% rendimiento)"
        kwp_label = f"{round(num_viviendas * 0.35, 1)} kWp comunidad" if es_comunidad else "3–4 kWp"
        prod_kwh  = round(4800 * sombra_factor * (num_viviendas * 0.35 / 3.5 if es_comunidad else 1))
        mejoras_base.append({
            "name": "Fotovoltaica (autoconsumo)",
            "key":  "paneles_solares",
            "cost": fv_coste_base * cubierta_coste_factor * indice_regional,
            "afecta": "total",
            "ahorro": (0.30 * sombra_factor, 0.40 * sombra_factor),
            "descripcion": f"{kwp_label} monocristalino · ~{prod_kwh:,} kWh/año{nota_sombra}",
        })

    # — CÁLCULO RESULTADOS —
    results: List[dict] = []
    for idx, imp in enumerate(mejoras_base):
        coste_base_imp   = imp["cost"]
        coste_con_margen = coste_base_imp * (1 + margen_empresa)
        # Subvención sobre precio real al cliente
        subvencion_eur   = coste_con_margen * subvencion_pct
        coste_cliente    = coste_con_margen - subvencion_eur
        beneficio_empresa = coste_base_imp * margen_empresa

        savings = simulate_improvement(
            imp["ahorro"][0], imp["ahorro"][1],
            imp["afecta"], consumo_dict, consumo_ajustado, precio_energia,
            seed=int(semilla_mc) + idx,
        )
        mean_savings = float(np.mean(savings))
        p10_savings  = float(np.percentile(savings, 10))
        p90_savings  = float(np.percentile(savings, 90))

        payback = coste_cliente / mean_savings if mean_savings > 0 else 999
        roi     = (mean_savings / coste_cliente * 100) if coste_cliente > 0 else 0.0

        reduccion_kwh = mean_savings / precio_energia if precio_energia > 0 else 0
        kwh_m2_post   = (consumo_ajustado - reduccion_kwh) / max(area_total, 1)
        letra_post, _ = calificacion_energetica(max(kwh_m2_post, 10.0))

        inc_tasacion = incremento_tasacion(letra_actual, letra_post, precio_m2_zona, area_total, num_viviendas)

        # [NEW-3 v6] Emisiones CO₂ evitadas
        es_elec_post = imp["key"] in ("aerotermia", "paneles_solares", "vmc_recuperador",
                                      "ventanas_triple", "aislamiento_paredes", "aislamiento_cubierta")
        co2_reduccion = calcular_co2_reduccion(tipo_calefaccion, reduccion_kwh, es_elec_post)

        # Cuota financiada
        cuota_mes = ""
        if financiacion in ("Préstamo verde ICO", "BNPL / cuotas") and plazo > 0:
            tae = 0.035 if financiacion == "Préstamo verde ICO" else 0.049
            cm  = cuota_mensual(coste_cliente, plazo, tae)
            cuota_mes = f"{cm:,.0f} €/mes ({plazo}a)"

        # [NEW-2 v6] Semáforo de urgencia
        urgencia = urgencia_mejora(imp["key"], anio_const, rend_actual, letra_actual, payback)

        results.append({
            "Mejora":                   imp["name"],
            "Urgencia":                 urgencia,
            "Descripción":              imp["descripcion"],
            "Coste cliente (€)":        round(coste_cliente, 0),
            "Subvención (€)":           round(subvencion_eur, 0),
            "Beneficio empresa (€)":    round(beneficio_empresa, 0),
            "Ahorro anual medio (€)":   round(mean_savings, 0),
            "Ahorro P10 (€)":           round(p10_savings, 0),
            "Ahorro P90 (€)":           round(p90_savings, 0),
            "Payback (años)":           round(payback, 1),
            "ROI cliente (%)":          round(roi, 1),
            "CO₂ evitado (kg/año)":     round(co2_reduccion, 0),
            "Cert. post-reforma":       letra_post,
            "Incremento tasación (€)":  round(inc_tasacion, 0),
            "Cuota financiada":         cuota_mes,
            "Dentro presupuesto":       "✅" if coste_cliente <= budget else "❌",
            "_coste_raw":               coste_cliente,
            "_ahorro_raw":              mean_savings,
            "_beneficio_raw":           beneficio_empresa,
            "_letra_post":              letra_post,
            "_key":                     imp["key"],
        })

    results_df    = pd.DataFrame(results).sort_values("Payback (años)")
    result_lookup = {r["Mejora"]: r for r in results}
    return results_df, result_lookup, consumo_ajustado, kwh_m2, letra_actual, color_letra


# ─────────────────────────────────────────────────────────────────────────────
# PASO 6 — ANÁLISIS DE MEJORAS
# ─────────────────────────────────────────────────────────────────────────────
if paso == 6:
    st.subheader("Paso 6 · Análisis de mejoras")

    campos_req = {
        "tipo_inmueble":  "Tipo de inmueble (Paso 1)",
        "sombras":        "Sombras exteriores (Paso 3)",
        "cubierta_acceso":"Tipo de cubierta (Paso 3)",
        "fv_viable":      "Viabilidad fotovoltaica (Paso 3)",
    }
    campos_vacios = [desc for campo, desc in campos_req.items() if not st.session_state.get(campo)]
    if campos_vacios:
        st.warning(
            "⚠️ **Análisis con datos por defecto.** Campos sin completar: "
            + ", ".join(campos_vacios)
        )

    results_df, result_lookup, consumo_ajustado, kwh_m2, letra_actual, color_letra = ejecutar_calculo()

    area_total    = st.session_state.area_total
    precio_m2     = st.session_state.precio_m2_zona
    es_comunidad  = st.session_state.tipo_inmueble == "comunidad"
    num_viviendas = st.session_state.num_viviendas if es_comunidad else 1
    budget        = st.session_state.budget

    # — RESUMEN EJECUTIVO —
    st.markdown("#### 📌 Resumen ejecutivo del inmueble")
    col1, col2, col3, col4, col5 = st.columns(5)
    with col1:
        delta_pct = ((consumo_ajustado / st.session_state.consumo_base) - 1) * 100
        st.metric("Consumo declarado",  f"{st.session_state.consumo_base:,.0f} kWh/año")
        st.metric("Consumo ajustado",   f"{consumo_ajustado:,.0f} kWh/año", delta=f"{delta_pct:+.1f}%")
    with col2:
        st.metric("Intensidad energética", f"{kwh_m2:.0f} kWh/m²·año")
        st.markdown(
            f"<div style='font-size:2.2rem;font-weight:900;color:{color_letra};line-height:1'>"
            f"Cert. actual: {letra_actual}</div>", unsafe_allow_html=True,
        )
    with col3:
        viables = results_df[results_df["_coste_raw"] <= budget]
        st.metric("Mejoras en presupuesto",  f"{len(viables)} / {len(results_df)}")
        st.metric("Mejor payback posible",   f"{results_df['Payback (años)'].min()} años")
    with col4:
        if st.session_state.mostrar_margen_cliente:
            st.metric("Beneficio empresa (todo)", f"{results_df['Beneficio empresa (€)'].sum():,.0f} €")
        else:
            estudio_fee, descuento_fee, retenido_fee = coste_estudio_descuento()
            st.metric("Ingreso estudio", f"{estudio_fee:,.0f} €", f"{descuento_fee:,.0f} € descontables")
        st.metric("CO₂ evitado total",
                  f"{results_df['CO₂ evitado (kg/año)'].sum():,.0f} kg/año")
    with col5:
        valor_actual    = precio_m2 * area_total * num_viviendas
        mejor_tasacion  = results_df["Incremento tasación (€)"].max()
        st.metric("Valor actual estimado", f"{valor_actual:,.0f} €")
        st.metric("Incremento tasación (mejor)",
                  f"+{mejor_tasacion:,.0f} €",
                  delta=f"+{mejor_tasacion/valor_actual*100:.1f}%" if valor_actual > 0 else "")

    st.divider()

    # — TABLA COMPLETA —
    st.markdown("#### 📊 Análisis completo de mejoras")
    display_df = results_df.drop(columns=["_coste_raw", "_ahorro_raw", "_beneficio_raw",
                                          "_letra_post", "_key"])
    if not st.session_state.mostrar_margen_cliente and "Beneficio empresa (€)" in display_df.columns:
        display_df = display_df.drop(columns=["Beneficio empresa (€)"])
    st.dataframe(display_df, use_container_width=True)

    fuera = results_df[results_df["_coste_raw"] > budget]
    if not fuera.empty:
        st.warning(
            f"⚠️ {len(fuera)} mejoras superan el presupuesto ({budget:,.0f} €): "
            + ", ".join(fuera["Mejora"].tolist())
        )

    st.divider()

    # — MEJOR PROPUESTA COMERCIAL —
    viables_sorted = results_df[results_df["_coste_raw"] <= budget].sort_values("Payback (años)")
    best = viables_sorted.iloc[0] if not viables_sorted.empty else results_df.iloc[0]

    st.markdown(f"#### 💰 Mejor propuesta para cerrar venta: {best['Mejora']}")
    st.caption(best["Descripción"])

    col_m1, col_m2, col_m3, col_m4, col_m5, col_m6 = st.columns(6)
    col_m1.metric("Precio cliente",   f"{best['Coste cliente (€)']:,.0f} €")
    col_m2.metric("Subvención",       f"{best['Subvención (€)']:,.0f} €")
    col_m3.metric("Ahorro anual",     f"{best['Ahorro anual medio (€)']:,.0f} €/año")
    col_m4.metric("Payback",          f"{best['Payback (años)']} años")
    if st.session_state.mostrar_margen_cliente:
        col_m5.metric("Tu beneficio", f"{best['Beneficio empresa (€)']:,.0f} €")
    else:
        estudio_fee, descuento_fee, retenido_fee = coste_estudio_descuento()
        col_m5.metric("Estudio", f"{estudio_fee:,.0f} €", f"{descuento_fee:,.0f} € descontables")
    col_m6.metric("Sube tasación",    f"+{best['Incremento tasación (€)']:,.0f} €")

    if best["Cuota financiada"]:
        st.info(f"💳 **Opción financiada**: {best['Cuota financiada']}")

    recomendacion_op, riesgo_op, siguiente_paso = diagnostico_comercial(best, budget)
    estudio_fee, descuento_fee, retenido_fee = coste_estudio_descuento()
    st.info(
        f"**Diagnóstico comercial:** {recomendacion_op} · Riesgo {riesgo_op}. "
        f"{siguiente_paso}  \n"
        f"**Oferta de entrada:** estudio de viabilidad {estudio_fee:,.0f} €; "
        f"si ejecuta contigo se descuentan {descuento_fee:,.0f} € de la reforma."
    )

    cert_post = best["Cert. post-reforma"]
    _, color_post = calificacion_energetica(
        {"A": 15, "B": 45, "C": 75, "D": 110, "E": 155, "F": 210, "G": 260}.get(cert_post, 200)
    )

    col_arg, col_cert = st.columns([3, 1])
    with col_arg:
        ahorro_vida = best["Ahorro anual medio (€)"] * 20
        argumento   = (
            f"**\"{best['Mejora']}\"** tiene un coste neto de **{best['Coste cliente (€)']:,.0f} €** "
            f"tras **{best['Subvención (€)']:,.0f} € de subvención {st.session_state.ccaa}** "
            f"({st.session_state.nivel_renta.split('(')[0].strip()}).\n\n"
            f"Con un ahorro anual de **{best['Ahorro anual medio (€)']:,.0f} €**, recuperas la inversión "
            f"en **{best['Payback (años)']} años**. En 20 años: ahorro acumulado de **{ahorro_vida:,.0f} €**.\n\n"
            f"Su vivienda pasa de certificado **{letra_actual}** a **{cert_post}**, incrementando su valor "
            f"de tasación en aproximadamente **{best['Incremento tasación (€)']:,.0f} €** (Tinsa/IDAE 2024). "
            f"Además evita **{best['CO₂ evitado (kg/año)']:,.0f} kg CO₂/año**.\n\n"
            f"Este resultado es un preestudio de viabilidad. Para cerrar precio y alcance se requiere "
            f"visita técnica, facturas reales y presupuesto de colaboradores."
        )
        if best["Payback (años)"] < 6:
            st.success(argumento)
        elif best["Payback (años)"] < 12:
            st.warning(argumento)
        else:
            st.error(argumento + "\n\n**Recomendación:** combinar con otra actuación.")

    with col_cert:
        st.markdown(
            f"<div style='text-align:center;padding:1rem;background:#1a1a1a;border-radius:8px'>"
            f"<div style='color:#888;font-size:0.75rem'>ANTES</div>"
            f"<div style='font-size:3rem;font-weight:900;color:{color_letra}'>{letra_actual}</div>"
            f"<div style='color:#888;margin:0.5rem 0'>⬇</div>"
            f"<div style='color:#888;font-size:0.75rem'>DESPUÉS</div>"
            f"<div style='font-size:3rem;font-weight:900;color:{color_post}'>{cert_post}</div>"
            f"</div>",
            unsafe_allow_html=True,
        )

    # [NEW-4 v6] Botón copiar argumento de venta (WhatsApp/email)
    st.divider()
    st.markdown("#### 📲 Argumento listo para enviar (WhatsApp / email)")
    fin_txt = (
        f" Financiable en cuotas desde {best['Cuota financiada']}."
        if best["Cuota financiada"] else ""
    )
    texto_wa = (
        f"Hola, aquí tienes el resumen de tu propuesta de eficiencia energética:\n\n"
        f"✅ Actuación: {best['Mejora']}\n"
        f"💶 Coste neto: {best['Coste cliente (€)']:,.0f} € (subvención {best['Subvención (€)']:,.0f} € incluida)\n"
        f"💰 Ahorro anual: {best['Ahorro anual medio (€)']:,.0f} €/año\n"
        f"📅 Recuperas la inversión en: {best['Payback (años)']} años\n"
        f"🏠 Certificado energético: {letra_actual} → {cert_post}\n"
        f"📈 Sube el valor de tu vivienda: +{best['Incremento tasación (€)']:,.0f} €\n"
        f"🌿 CO₂ evitado: {best['CO₂ evitado (kg/año)']:,.0f} kg/año\n"
        f"📋 Estudio de viabilidad: {estudio_fee:,.0f} € ({descuento_fee:,.0f} € descontables si ejecutas la reforma con nosotros)\n"
        f"{fin_txt}\n\n"
        f"¿Avanzamos con visita técnica y presupuesto cerrado? Energy Reform Pro v7.0"
    )
    st.text_area("Copia y pega este texto:", value=texto_wa, height=220, key="texto_wa_output")

    st.divider()

    # — PROYECCIÓN 25 AÑOS —
    st.markdown("#### 📅 Proyección financiera a 25 años")
    # [NEW-5 v6] Inflación energética ajustable
    st.session_state.tasa_inflacion = st.slider(
        "Tasa de inflación energética (%/año)", 1, 8,
        int(st.session_state.tasa_inflacion), step=1, format="%d%%",
        help="Históricamente 3-4% en España. Ajústala según el contexto actual.",
    )
    inflacion   = st.session_state.tasa_inflacion / 100.0
    coste_best  = float(best["Coste cliente (€)"])
    ahorro_best = float(best["Ahorro anual medio (€)"])

    # [BUG-FIX-4 v6] Guarda explícita si ahorro es 0
    if ahorro_best > 0:
        rows_proj = []
        acum = 0.0
        for yr in range(1, 26):
            ahorro_yr = ahorro_best * ((1 + inflacion) ** (yr - 1))
            acum += ahorro_yr
            rows_proj.append({
                "Año": yr,
                "Ahorro anual (€)":   round(ahorro_yr),
                "Ahorro acumulado (€)": round(acum),
                "Balance neto (€)":   round(acum - coste_best),
            })
        proj_df   = pd.DataFrame(rows_proj)
        payback_yr = proj_df[proj_df["Balance neto (€)"] >= 0]["Año"]
        st.dataframe(
            proj_df.style.map(
                lambda v: "color: #27ae60" if isinstance(v, (int, float)) and v >= 0 else "color: #e74c3c",
                subset=["Balance neto (€)"],
            ),
            use_container_width=True, height=280,
        )
        if not payback_yr.empty:
            st.success(
                f"✅ El cliente recupera su inversión en el **año {int(payback_yr.min())}** "
                f"(inflación energética {st.session_state.tasa_inflacion}%/año)."
            )
    else:
        st.info("Ahorro calculado como 0 para esta mejora. Revisa el consumo y precio de energía.")

    st.divider()

    # — COMBINACIONES ÓPTIMAS con factor sinérgico —
    st.markdown("#### 🔀 Combinaciones óptimas dentro del presupuesto")
    MAX_COMBO_SIZE = 3
    combos: List[dict] = []
    for r in range(2, min(MAX_COMBO_SIZE + 1, len(results_df) + 1)):
        for combo in itertools.combinations(results_df["Mejora"].tolist(), r):
            coste_c  = sum(result_lookup[n]["_coste_raw"]   for n in combo)
            ahorro_c = sum(result_lookup[n]["_ahorro_raw"]  for n in combo)
            benef_c  = sum(result_lookup[n]["_beneficio_raw"] for n in combo)
            if coste_c <= budget and ahorro_c > 0:
                # [BUG-FIX-2 / NEW-1 v6] Factor sinérgico entre mejoras
                keys_combo = frozenset(result_lookup[n]["_key"] for n in combo)
                bonus = 0.0
                for par, b in BONUS_SINERGIA.items():
                    if par.issubset(keys_combo):
                        bonus += b
                ahorro_c_sinergico = ahorro_c * (1 + bonus)
                letras_c  = [result_lookup[n]["_letra_post"] for n in combo]
                orden_l   = ["A", "B", "C", "D", "E", "F", "G"]
                mejor_l_c = min(letras_c, key=lambda l: orden_l.index(l))
                inc_c     = incremento_tasacion(
                    letra_actual, mejor_l_c, st.session_state.precio_m2_zona, area_total, num_viviendas
                )
                combos.append({
                    "Combinación":            " + ".join([n.split("(")[0].strip() for n in combo]),
                    "Coste total (€)":        round(coste_c),
                    "Ahorro anual (€)":       round(ahorro_c_sinergico),
                    "Sinergia bonus":         f"+{bonus:.0%}" if bonus > 0 else "—",
                    "Payback combo (años)":   round(coste_c / ahorro_c_sinergico, 1),
                    "Cert. post":             mejor_l_c,
                    "Sube tasación (€)":      round(inc_c),
                    "Beneficio empresa (€)":  round(benef_c),
                })
    if combos:
        combos_df = pd.DataFrame(combos).sort_values("Payback combo (años)")
        st.dataframe(combos_df.head(10), use_container_width=True)
        st.caption("Top 10 combinaciones con mejor payback. Sinergia bonus: ahorro adicional por interacción entre medidas.")
    else:
        st.info("No hay combinaciones de ≥2 mejoras dentro del presupuesto.")

    st.divider()

    # — GRÁFICAS —
    st.markdown("#### 📈 Análisis gráfico")
    if plt is None:
        st.info("Instala `matplotlib` para ver las gráficas: `pip install matplotlib`.")
    else:
        fig, axes = plt.subplots(1, 4, figsize=(20, 5))
        fig.patch.set_facecolor("#0f0f0f")
        for ax in axes:
            ax.set_facecolor("#1a1a1a")
            ax.tick_params(colors="#aaaaaa", labelsize=8)
            for spine in ax.spines.values():
                spine.set_edgecolor("#333333")

        nombres_plot = results_df["Mejora"].str.split("(").str[0].str.strip()
        colores_bar  = ["#b8e04a" if v == "✅" else "#e05a4a" for v in results_df["Dentro presupuesto"]]
        err_low  = results_df["Ahorro anual medio (€)"] - results_df["Ahorro P10 (€)"]
        err_high = results_df["Ahorro P90 (€)"] - results_df["Ahorro anual medio (€)"]

        axes[0].barh(nombres_plot, results_df["Ahorro anual medio (€)"],
                     xerr=[err_low, err_high], color=colores_bar,
                     ecolor="#888888", capsize=3, error_kw={"linewidth": 0.8})
        axes[0].set_title("Ahorro anual (€) ± MC", color="#cccccc", fontsize=9)

        axes[1].barh(nombres_plot, results_df["Payback (años)"], color="#4a9ede")
        axes[1].axvline(10, color="#e8a020", linestyle="--", linewidth=1, alpha=0.7)
        axes[1].set_title("Payback (años) · línea 10a", color="#cccccc", fontsize=9)

        axes[2].barh(nombres_plot, results_df["Coste cliente (€)"], color="#7d5ba6")
        axes[2].set_title("Coste neto cliente (€)", color="#cccccc", fontsize=9)

        axes[3].barh(nombres_plot, results_df["CO₂ evitado (kg/año)"], color="#27ae60")
        axes[3].set_title("CO₂ evitado (kg/año)", color="#cccccc", fontsize=9)

        for ax in axes:
            for label in ax.get_yticklabels():
                label.set_color("#cccccc")
        fig.tight_layout()
        st.pyplot(fig, use_container_width=True)
        plt.close(fig)

    st.divider()

    # — PDF —
    st.markdown("#### 📄 Exportar propuesta comercial en PDF")
    try:
        from reportlab.platypus import (SimpleDocTemplate, Paragraph, Table,
                                        TableStyle, Spacer, Image as RLImage)
        from reportlab.lib.pagesizes import A4
        from reportlab.lib import colors
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.lib.units import cm

        def generar_pdf() -> bytes:
            buffer = io.BytesIO()
            doc = SimpleDocTemplate(buffer, pagesize=A4,
                                    rightMargin=2*cm, leftMargin=2*cm,
                                    topMargin=2*cm, bottomMargin=2*cm)
            styles     = getSampleStyleSheet()
            titulo_sty = ParagraphStyle("t", parent=styles["Heading1"], fontSize=18,
                                        textColor=colors.HexColor("#0F3460"), spaceAfter=6)
            sub_sty    = ParagraphStyle("s", parent=styles["Normal"],   fontSize=10,
                                        textColor=colors.HexColor("#555555"), spaceAfter=12)
            body_sty   = ParagraphStyle("b", parent=styles["Normal"],   fontSize=10,
                                        spaceAfter=8, leading=14)
            label_sty  = ParagraphStyle("l", parent=styles["Normal"],   fontSize=9,
                                        textColor=colors.HexColor("#0D7377"),
                                        fontName="Helvetica-Bold", spaceAfter=4)
            nota_sty   = ParagraphStyle("n", parent=styles["Normal"],   fontSize=7,
                                        textColor=colors.HexColor("#888888"), spaceAfter=4)

            story       = []
            nombre_cli  = st.session_state.nombre_cliente or "Sin identificar"

            if st.session_state.foto_propiedad:
                try:
                    img = RLImage(io.BytesIO(st.session_state.foto_propiedad), width=8*cm, height=5*cm)
                    img.hAlign = "LEFT"
                    story.append(img)
                    story.append(Spacer(1, 0.3*cm))
                except Exception:
                    pass

            story.append(Paragraph("Estudio de Viabilidad Energética y Financiera", titulo_sty))
            story.append(Paragraph(
                f"Cliente: {nombre_cli} · {st.session_state.ccaa} · "
                f"{st.session_state.nivel_renta.split('(')[0].strip()} · Energy Reform Pro v7.0",
                sub_sty,
            ))
            story.append(Spacer(1, 0.3*cm))

            story.append(Paragraph("Resumen del inmueble", label_sty))
            tipo_label = {
                "apartamento": "Apartamento / vivienda individual",
                "comunidad":   f"Comunidad de vecinos ({st.session_state.num_viviendas} viviendas)",
                "unifamiliar": "Vivienda unifamiliar",
                "local":       "Local / uso comercial",
            }.get(st.session_state.tipo_inmueble, "No especificado")

            rend              = rendimiento_real(st.session_state.tipo_calefaccion,
                                                 st.session_state.antiguedad_calefaccion)
            num_viviendas_pdf = st.session_state.num_viviendas if st.session_state.tipo_inmueble == "comunidad" else 1

            data_inmueble = [
                ["Parámetro", "Valor"],
                ["Tipo de inmueble",         tipo_label],
                ["Consumo actual (ajustado)", f"{consumo_ajustado:,.0f} kWh/año"],
                ["Certificado actual",        letra_actual],
                ["Intensidad energética",     f"{kwh_m2:.0f} kWh/m²·año"],
                ["Superficie útil",           f"{area_total} m²"],
                ["Valor estimado inmueble",
                 f"{precio_m2 * area_total * num_viviendas_pdf:,.0f} €"],
                ["Sistema de calefacción",
                 f"{st.session_state.tipo_calefaccion} ({st.session_state.antiguedad_calefaccion} años)"],
                ["Rendimiento real estimado", f"{rend:.0%}"],
                ["Sombras cubierta",          st.session_state.sombras or "no indicado"],
                ["Tipo de cubierta",          st.session_state.cubierta_acceso or "no indicado"],
                ["Zona climática",            st.session_state.zona_climatica],
                ["Subvención aplicada",
                 f"{calcular_subvencion(st.session_state.nivel_renta, st.session_state.ccaa, st.session_state.tipo_inmueble == 'comunidad'):.0%}"],
            ]
            t = Table(data_inmueble, colWidths=[9*cm, 7*cm])
            t.setStyle(TableStyle([
                ("BACKGROUND",    (0, 0), (-1, 0), colors.HexColor("#0F3460")),
                ("TEXTCOLOR",     (0, 0), (-1, 0), colors.white),
                ("FONTNAME",      (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE",      (0, 0), (-1, -1), 9),
                ("ROWBACKGROUNDS",(0, 1), (-1, -1), [colors.HexColor("#F4F8FF"), colors.white]),
                ("GRID",          (0, 0), (-1, -1), 0.3, colors.HexColor("#C5D8F0")),
                ("TOPPADDING",    (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ("LEFTPADDING",   (0, 0), (-1, -1), 8),
            ]))
            story.append(t)
            story.append(Spacer(1, 0.5*cm))

            story.append(Paragraph("Mejor actuación recomendada", label_sty))
            story.append(Paragraph(f"<b>{best['Mejora']}</b> — {best['Descripción']}", body_sty))

            subv_pct  = calcular_subvencion(st.session_state.nivel_renta, st.session_state.ccaa,
                                            st.session_state.tipo_inmueble == "comunidad")
            fin_row   = ["Opción de financiación", st.session_state.financiacion]
            if st.session_state.financiacion != "Pago contado" and best["Cuota financiada"]:
                fin_row[1] += f" · {best['Cuota financiada']}"

            data_propuesta = [
                ["Concepto", "Valor"],
                ["Coste neto para el cliente",
                 f"{best['Coste cliente (€)']:,.0f} €"],
                ["Subvención aplicada",
                 f"{best['Subvención (€)']:,.0f} € ({subv_pct:.0%} — {st.session_state.ccaa})"],
                ["Ahorro anual estimado",      f"{best['Ahorro anual medio (€)']:,.0f} €/año"],
                ["Rango MC (P10–P90)",
                 f"{best['Ahorro P10 (€)']:,.0f} – {best['Ahorro P90 (€)']:,.0f} €/año"],
                ["Retorno de la inversión",    f"{best['Payback (años)']} años"],
                ["Ahorro acumulado 20 años",   f"{best['Ahorro anual medio (€)'] * 20:,.0f} €"],
                ["CO₂ evitado",               f"{best['CO₂ evitado (kg/año)']:,.0f} kg/año"],
                ["Certificado antes → después", f"{letra_actual} → {best['Cert. post-reforma']}"],
                ["Incremento tasación estimado", f"+{best['Incremento tasación (€)']:,.0f} €"],
                fin_row,
            ]
            t2 = Table(data_propuesta, colWidths=[9*cm, 7*cm])
            t2.setStyle(TableStyle([
                ("BACKGROUND",    (0, 0), (-1, 0), colors.HexColor("#0D7377")),
                ("TEXTCOLOR",     (0, 0), (-1, 0), colors.white),
                ("FONTNAME",      (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE",      (0, 0), (-1, -1), 9),
                ("ROWBACKGROUNDS",(0, 1), (-1, -1), [colors.HexColor("#E1F5EE"), colors.white]),
                ("GRID",          (0, 0), (-1, -1), 0.3, colors.HexColor("#9FE1CB")),
                ("TOPPADDING",    (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ("LEFTPADDING",   (0, 0), (-1, -1), 8),
            ]))
            story.append(t2)
            story.append(Spacer(1, 0.5*cm))

            estudio_fee_pdf, descuento_fee_pdf, retenido_fee_pdf = coste_estudio_descuento()
            story.append(Paragraph("Condiciones comerciales del estudio", label_sty))
            data_honorarios = [
                ["Concepto", "Importe"],
                ["Estudio de viabilidad energética y financiera", f"{estudio_fee_pdf:,.0f} €"],
                ["Descuento si el cliente ejecuta la reforma con nosotros", f"-{descuento_fee_pdf:,.0f} €"],
                ["Importe retenido por análisis, coordinación y propuesta", f"{retenido_fee_pdf:,.0f} €"],
            ]
            th = Table(data_honorarios, colWidths=[9*cm, 7*cm])
            th.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#4A5568")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#CBD5E0")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.HexColor("#F7FAFC"), colors.white]),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
            ]))
            story.append(th)
            story.append(Spacer(1, 0.5*cm))

            story.append(Paragraph("Argumento de venta", label_sty))
            ahorro_vida_20 = best["Ahorro anual medio (€)"] * 20
            story.append(Paragraph(
                f"La actuación <b>{best['Mejora']}</b> tiene un coste neto de "
                f"<b>{best['Coste cliente (€)']:,.0f} €</b> tras aplicar "
                f"<b>{best['Subvención (€)']:,.0f} € de subvención</b> del programa PREE 5 Star / "
                f"Next Generation EU para {st.session_state.ccaa}. "
                f"Con un ahorro anual de <b>{best['Ahorro anual medio (€)']:,.0f} €</b>, la inversión "
                f"se recupera en <b>{best['Payback (años)']} años</b> y genera un ahorro acumulado "
                f"estimado de <b>{ahorro_vida_20:,.0f} €</b> en 20 años. "
                f"La vivienda pasa de certificado <b>{letra_actual}</b> a "
                f"<b>{best['Cert. post-reforma']}</b>, incrementando su valor estimado en "
                f"<b>{best['Incremento tasación (€)']:,.0f} €</b> (Tinsa/IDAE 2024). "
                f"Además evita <b>{best['CO₂ evitado (kg/año)']:,.0f} kg CO₂/año</b>.",
                body_sty,
            ))
            story.append(Spacer(1, 0.5*cm))
            story.append(Paragraph(
                "Nota: este documento es un preestudio comercial de viabilidad, no una certificación "
                "energética oficial ni una garantía de ahorro. Ahorros calculados con simulación Monte "
                "Carlo (1.000 iteraciones, distribución triangular). Subvención sujeta a convocatoria "
                "vigente y disponibilidad de fondos. El precio final requiere visita técnica, medición, "
                "alcance cerrado y presupuestos de colaboradores. Metodología IDAE · CTE-HE · RITE · "
                "RD 390/2021 · Energy Reform Pro v7.0",
                nota_sty,
            ))
            doc.build(story)
            return buffer.getvalue()

        col_pdf1, col_pdf2 = st.columns(2)
        with col_pdf1:
            if st.button("📄 Generar propuesta PDF", use_container_width=True):
                pdf_bytes = generar_pdf()
                guardar_analisis(
                    nombre    = st.session_state.nombre_cliente or "Sin nombre",
                    ccaa      = st.session_state.ccaa,
                    tipo      = st.session_state.tipo_inmueble or "—",
                    cert_pre  = letra_actual,
                    cert_post = best["Cert. post-reforma"],
                    coste     = float(best["Coste cliente (€)"]),
                    ahorro    = float(best["Ahorro anual medio (€)"]),
                    payback   = float(best["Payback (años)"]),
                    datos_json= {"zona": st.session_state.zona_climatica,
                                 "financiacion": st.session_state.financiacion,
                                 "version": "v7.0"},
                )
                st.session_state["_pdf_cache"] = pdf_bytes
                st.success("✅ PDF generado y guardado en historial de clientes.")

            if st.session_state.get("_pdf_cache"):
                nombre_pdf = st.session_state.nombre_cliente.replace(" ", "_") or "cliente"
                st.download_button(
                    label="⬇️ Descargar propuesta PDF",
                    data=st.session_state["_pdf_cache"],
                    file_name=f"propuesta_{nombre_pdf}_{letra_actual}_a_{best['Cert. post-reforma']}.pdf",
                    mime="application/pdf",
                    use_container_width=True,
                )

        with col_pdf2:
            st.markdown("##### 📧 Enviar al cliente por email")
            email_dest = st.text_input(
                "Email del cliente",
                value=st.session_state.email_cliente,
                placeholder="cliente@email.com",
                key="email_envio_pdf",
            )
            if st.button("📨 Enviar propuesta por email", use_container_width=True):
                if not email_dest:
                    st.warning("Introduce el email del cliente.")
                elif not validar_email(email_dest):
                    st.warning("El formato del email no es válido.")
                elif not st.session_state.get("_pdf_cache"):
                    st.warning("Primero genera el PDF.")
                else:
                    with st.spinner("Enviando..."):
                        ok = enviar_email(email_dest, st.session_state["_pdf_cache"],
                                          st.session_state.nombre_cliente or "cliente")
                    if ok:
                        st.success(f"✅ Propuesta enviada a **{email_dest}**")
                    else:
                        st.info(
                            "📋 **Email no configurado.** Crea `.streamlit/secrets.toml` con:\n"
                            "```\nsmtp_user = 'tu@gmail.com'\nsmtp_pass = 'app_password'\n"
                            "smtp_host = 'smtp.gmail.com'\nsmtp_port = 587\n```\n"
                            "Descarga el PDF y envíalo manualmente mientras tanto."
                        )

    except ImportError:
        st.warning("Para generar PDF: `pip install reportlab`")

    st.divider()

    # — CSV —
    export_df = results_df.drop(columns=["_coste_raw", "_ahorro_raw", "_beneficio_raw",
                                          "_letra_post", "_key"])
    export_df.insert(0, "Cliente", st.session_state.nombre_cliente)
    st.download_button(
        label="⬇️ Descargar análisis completo (.csv)",
        data=export_df.to_csv(index=False).encode("utf-8"),
        file_name=f"analisis_energetico_{st.session_state.nombre_cliente.replace(' ','_') or 'cliente'}.csv",
        mime="text/csv",
    )

    st.divider()
    col_nav1, col_nav2, col_nav3 = st.columns([1, 5, 1])
    with col_nav1:
        if st.button("← Atrás", use_container_width=True):
            paso_anterior(); st.rerun()
    with col_nav3:
        if st.button("Ver escenarios →", type="primary", use_container_width=True):
            paso_siguiente(); st.rerun()


# ─────────────────────────────────────────────────────────────────────────────
# PASO 7 — COMPARADOR DE 3 ESCENARIOS + EMBUDO COMERCIAL
# ─────────────────────────────────────────────────────────────────────────────
# Paso 7 continúa la cadena principal de pasos.
elif paso == 7:
    st.subheader("Paso 7 · Comparador de escenarios y modelo de negocio")

    results_df, result_lookup, consumo_ajustado, kwh_m2, letra_actual, color_letra = ejecutar_calculo()

    area_total     = st.session_state.area_total
    precio_m2      = st.session_state.precio_m2_zona
    budget         = st.session_state.budget
    es_comunidad   = st.session_state.tipo_inmueble == "comunidad"
    num_viviendas  = st.session_state.num_viviendas if es_comunidad else 1
    margen_empresa = st.session_state.margen_empresa

    tab_esc, tab_db = st.tabs(["🔀 Comparador de escenarios", "💼 Embudo comercial"])

    # ── TAB ESCENARIOS ──
    with tab_esc:
        st.markdown(
            "Compara automáticamente tres niveles de intervención. "
            "Úsalo como marco de decisión: mínimo viable, recomendado e integral."
        )
        viables_df = results_df[results_df["_coste_raw"] <= budget].sort_values("Payback (años)")

        if len(viables_df) == 0:
            st.error("No hay mejoras dentro del presupuesto. Aumenta el presupuesto en el paso 5.")
        else:
            esc_basico      = viables_df.iloc[0]
            mejor_combo_2   = None
            mejor_payback_2 = 999
            for combo in itertools.combinations(viables_df["Mejora"].tolist(), 2):
                coste_c  = sum(result_lookup[n]["_coste_raw"]  for n in combo)
                ahorro_c = sum(result_lookup[n]["_ahorro_raw"] for n in combo)
                # Aplicar sinergia al escenario medio
                keys_c = frozenset(result_lookup[n]["_key"] for n in combo)
                bonus_c = sum(b for par, b in BONUS_SINERGIA.items() if par.issubset(keys_c))
                ahorro_c_s = ahorro_c * (1 + bonus_c)
                if coste_c <= budget and ahorro_c_s > 0:
                    pb = coste_c / ahorro_c_s
                    if pb < mejor_payback_2:
                        mejor_payback_2 = pb
                        mejor_combo_2   = combo
                        _ahorro_medio_2 = ahorro_c_s

            coste_integral  = viables_df["_coste_raw"].sum()
            ahorro_integral = viables_df["_ahorro_raw"].sum()
            # Sinergia integral
            keys_int    = frozenset(viables_df["_key"].tolist())
            bonus_int   = sum(b for par, b in BONUS_SINERGIA.items() if par.issubset(keys_int))
            ahorro_integral_s = ahorro_integral * (1 + bonus_int)
            payback_integral  = coste_integral / ahorro_integral_s if ahorro_integral_s > 0 else 999
            orden_l     = ["A", "B", "C", "D", "E", "F", "G"]
            mejor_letra_int = min(viables_df["_letra_post"].tolist(), key=lambda l: orden_l.index(l))

            col1, col2, col3 = st.columns(3)

            def render_escenario(col, titulo, nombre, coste, ahorro, payback,
                                 letra_post, subv, inc_tas, badge_color):
                with col:
                    st.markdown(
                        f"<div style='background:{badge_color}20;border:1px solid {badge_color};"
                        f"border-radius:8px;padding:1rem;text-align:center'>"
                        f"<div style='font-size:0.75rem;color:{badge_color};font-weight:700;"
                        f"text-transform:uppercase'>{titulo}</div>"
                        f"<div style='font-size:1.1rem;font-weight:700;margin:0.5rem 0'>{nombre}</div>"
                        f"</div>",
                        unsafe_allow_html=True,
                    )
                    st.metric("Coste neto cliente",  f"{coste:,.0f} €")
                    st.metric("Subvención aplicada", f"{subv:,.0f} €")
                    st.metric("Ahorro anual",         f"{ahorro:,.0f} €/año")
                    st.metric("Payback",              f"{payback:.1f} años")
                    st.metric("Ahorro en 10 años",    f"{ahorro * 10:,.0f} €")
                    st.metric("Certificado resultado",f"{letra_actual} → {letra_post}")
                    st.metric("Incremento tasación",  f"+{inc_tas:,.0f} €")

            # Básico
            subv_b = result_lookup[esc_basico["Mejora"]]["Subvención (€)"]
            render_escenario(col1, "Básico", esc_basico["Mejora"],
                             esc_basico["_coste_raw"], esc_basico["_ahorro_raw"],
                             esc_basico["Payback (años)"], esc_basico["_letra_post"],
                             subv_b, esc_basico["Incremento tasación (€)"], "#1D9E75")

            # Recomendado
            if mejor_combo_2:
                coste_m  = sum(result_lookup[n]["_coste_raw"]  for n in mejor_combo_2)
                # [BUG-FIX-8 v6] Subvención recalculada desde result_lookup, no sumada de results_df
                subv_m   = sum(result_lookup[n]["Subvención (€)"] for n in mejor_combo_2)
                letras_m = [result_lookup[n]["_letra_post"] for n in mejor_combo_2]
                mejor_l_m = min(letras_m, key=lambda l: orden_l.index(l))
                inc_m    = incremento_tasacion(letra_actual, mejor_l_m, precio_m2, area_total, num_viviendas)
                nombre_m = " + ".join([n.split("(")[0].strip() for n in mejor_combo_2])
                render_escenario(col2, "Recomendado ⭐", nombre_m,
                                 coste_m, _ahorro_medio_2, mejor_payback_2,
                                 mejor_l_m, subv_m, inc_m, "#BA7517")
            else:
                with col2:
                    st.info("No hay combinación de 2 mejoras dentro del presupuesto.")

            # Integral
            subv_int = sum(result_lookup[n]["Subvención (€)"] for n in viables_df["Mejora"].tolist())
            render_escenario(col3, "Integral", f"{len(viables_df)} mejoras combinadas",
                             coste_integral, ahorro_integral_s, payback_integral,
                             mejor_letra_int, subv_int,
                             incremento_tasacion(letra_actual, mejor_letra_int,
                                                 precio_m2, area_total, num_viviendas),
                             "#185FA5")

            st.divider()
            st.info(
                "💡 **Estrategia de cierre:** presenta los 3 escenarios siempre. "
                "El básico hace que el medio parezca razonable. El integral hace que el medio "
                "parezca la opción equilibrada. Ajusta el lenguaje según presupuesto, urgencia y confianza."
            )

    # ── TAB EMBUDO COMERCIAL ──
    with tab_db:
        st.markdown(
            "Calcula el embudo premium: cobras el estudio antes de la obra, descuentas parte si ejecuta "
            "contigo y mantienes un modelo asset-light con colaboradores."
        )
        col_db1, col_db2 = st.columns(2)
        with col_db1:
            st.markdown("#### Configuración de la oferta")
            incluir_renders     = st.checkbox("Incluir renders 3D (antes/después)", value=True)
            incluir_simulacion  = st.checkbox("Incluir simulación energética detallada", value=True)
            incluir_tramitacion = st.checkbox("Incluir tramitación completa de subvenciones", value=True)
            incluir_memoria     = st.checkbox("Incluir memoria técnica para licencia/ayuda", value=False)
            num_esc_db          = st.selectbox("Número de escenarios analizados", [1, 2, 3], index=2)
        with col_db2:
            st.markdown("#### Estructura del estudio")
            precio_base  = float(st.session_state.honorario_estudio)
            extras = {
                "Renders 3D":                       (incluir_renders,     0.0),
                "Simulación energética detallada":  (incluir_simulacion,  0.0),
                "Tramitación subvenciones":         (incluir_tramitacion, 0.0),
                "Memoria técnica para licencia":    (incluir_memoria,     300.0),
            }
            precio_extra    = sum(v for _, (activo, v) in extras.items() if activo)
            precio_esc_ext  = (num_esc_db - 1) * 150.0
            precio_total_db = precio_base + precio_extra + precio_esc_ext
            for k, (activo, v) in extras.items():
                if activo:
                    st.markdown(f"- {k}: **{v:.0f} €**")
            if num_esc_db > 1:
                st.markdown(f"- {num_esc_db} escenarios (+{num_esc_db-1}): **{precio_esc_ext:.0f} €**")
            st.markdown(
                f"<div style='background:#0D7377;color:white;padding:1rem;border-radius:8px;"
                f"text-align:center;font-size:1.4rem;font-weight:700;margin-top:1rem'>"
                f"Precio estudio: {precio_total_db:,.0f} €</div>",
                unsafe_allow_html=True,
            )
            st.caption(
                f"Si ejecuta reforma contigo, se descuentan "
                f"{st.session_state.descuento_estudio_si_ejecuta:,.0f} € del proyecto."
            )

        st.divider()
        st.markdown("#### Proyección de ingresos del embudo")
        col_p1, col_p2, col_p3 = st.columns(3)
        informes_mes      = col_p1.number_input("Informes por mes", value=4, min_value=1, step=1)
        tasa_conv_obra    = col_p2.slider("% que luego hace obra contigo", 0, 100, 55, step=5)
        ticket_medio_obra = col_p3.number_input("Ticket medio de obra (€)", value=9500,
                                                min_value=1000, step=500)

        ingreso_retenido = max(precio_total_db - st.session_state.descuento_estudio_si_ejecuta, 0)
        ing_inf_mes   = informes_mes * ingreso_retenido
        ing_obra_mes  = informes_mes * (tasa_conv_obra / 100) * ticket_medio_obra * margen_empresa
        ing_total_mes = ing_inf_mes + ing_obra_mes

        mc1, mc2, mc3, mc4 = st.columns(4)
        mc1.metric("Ingreso retenido estudios/mes", f"{ing_inf_mes:,.0f} €")
        mc2.metric("Margen obras/mes",      f"{ing_obra_mes:,.0f} €")
        mc3.metric("Total ingresos/mes",    f"{ing_total_mes:,.0f} €")
        mc4.metric("Total ingresos/año",    f"{ing_total_mes * 12:,.0f} €")

        st.success(
            f"Con **{informes_mes} estudios/mes** a **{precio_total_db:,.0f} €**, reteniendo "
            f"**{ingreso_retenido:,.0f} €** cuando ejecutan contigo y sumando el margen de obra, "
            f"proyectas **{ing_total_mes:,.0f} €/mes**."
        )
        db_df = pd.DataFrame({
            "Precio estudio (€)":          [precio_total_db],
            "Descuento si ejecuta (€)":    [st.session_state.descuento_estudio_si_ejecuta],
            "Ingreso retenido por estudio (€)": [ingreso_retenido],
            "Estudios/mes":                [informes_mes],
            "Ingresos retenidos estudios/mes (€)": [ing_inf_mes],
            "Tasa conversión obra (%)":    [tasa_conv_obra],
            "Ingresos obras/mes (€)":      [round(ing_obra_mes)],
            "Total ingresos/mes (€)":      [round(ing_total_mes)],
            "Total ingresos/año (€)":      [round(ing_total_mes * 12)],
        })
        st.download_button(
            label="⬇️ Descargar resumen embudo comercial (.csv)",
            data=db_df.to_csv(index=False).encode("utf-8"),
            file_name="embudo_comercial_v7.csv",
            mime="text/csv",
        )

    st.divider()
    col_nav1, col_nav2, col_nav3 = st.columns([1, 5, 1])
    with col_nav1:
        if st.button("← Atrás", use_container_width=True):
            paso_anterior(); st.rerun()
    with col_nav3:
        if st.button("🔄 Nueva consulta", use_container_width=True):
            for k, v in defaults.items():
                st.session_state[k] = v
            st.rerun()

# ─────────────────────────────────────────
# FOOTER
# ─────────────────────────────────────────
st.divider()
st.caption(
    "⚡ Energy Reform Pro v7.0 · embudo premium de viabilidad energética y financiera · "
    "Metodología IDAE · CTE-HE · RITE · RD 390/2021 · RD 853/2021 (comunidades) · "
    "Tinsa/IDAE 2024 (tasación) · OMIE 2024 (tarifas PVPC) · PREE 5 Star + Next Gen EU · "
    "ICO Línea Eficiencia Energética · Índice costes regionales 2025 · 12 zonas climáticas CTE · "
    "CNMC 2024 (factor CO₂) · Estimaciones no garantizadas sin validación técnica"
)
