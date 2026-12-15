# AUDIT.md — FinnBot IA

Fecha: 2026-12-15 · Alcance: configuración raíz + `src/` (sin `.venv`, sin inspeccionar datos de negocio).
Verificación: `python -m compileall -q src` (Python 3.14.0), revisión estática y smoke test de `src/data_access`.

## 1. Puntos de entrada y flujo principal
- **CLI** — `python src/main.py`: muestra alertas (`user_context.load_context()`), selector FinnBot/Nova, REPL con `salir` y `cambiar` (reinicia historial).
- **Web** — `streamlit run src/inicio.py`: pantalla de rol → `pages/4_empleados.py` (empleado) o selección de 3 usuarios demo (`data/demo_users.json`) → `pages/3_clientes.py`.
- **Páginas** — `3_clientes.py` (dashboard: métricas, salud financiera, alertas, productos, dona Altair), `1_chatbot.py` (FinnBot), `2_reportes.py` (Nova), `4_empleados.py` (ServiGuía).
- **Flujo de datos** — página → `agent.py` / `savings_agent.py` / `employee_agent.py` → `transactions.py` + `user_context.py` + `knowledge.py` → `data_access.get_repositories()` → JSON (`data/`, default) o SQLite (`data/finnbot.db`).
- **Prompt de FinnBot** (`agent.py:110-145`): perfil + alertas + resumen 30 días + historial completo + catálogo filtrado por la consulta.

## 2. Funcionalidades completas
- CLI dual FinnBot/Nova con cambio de agente en caliente y alertas iniciales.
- Selección de rol y de usuario demo; dashboard cliente con métricas, progreso de deuda/ahorro, tarjetas de productos y gráfico agrupable por categoría/canal/tipo/estado/ciudad.
- Chat FinnBot, chat Nova y asistente interno de empleados (búsqueda por palabras clave en `data/employee_guide.json` + detección de intención plantilla/proceso/política).
- Capa de datos con Repository + caché TTL y dos backends. Smoke test: `json` y `sqlite` devuelven 30 transacciones, 25 productos y el mismo usuario.
- Historial de conversación aislado por usuario en `st.session_state` (`historial_*`, `lc_history_*`).

## 3. Flujos incompletos, botones muertos y TODO
- **CRÍTICO — el chat ignora el usuario demo.** `agent.py:96-102` y `savings_agent.py:137-157` (`_set_rutas`) asignan `_TXN_PATH` / `_CTX_PATH`, pero `transactions.py` y `user_context.py` cargan vía repositorio con `data_dir` por defecto (`transactions.py:76-81` expone `_TXN_PATH` solo como lectura). Verificado: pidiendo `user_context_valentina.json` se obtiene "Laura Camila Ríos Herrera". El dashboard sí muestra a Valentina/Carlos → chat y dashboard se contradicen. Solución: `transactions.set_data_dir(...)` / repositorio por usuario (no existe hoy un mecanismo por archivo).
- **Botones muertos de navegación** (`StreamlitAPIException: Could not find page`):
  - `src/pages/1_chatbot.py:111` → `st.switch_page("src/pages/inicio.py")` (no existe; sería `inicio.py`).
  - `src/pages/2_reportes.py:103` → misma ruta inválida.
  - `src/pages/3_clientes.py:16` → `st.switch_page("../src/inicio.py")` (resuelve fuera de `src/`).
  - `src/pages/4_empleados.py:133` y `:138` → misma ruta `../src/inicio.py`.
- `src/app.py`: archivo vacío (2 bytes), entrada muerta.
- `src/user_context.json`: copia huérfana (22 líneas) que ningún módulo lee; el contexto real vive en `data/`.
- `src/pages/4_empleados.py:6` inserta `src/pages` en `sys.path` (no `src/`); solo funciona porque Streamlit añade el dir del script principal.
- `PLAN_MEJORA.md` ejecutado a medias: la capa `data_access` existe y los 3 módulos delegan en ella, pero (a) los agentes no usan `set_data_dir`/`set_backend`, (b) no hay tests, (c) el backend SQLite es mono-usuario (`usuario` con `CHECK (id = 1)` en `sqlite_repositories.py:217-227`), así que no soporta los 3 perfiles demo.
- Sin TODOs literales en `src/`, pero `FINNBOT_DATA_BACKEND` es la única palanca de configuración y no se expone en UI ni CLI.

## 4. Deuda técnica crítica y estado de linter/compilación
- **Compilación: OK.** `python -m compileall -q src` → 0 errores.
- **No hay linter, tests ni build**: sin `pyproject.toml`, ruff, flake8, pytest ni CI. El único chequeo automatizable es `compileall`.
- **Bloqueo de arranque**: no existe `.env` y `GROQ_API_KEY` no está en el entorno; `ChatGroq(api_key=None)` en `agent.py:33`, `savings_agent.py:33` y `employee_agent.py:16` impide importar los agentes.
- **Entorno roto**: `.venv` es un venv Linux/WSL (`pyvenv.cfg`: `home = /usr/bin`) y no ejecuta en Windows; el Python 3.14 del sistema no tiene `langchain_groq` ni `streamlit` instalados. Hay que recrear el venv.
- **Higiene de repo**: 11.296 archivos de `.venv/**` y 4.535 `__pycache__/*.pyc` están versionados (`.gitignore` solo cubre `.env`, `venv`, `.venv`, `data/finnbot.db`). Falta `__pycache__/`, `*.pyc`, `.streamlit/`.
- **Imports/variables sin uso** (detectados con AST): `src/agent.py:3` `json`; `src/employee_agent.py:2` `sys`; `src/pages/4_empleados.py:9` `load_context`; `src/data_access/base_repository.py:13` `date`, `:14` `Iterable`; `src/data_access/json_repositories.py:14` `Any`, `:108` `target`. `import re` duplicado dentro de funciones: `agent.py:155`, `savings_agent.py:212`, `employee_agent.py:209`.
- **Errores silenciados**: 6 `except Exception:` desnudos en `sqlite_repositories.py:400,428,460,513,540,611` (devuelven `False` sin log).
- **Contradicción de formato monetario**: los prompts exigen `$X.XXX.XXX`, pero los agentes borran el `$` y añaden ` COP` (`agent.py:156-157`, `savings_agent.py:213-214`, `employee_agent.py:210-211`); el dashboard usa coma (`3_clientes.py:178-181`). Viola la convención documentada.
- **Rendimiento**: `employee_agent.py:25-27` relee y parsea 51 KB de guía en cada mensaje (`_buscar_entradas`); `agent.py:44-70` reconstruye el historial completo en cada turno.
- **Duplicación**: ~100 líneas de CSS idénticas en `inicio.py` y las 4 páginas; `4_empleados.py:105-119` repite el mismo selector tres veces.
- **Rutas relativas al CWD**: `inicio.py:184` y `pages/1_chatbot.py:128`, `pages/3_clientes.py:20-21,130-139` abren `data/...`; cualquier ejecución fuera de la raíz falla.
