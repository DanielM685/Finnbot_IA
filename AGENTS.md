# AGENTS.md

Guía canónica para agentes de IA que trabajen en este repositorio.
`CLAUDE.md` importa este archivo; cualquier regla nueva va aquí.

## Project Overview
FinnBot es el asesor financiero inteligente de Banco Serfinanza. FinnBot responde al instante con información oficial del banco, adapta cada respuesta al perfil del cliente y proporciona consejos financieros útiles. El sistema incluye múltiples agentes de IA para asesoría financiera oficial (FinnBot), asesoría de ahorros (Nova) y soporte interno para empleados (ServiGuía).

## Stack exacto (`requirements.txt`, versiones fijadas)
- **Python**: venv de referencia 3.12.3; `compileall` verificado en 3.14.0. Sin `setup.py` ni metadatos de empaquetado; `pyproject.toml` solo configura ruff/pytest (Bloque 10).
- **LLM**: Groq `llama-3.3-70b-versatile` vía `langchain-groq==1.1.2` (`ChatGroq`), SDK `groq==0.37.1`. Los agentes crean el cliente de forma perezosa con `_get_llm()` (ya no existe el atributo `llm`); los tests lo parchean y no requieren `GROQ_API_KEY`.
- **Framework**: `langchain==1.3.1`, `langchain-core==1.4.0` (prompt chaining manual; `langgraph` está instalado pero **no se usa**).
- **UI**: `streamlit==1.57.0` (multipágina), `pandas==3.0.3`, `altair==6.1.0`, `numpy==2.4.6`.
- **Config**: `python-dotenv==1.2.2` → `.env` con `GROQ_API_KEY` (no versionar).
- **Datos**: JSON en `data/` (default) o SQLite `data/finnbot.db` multiusuario (tablas de usuario particionadas por `user_key`; catálogo de productos común); sin base de datos externa.
- **Tooling de desarrollo (Bloque 10)**: `requirements-dev.txt`, `pyproject.toml` (solo configuración de ruff y pytest) y `tests/`.

## Comandos
Setup (PowerShell, desde la raíz del repo):
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pip install -r requirements-dev.txt
# crear .env con GROQ_API_KEY=...
```
> El `.venv` ya no se versiona (`.gitignore`). Si queda un `.venv` local creado en Linux/WSL (`pyvenv.cfg`: `home = /usr/bin`), en Windows está roto y hay que recrearlo.

Ejecución (los paths de datos se resuelven con `Path(__file__)`/`ui.navigation.data_path()`, no dependen del CWD):
- CLI con selección FinnBot/Nova: `python src/main.py` (pide usuario demo al arrancar; `cambiar` cambia de agente, `usuario`/`usuarios` cambia de perfil y `salir` termina)
- App Streamlit: `streamlit run src/inicio.py`
- Backend de datos alternativo: `$env:FINNBOT_DATA_BACKEND="sqlite"` (default `json`; el CLI lo lee al iniciar y lo muestra)

Verificación (desde la raíz):
- Sintaxis de todo `src/`: `python -m compileall -q src`
- Tests (Bloque 10; offline porque parchean `_get_llm()`, no requieren `GROQ_API_KEY`): `python -m pytest -q tests`
- Linter (Bloque 10): `python -m ruff check src tests`
- Auto-checks manuales por módulo: `python src/transactions.py`, `python src/user_context.py`, `python src/knowledge.py`

## Arquitectura resumida
- **Dos modos**: CLI (`src/main.py`) y Streamlit (`src/inicio.py`) comparten los agentes de `src/`.
- **Agentes**: `src/agent.py` (FinnBot), `src/savings_agent.py` (Nova), `src/employee_agent.py` (ServiGuía, solo `data/employee_guide.json`). `_set_rutas` aplica `set_user(...)` en cada turno para respetar el usuario demo activo. El LLM se crea de forma perezosa con `_get_llm()` (sin `GROQ_API_KEY`, importar no falla; invocar lanza un error explícito). La guía interna se cachea por `mtime` (`_leer_guia` con `lru_cache`; `recargar_guia()` fuerza recarga).
- **Capa de compatibilidad**: `src/transactions.py`, `src/user_context.py`, `src/knowledge.py` conservan la API histórica (`load_transactions`, `load_context`, `get_product_context`, ...) y delegan en repositorios. `transactions.set_user(context_file=None, transactions_file=None)` y `user_context.set_user(...)` seleccionan el usuario activo por hilo/sesión mediante `ContextVar` (sin argumentos se vuelve a los archivos por defecto; aceptan nombres o rutas de `demo_users.json`). También exponen `set_data_dir()`, `set_backend()` y `get_backend()`; `knowledge.py` gestiona el catálogo común con `set_data_dir()`/`set_backend()`.
- **Data access** (`src/data_access/`): patrón Repository con `base_repository.py` (Protocols, `resolve_data_file`, `user_key_for`), `json_repositories.py`, `sqlite_repositories.py`, `cache.py` (`SimpleCache` con namespace por usuario y TTL de 15–60 s) y `repository_factory.py` (`get_repositories(backend=..., data_dir=..., context_file=..., transactions_file=...)` y `DEFAULT_DATA_DIR` anclado al proyecto). SQLite es multiusuario: cada usuario se identifica por un `user_key` (ruta de su JSON relativa a `data_dir`), sus filas se siembran desde su JSON la primera vez y el catálogo de productos es común; las bases monousuario antiguas se migran al `user_key` por defecto.
- **UI compartida** (`src/ui/`): `styles.py` expone `inject_base_css()` con el CSS base común; `navigation.py` expone `ir_a_inicio()` (usa la ruta válida `st.switch_page("inicio.py")`) y `data_path()` (ancla a `data/` sin depender del CWD); `__init__.py` reexporta la API. `inicio.py` y las 4 páginas usan estos helpers y conservan solo sus estilos propios.
- **Streamlit**: `src/inicio.py` (rol + 3 usuarios demo de `data/demo_users.json`) → `src/pages/3_clientes.py` (dashboard) → `src/pages/1_chatbot.py` (FinnBot) / `2_reportes.py` (Nova); `src/pages/4_empleados.py` (rol empleado). Los chats pasan las rutas de contexto/transacciones del usuario seleccionado a los agentes.
- **Datos**: `data/demo_users.json` mapea cada usuario a su `user_context*.json` y `transactions*.json`; `data/products.json` (catálogo) y `data/employee_guide.json` (guía interna).

## Convenciones
- UI, prompts y mensajes en español; el código puede mezclar español/inglés (mantener el estilo del archivo que se edite).
- Montos: formato `X COP` (sin `$`, separador de miles con punto, ej. `3.200.000 COP`) en respuestas de agentes y dashboard (`_fmt_cop` en `pages/3_clientes.py`); reemplaza la convención anterior `$3.200.000`. Los prompts piden `COP` explícito y los agentes normalizan la salida quitando `$`/backticks y aplicando la regex de post-procesado (ver "Deuda conocida").
- Respuestas de agentes en texto plano: sin markdown, sin tablas, sin LaTeX (los prompts lo exigen explícitamente).
- Acceso por rol con `st.session_state.rol` (`"cliente"` / `"empleado"`) y guardas al inicio de cada página. `src/inicio.py` es la pantalla pública de selección de rol y no lleva guarda.
- Historial de chat en `st.session_state`, con claves por usuario (`f"historial_finnbot_{ctx_path}"`, `lc_history_*`); formato LangChain = lista de tuplas `("human", ...)` / `("ai", ...)`.
- Acceso a datos: usar `transactions.py` / `user_context.py` / `knowledge.py` o `get_repositories()`. **No** leer/escribir JSON directamente desde agentes o páginas nuevas.
- Inyección de dependencias: `set_data_dir()` / `set_backend()` / `set_user(...)` o `get_repositories(backend=..., data_dir=..., context_file=..., transactions_file=...)`; los paths de datos se derivan de `Path(__file__).parent.parent / "data"` o `ui.navigation.data_path()`.
- CSS y navegación: llamar a `ui.styles.inject_base_css()` al inicio de cada página; el CSS común ya no está duplicado y cada página conserva solo sus estilos propios. Usar `ui.navigation.ir_a_inicio()` / `data_path()` en lugar de rutas relativas al CWD o `st.switch_page` hardcodeados.

## Zonas críticas protegidas
- `data/*.json` (esquema `usuario`, `productos_activos`, `resumen_financiero`, `alertas`; transacciones con `id`, `fecha`, `hora`, `tipo`, `comercio`, `categoria`, `monto`, `canal`, `estado`, `cuotas`). Cambiar el esquema rompe agentes, dashboard y seeds de SQLite.
- Prompts de sistema en `agent.py:118-153`, `savings_agent.py:192-210`, `employee_agent.py:194-220`: reglas de negocio (cupo disponible = `cupo_total - saldo_actual`, formato de moneda `X COP`, concisión, confidencialidad de la guía interna).
- Guardas de acceso: `pages/1_chatbot.py:107-111`, `pages/2_reportes.py:97-101`, `pages/3_clientes.py:26-30`, `pages/4_empleados.py:132-136`. No relajar.
- `src/data_access/repository_factory.py`: contrato de backends y `DEFAULT_DATA_DIR`; los Protocols de `base_repository.py` (y `resolve_data_file`/`user_key_for`) definen la API que consumen los agentes.
- `.env` / `GROQ_API_KEY`: nunca commitear ni imprimir claves. `.gitignore` cubre `.env`, `venv`, `.venv`, `data/finnbot.db`, `__pycache__/`, `*.pyc` y `.streamlit/`.

## Deuda conocida
Ver `AUDIT.md`. Deuda vigente a no tocar a ciegas:
- **Limitación de la regex de `COP`**: los tres agentes aplican el mismo post-procesado (`agent.py:163-165`, `savings_agent.py:220-222`, `employee_agent.py:230-232`): quitan `$` y backticks y luego usan `re.sub(r'\b(\d{1,3}(?:\.\d{3})+)\b(?!\.\d|\s*COP\b)', r'\1 COP', texto)`. La regex añade ` COP` a cualquier secuencia de 1–3 dígitos seguida de uno o más grupos de `.` + 3 dígitos, delimitada por `\b` y no seguida de `.`+dígito ni de `COP` (con espacios opcionales); no distingue montos de otros números (p. ej. una cédula `1.234.567.890` pasaría a `1.234.567.890 COP`).
- Los formateadores internos `_fmt` de `transactions.py`, `user_context.py`, `agent.py` y `savings_agent.py` aún anteponen `$` en el contexto que reciben los prompts; el post-procesado de los agentes elimina `$` en la respuesta final.
- `FINNBOT_DATA_BACKEND` es la única palanca para elegir backend (se lee en la factory/CLI; no hay selector en la UI ni prompt interactivo en el CLI).
