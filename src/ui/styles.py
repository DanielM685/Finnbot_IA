"""Estilos base compartidos de la UI Streamlit de FinnBot.

Contiene el CSS común (duplicado) presente en `src/inicio.py` y en
`src/pages/1_chatbot.py`, `2_reportes.py`, `3_clientes.py`, `4_empleados.py`.

Uso recomendado (desde `src/inicio.py` o desde `src/pages/*.py`):

    import sys
    from pathlib import Path

    # Asegurar que src/ esté en sys.path (raíz de imports del proyecto)
    SRC_DIR = Path(__file__).resolve().parent          # desde src/inicio.py
    # SRC_DIR = Path(__file__).resolve().parent.parent  # desde src/pages/*.py
    if str(SRC_DIR) not in sys.path:
        sys.path.insert(0, str(SRC_DIR))

    from ui.styles import inject_base_css
    inject_base_css()

Nota: los estilos propios de cada página (tarjetas, chat bubbles, métricas,
botones con acento específico, etc.) deben permanecer en cada página.
Este módulo solo inyecta la base común para no cambiar el aspecto visual.
"""

from __future__ import annotations

# CSS base común identificado por comparación de:
# - src/inicio.py
# - src/pages/1_chatbot.py
# - src/pages/2_reportes.py
# - src/pages/3_clientes.py
# - src/pages/4_empleados.py
#
# Reglas con variación menor entre páginas (se usa la versión mayoritaria):
# - [data-testid="stHeader"]: fondo #111827 en 4/5 páginas (inicio usa #0B1120).
# - [data-testid="block-container"]: padding 1.5rem 2rem en 4/5 páginas
#   (inicio usa 3rem 2rem). Cada página puede sobreescribir con su propio bloque.
BASE_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Syne:wght@400;600;700;800&family=DM+Sans:wght@300;400;500&display=swap');

/* Fondo general */
[data-testid="stAppViewContainer"] { background: #0B1120 !important; }
[data-testid="stHeader"] { background: #111827 !important; border-bottom: 1px solid #2a3a52; }
[data-testid="block-container"] { background: #0B1120; padding: 1.5rem 2rem; }

/* Tipografía base */
html, body, [class*="css"] { font-family: 'DM Sans', sans-serif !important; color: #E8EDF5 !important; }

/* Divider */
hr { border-color: #2a3a52 !important; }
</style>
""".strip()


def inject_base_css() -> None:
    """Inyecta el CSS base común de FinnBot en la página Streamlit actual.

    Debe llamarse una vez al inicio de cada página/app, antes del contenido,
    idealmente justo después de `st.set_page_config(...)`.

    No retorna valor. Efecto secundario: renderiza un bloque <style> vía
    `st.markdown(..., unsafe_allow_html=True)`.
    """
    import streamlit as st  # import local para no romper imports fuera de Streamlit

    st.markdown(BASE_CSS, unsafe_allow_html=True)
