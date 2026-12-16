"""Helpers de navegación y rutas de datos para la UI Streamlit de FinnBot.

Este módulo centraliza:
- La navegación segura a la pantalla de inicio (ruta válida para Streamlit).
- La resolución de rutas de datos (data/) sin depender del CWD.

Contexto de rutas en Streamlit:
- `st.switch_page` espera una ruta relativa al archivo principal de la app
  (el script pasado a `streamlit run ...`), que en este proyecto es
  `src/inicio.py`. Por eso la página de inicio se navega como "inicio.py".

Uso recomendado (desde `src/inicio.py`):

    import sys
    from pathlib import Path

    SRC_DIR = Path(__file__).resolve().parent
    if str(SRC_DIR) not in sys.path:
        sys.path.insert(0, str(SRC_DIR))

    from ui.navigation import ir_a_inicio, data_path

Uso recomendado (desde `src/pages/*.py`):

    import sys
    from pathlib import Path

    SRC_DIR = Path(__file__).resolve().parent.parent  # apunta a src/
    if str(SRC_DIR) not in sys.path:
        sys.path.insert(0, str(SRC_DIR))

    from ui.navigation import ir_a_inicio, data_path

    # Ejemplo:
    # ir_a_inicio()  # vuelve a src/inicio.py
    # path = data_path("demo_users.json")  # <repo>/data/demo_users.json
"""

from __future__ import annotations

from pathlib import Path

# src/ui/navigation.py -> parents[0]=ui, [1]=src, [2]=raíz del repo
DATA_DIR = Path(__file__).resolve().parent.parent.parent / "data"

# Nombre de la página principal relativo al entrypoint (src/inicio.py).
# Las páginas en src/pages/ deben usar esta misma ruta.
INICIO_PAGE = "inicio.py"


def data_path(nombre: str) -> Path:
    """Devuelve la ruta absoluta a un archivo dentro de `data/`.

    Args:
        nombre: Nombre o ruta relativa dentro de `data/` (por ejemplo,
            "demo_users.json" o "user_context.json").

    Returns:
        Path absoluto al recurso dentro del directorio de datos del repo.

    Esta función no depende del CWD, por lo que funciona igual al ejecutar
    `streamlit run src/inicio.py` desde la raíz o desde otro directorio.
    """
    return DATA_DIR / nombre


def ir_a_inicio() -> None:
    """Navega a la página de inicio de la app Streamlit.

    Usa `st.switch_page` con una ruta válida relativa al script principal
    (`src/inicio.py`). Reemplaza los usos inválidos previos como
    "src/pages/inicio.py" o "../src/inicio.py" desde páginas.

    Nota: `st.switch_page` detiene la ejecución del script actual (lanza una
    excepción interna de Streamlit), por lo que no debe esperarse código
    posterior a esta llamada.
    """
    import streamlit as st  # import local para no romper imports fuera de Streamlit

    st.switch_page(INICIO_PAGE)
