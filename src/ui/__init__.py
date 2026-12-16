"""Paquete de utilidades compartidas de UI para FinnBot (Streamlit).

API pública:
- `inject_base_css()`: inyecta el CSS base común.
- `ir_a_inicio()`: navega a la página principal (src/inicio.py).
- `data_path(nombre)`: resuelve rutas dentro de `data/` sin depender del CWD.
- `DATA_DIR`: Path del directorio de datos.
- `INICIO_PAGE`: nombre de la página de inicio para `st.switch_page`.
"""

from ui.navigation import DATA_DIR, INICIO_PAGE, data_path, ir_a_inicio
from ui.styles import inject_base_css

__all__ = [
    "DATA_DIR",
    "INICIO_PAGE",
    "data_path",
    "ir_a_inicio",
    "inject_base_css",
]
