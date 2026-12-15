# AGENTS.md

Guía canónica para agentes de IA que trabajen en este repositorio.
`CLAUDE.md` importa este archivo; cualquier regla nueva va aquí.

## Project Overview
FinnBot es el asesor financiero inteligente de Banco Serfinanza. FinnBot responde al instante con información oficial del banco, adapta cada respuesta al perfil del cliente y proporciona consejos financieros útiles. El sistema incluye múltiples agentes de IA para asesoría financiera oficial (FinnBot), asesoría de ahorros (Nova) y soporte interno para empleados (ServiGuía).

## Stack exacto (`requirements.txt`, versiones fijadas)
- **Python**: venv de referencia 3.12.3; `compileall` verificado en 3.14.0. No hay `pyproject.toml` ni `setup.py`.
- **LLM**: Groq `llama-3.3-70b-versatile` vía `langchain-groq==1.1.2` (`ChatGroq`), SDK `groq==0.37.1`.
- **Framework**: `langchain==1.3.1`, `langchain-core==1.4.0` (prompt chaining manual; `langgraph` está instalado pero **no se usa**).
- **UI**: `streamlit==1.57.0` (multipágina), `pandas==3.0.3`, `altair==6.1.0`, `numpy==2.4.6`.
- **Config**: `python-dotenv==1.2.2` → `.env` con `GROQ_API_KEY` (no versionar).
- **Datos**: JSON en `data/` (default) o SQLite `data/finnbot.db`; sin base de datos externa.

## Comandos
Setup (PowerShell, desde la raíz del repo):
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
# crear .env con GROQ_API_KEY=...
```
> El `.venv` versionado fue creado en Linux/WSL (`pyvenv.cfg`: `home = /usr/bin`). En Windows está roto: hay que recrearlo.

Ejecución (siempre desde la raíz: `data/...` se resuelve contra el CWD):
- CLI con selección FinnBot/Nova: `python src/main.py`
- App Streamlit: `streamlit run src/inicio.py`
- Backend de datos alternativo: `$env:FINNBOT_DATA_BACKEND="sqlite"` (default `json`)

Verificación disponible (no hay lint/test/build configurados; no inventar comandos):
- Sintaxis de todo `src/`: `python -m compileall -q src`
- Auto-checks manuales por módulo: `python src/transactions.py`, `python src/user_context.py`, `python src/knowledge.py`

## Arquitectura resumida
- **Dos modos**: CLI (`src/main.py`) y Streamlit (`src/inicio.py`) comparten los agentes de `src/`.
- **Agentes**: `src/agent.py` (FinnBot), `src/savings_agent.py` (Nova), `src/employee_agent.py` (ServiGuía, solo `data/employee_guide.json`).
- **Capa de compatibilidad**: `src/transactions.py`, `src/user_context.py`, `src/knowledge.py` conservan la API histórica (`load_transactions`, `load_context`, `get_product_context`, ...) y delegan en repositorios.
- **Data access** (`src/data_access/`): patrón Repository con `base_repository.py` (Protocols), `json_repositories.py`, `sqlite_repositories.py`, `cache.py` (TTL 30–60 s) y `repository_factory.py` (`get_repositories()`).
- **Streamlit**: `src/inicio.py` (rol + 3 usuarios demo de `data/demo_users.json`) → `src/pages/3_clientes.py` (dashboard) → `src/pages/1_chatbot.py` (FinnBot) / `2_reportes.py` (Nova); `src/pages/4_empleados.py` (rol empleado).
- **Datos**: `data/demo_users.json` mapea cada usuario a su `user_context*.json` y `transactions*.json`; `data/products.json` (catálogo) y `data/employee_guide.json` (guía interna).

## Convenciones
- UI, prompts y mensajes en español; el código puede mezclar español/inglés (mantener el estilo del archivo que se edite).
- Montos: prefijo `$` y separador de miles con punto (`$3.200.000`). Ojo: los agentes hoy limpian el `$` y agregan ` COP`; no "arreglar" eso sin actualizar prompts y este archivo.
- Respuestas de agentes en texto plano: sin markdown, sin tablas, sin LaTeX (los prompts lo exigen explícitamente).
- Acceso por rol con `st.session_state.rol` (`"cliente"` / `"empleado"`) y guardas al inicio de cada página.
- Historial de chat en `st.session_state`, con claves por usuario (`f"historial_finnbot_{ctx_path}"`, `lc_history_*`); formato LangChain = lista de tuplas `("human", ...)` / `("ai", ...)`.
- Acceso a datos: usar `transactions.py` / `user_context.py` / `knowledge.py` o `get_repositories()`. **No** leer/escribir JSON directamente desde agentes o páginas nuevas.
- Inyección de dependencias: `set_data_dir()` / `set_backend()` o `get_repositories(backend=..., data_dir=...)`; los paths de datos se derivan de `Path(__file__).parent.parent / "data"`.
- CSS: cada página lleva su bloque `<style>` embebido (hay duplicación conocida; si se extrae, hacerlo en un módulo compartido).

## Zonas críticas protegidas
- `data/*.json` (esquema `usuario`, `productos_activos`, `resumen_financiero`, `alertas`; transacciones con `id`, `fecha`, `hora`, `tipo`, `comercio`, `categoria`, `monto`, `canal`, `estado`, `cuotas`). Cambiar el esquema rompe agentes, dashboard y seeds de SQLite.
- Prompts de sistema en `agent.py:110-145`, `savings_agent.py:184-202`, `employee_agent.py:173-199`: reglas de negocio (cupo disponible = `cupo_total - saldo_actual`, formato de moneda, concisión, confidencialidad de la guía interna).
- Guardas de acceso: `inicio.py:127-128`, `pages/1_chatbot.py:108-112`, `pages/2_reportes.py:100-104`, `pages/3_clientes.py:13-17`, `pages/4_empleados.py:130-134`. No relajar.
- `src/data_access/repository_factory.py`: contrato de backends y `DEFAULT_DATA_DIR`; los Protocols de `base_repository.py` definen la API que consumen los agentes.
- `.env` / `GROQ_API_KEY`: nunca commitear ni imprimir claves. `.gitignore` cubre `.env`, `venv`, `.venv`, `data/finnbot.db`.

## Deuda conocida
Ver `AUDIT.md`. Puntos a no tocar a ciegas: `_set_rutas` en `agent.py` / `savings_agent.py` (hoy es no-op: el chat ignora el usuario demo seleccionado) y `st.switch_page` con rutas inválidas en `pages/1_chatbot.py`, `2_reportes.py`, `3_clientes.py`, `4_empleados.py`.
