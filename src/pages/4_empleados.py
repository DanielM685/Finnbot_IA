import sys
from pathlib import Path

import streamlit as st

# Asegurar que src/ estÃ© en el path para importar ui.* y agentes
SRC_DIR = Path(__file__).resolve().parent.parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from employee_agent import ask_employee_agent
from ui.styles import inject_base_css
from ui.navigation import ir_a_inicio


st.set_page_config(page_title="FinnBot - Banco Serfinanza", layout="wide")

inject_base_css()


_SELECTORES_FONDO_INFERIOR = [
    '[data-testid="stBottomBlockContainer"]',
    '[data-testid="stChatInput"]',
    '[data-testid="stBottomBlockContainer"] [data-testid="stElementContainer"]',
]


def _css_fondo_inferior(selectores: list[str]) -> str:
    """Genera reglas CSS repetidas para el fondo inferior del chat."""
    return "\n".join(
        f"{selector} {{\n    background: #0B1120 !important;\n}}"
        for selector in selectores
    )


# â”€â”€ CSS propio de la pÃ¡gina (el comÃºn ya estÃ¡ en inject_base_css) â”€â”€â”€â”€â”€â”€â”€â”€â”€
st.markdown(
    f"""
<style>
/* TipografÃ­a */
h1 {{ font-family: 'Syne', sans-serif !important; font-size: 1.7rem !important; font-weight: 700 !important; color: #E8EDF5 !important; }}

/* BotÃ³n volver */
.stButton > button {{
    background: transparent !important;
    border: 1px solid #2a3a52 !important;
    color: #7A90AA !important;
    font-family: 'Syne', sans-serif !important;
    font-size: 11px !important;
    letter-spacing: 1px !important;
    text-transform: uppercase !important;
    border-radius: 3px !important;
}}
.stButton > button:hover {{
    border-color: #818CF8 !important;
    color: #818CF8 !important;
}}

/* Burbuja del asistente */
[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarAssistant"]) {{
    background: #13112a !important;
    border: 1px solid rgba(129,140,248,0.2) !important;
    border-radius: 12px !important;
    padding: 12px 16px !important;
    color: #E8EDF5 !important;
}}

/* Burbuja del usuario */
[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) {{
    background: rgba(96,165,250,0.08) !important;
    border: 1px solid rgba(96,165,250,0.2) !important;
    border-radius: 12px !important;
    padding: 12px 16px !important;
    color: #E8EDF5 !important;
}}

/* Todo el texto dentro del chat en blanco */
[data-testid="stChatMessage"] p,
[data-testid="stChatMessage"] span,
[data-testid="stChatMessage"] li,
[data-testid="stChatMessage"] strong,
[data-testid="stChatMessage"] em,
[data-testid="stChatMessage"] code {{
    color: #E8EDF5 !important;
}}

/* Avatar de FinnBot */
[data-testid="stChatMessageAvatarAssistant"] {{
    background: rgba(129,140,248,0.12) !important;
    border: 1px solid #818CF8 !important;
    color: #818CF8 !important;
}}

/* Avatar del usuario */
[data-testid="stChatMessageAvatarUser"] {{
    background: rgba(96,165,250,0.15) !important;
    border: 1px solid #60A5FA !important;
    color: #60A5FA !important;
}}

/* Input del chat */
[data-testid="stChatInput"] textarea {{
    background: #1e2d42 !important;
    border: 1px solid #2a3a52 !important;
    color: #E8EDF5 !important;
    font-family: 'DM Sans', sans-serif !important;
    border-radius: 6px !important;
}}
[data-testid="stChatInput"] textarea:focus {{
    border-color: #818CF8 !important;
    box-shadow: none !important;
}}
[data-testid="stChatInput"] textarea::placeholder {{ color: #4A5F78 !important; }}

/* BotÃ³n enviar del chat */
[data-testid="stChatInput"] button {{
    background: #0B1120 !important;
    color: #818CF8 !important;
    border-color: #818CF8 !important;
}}

{_css_fondo_inferior(_SELECTORES_FONDO_INFERIOR)}

/* Spinner */
[data-testid="stSpinner"] {{ color: #818CF8 !important; }}
</style>
""",
    unsafe_allow_html=True,
)


if "rol" not in st.session_state or st.session_state.rol != "empleado":
    st.error("⚠️ Acceso denegado. Esta sección es exclusiva para empleados.")
    if st.button("Ir a la PÃ¡gina de Inicio", use_container_width=True):
        ir_a_inicio()
    st.stop()  # <-- Detiene todo el cÃ³digo de abajo para que no puedan ver nada

# --- BOTÃ“N VOLVER ---
if st.button("â¬…ï¸ Volver al Inicio"):
    ir_a_inicio()

st.title("FinnBot IA â€” Banco Serfinanza ðŸ¤–")

# --- INICIALIZAR ESTADO ---

if "historial" not in st.session_state:
    st.session_state.historial = [
        {
            "role": "assistant",
            "content": "¡Hola, Soy FinnBot, tu asesor de finanzas 💚 Estoy aquí para ayudarte. ¿En qué te puedo ayudar hoy?",
        }
    ]

if "history" not in st.session_state:
    st.session_state.history = []  # formato LangChain: [("human", ...), ("ai", ...)]

# --- MOSTRAR HISTORIAL ---
for mensaje in st.session_state.historial:
    with st.chat_message(mensaje["role"]):
        st.write(mensaje["content"])


# --- ENTRADA DEL USUARIO ---
if prompt := st.chat_input("Escribe tu mensaje aquÃ­..."):
    # Mostrar mensaje del usuario
    with st.chat_message("user"):
        st.write(prompt)
    st.session_state.historial.append({"role": "user", "content": prompt})

    # Llamar al agente con el historial LangChain
    with st.chat_message("assistant"):
        with st.spinner("FinnBot estÃ¡ pensando..."):
            respuesta = ask_employee_agent(prompt, st.session_state.history)
        st.write(respuesta)

    st.session_state.historial.append({"role": "assistant", "content": respuesta})

    # Actualizar historial LangChain para la prÃ³xima llamada
    st.session_state.history.append(("human", prompt))
    st.session_state.history.append(("ai", respuesta))

