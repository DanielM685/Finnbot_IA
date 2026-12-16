# ROADMAP.md — FinnBot IA

Fuentes: `AGENTS.md` y `AUDIT.md` (2026-12-15). Cada bloque = 1 worktree = 1 rama = 1 PR hacia `main`.

## Reglas de ejecución

1. **Perímetro cerrado**: un bloque solo puede crear/modificar los archivos de su lista. Si necesita tocar otro, se detiene y lo anota en el PR (no lo edita).
2. **Sin solapes**: ningún archivo aparece en dos bloques. `AGENTS.md` y `AUDIT.md` solo los toca el bloque 10.
3. **Olas**: los bloques de una misma ola corren en paralelo; una ola arranca cuando la anterior está fusionada en `main`. Marcar `[x]` en `main` al fusionar.
4. **Verificación mínima en todos los bloques**: `python -m compileall -q src` sin errores (no hay lint/tests configurados hasta el bloque 7; no inventar otros comandos).
5. **Zonas protegidas** (AGENTS.md): no cambiar el esquema de `data/*.json`, no relajar las guardas de acceso por rol, no commitear `.env`. Los prompts de sistema solo se editan en el bloque 4.
6. Crear worktrees desde la raíz: `git worktree add ../Finnbot_IA-<nombre> -b <nombre> main`.
7. Ejecutar siempre desde la raíz del worktree (`data/...` se resuelve contra el CWD hasta que se cierre el bloque 5/6).

## Mapa de olas

| Ola | Bloques (paralelos) | Qué desbloquea |
|-----|---------------------|----------------|
| 0 | 1 | Repo limpio (evita diffs gigantes en el resto) |
| 1 | 2 | Contrato de datos multiusuario |
| 2 | 3 | Capa de compatibilidad con usuario por parámetro |
| 3 | 4, 5, 6 | Agentes, UI compartida, CLI/limpieza |
| 4 | 7, 8, 9 | Páginas, tests |
| 5 | 10 | Documentación |

---

## Ola 0 — Higiene del repositorio

### [x] Bloque 1 — Higiene de repo y entorno
- **Worktree**: `wt-repo-hygiene`
- **Agente**: OpenCode (tarea repetitiva, sin lógica)
- **Archivos permitidos**:
  - `.gitignore`
  - `.env.example` (nuevo, solo `GROQ_API_KEY=` vacío)
  - Índice de git: `git rm -r --cached .venv` y `git rm -r --cached --ignore-unmatched "**/__pycache__"` (no borra archivos del disco)
- **Tareas**:
  - [x] Añadir `__pycache__/`, `*.pyc`, `.streamlit/` (secrets) a `.gitignore`.
  - [x] Desversionar `.venv/**` (11.296 archivos) y los `.pyc` (4.535).
  - [x] Crear `.env.example` sin clave real.
- **Verificación**: `git ls-files | Select-String "^\.venv/|__pycache__|\.pyc$"` no devuelve nada; `git status` limpio tras recrear el venv (`python -m venv .venv`); `python -m compileall -q src`.

---

## Ola 1 — Contratos de datos / backend

### [x] Bloque 2 — Capa `data_access` multiusuario
- **Worktree**: `wt-data-access`
- **Agente**: Claude Code (arquitectura/BD)
- **Archivos permitidos** (carpeta `src/data_access/` completa, nada fuera):
  - `src/data_access/base_repository.py`
  - `src/data_access/json_repositories.py`
  - `src/data_access/sqlite_repositories.py`
  - `src/data_access/cache.py`
  - `src/data_access/repository_factory.py`
  - `src/data_access/__init__.py` (solo si hace falta reexportar)
- **Tareas**:
  - [x] Permitir seleccionar un archivo de contexto/transacciones por usuario en los repositorios JSON (parámetros `context_file` / `transactions_file` en `get_repositories(...)`), sin cambiar el esquema de `data/*.json`. Es el contrato que consumen los bloques 3 y 4.
  - [x] SQLite multiusuario: reemplazar `usuario ... CHECK (id = 1)` (`sqlite_repositories.py:217-227`) y las seeds para soportar los 3 perfiles de `demo_users.json`.
  - [x] Clave de caché (`cache.py`) incluye el usuario para no mezclar perfiles.
  - [x] Sustituir los 6 `except Exception:` desnudos (`sqlite_repositories.py:400,428,460,513,540,611`) por excepciones concretas + `logging`.
  - [x] Quitar imports sin uso: `base_repository.py:13` `date`, `:14` `Iterable`; `json_repositories.py:14` `Any`, `:108` `target`.
  - [x] Mantener compatibles los Protocols (API que consumen los agentes) y `DEFAULT_DATA_DIR`; la firma antigua de `get_repositories()` debe seguir funcionando.
- **Verificación**:
  - `python -m compileall -q src/data_access`
  - Smoke test funcional (PowerShell): para cada backend (`json`, `sqlite`) y cada usuario de `data/demo_users.json`, `load_transactions` devuelve 30 transacciones y el nombre de usuario correcto (p. ej. con `user_context_valentina.json` → Valentina, no "Laura Camila Ríos Herrera").

---

## Ola 2 — Capa de compatibilidad

### [x] Bloque 3 — API histórica con usuario seleccionable
- **Worktree**: `wt-compat-layer`
- **Agente**: Claude Code (arquitectura)
- **Archivos permitidos**:
  - `src/transactions.py`
  - `src/user_context.py`
  - `src/knowledge.py`
- **Tareas**:
  - [x] Exponer `set_user(...)` / parámetro de archivo por usuario en `load_transactions`, `load_context`, etc., delegando en el contrato del bloque 2; mantener intactas las firmas históricas (`load_transactions`, `load_context`, `get_product_context`, `set_data_dir`, `set_backend`).
  - [x] Dejar de exponer `_TXN_PATH` / `_CTX_PATH` como constantes de solo lectura inertes (`transactions.py:76-81`), o hacerlas reflejar el usuario activo.
  - [x] Hacer que `knowledge.py` resuelva `data/products.json` y `data/employee_guide.json` desde `Path(__file__).parent.parent / "data"` (no CWD).
- **Verificación**: `python -m compileall -q src` y auto-checks `python src/transactions.py`, `python src/user_context.py`, `python src/knowledge.py`; prueba funcional: cambiar de usuario y comprobar que `load_context()` devuelve el perfil correcto.

---

## Ola 3 — Agentes, UI compartida, CLI (en paralelo)

### [x] Bloque 4 — Agentes de IA
- **Worktree**: `wt-agents`
- **Agente**: Claude Code (seguridad/negocio/prompts)
- **Archivos permitidos**:
  - `src/agent.py`
  - `src/savings_agent.py`
  - `src/employee_agent.py`
- **Tareas**:
  - [x] **CRÍTICO**: reparar `_set_rutas` (`agent.py:96-102`, `savings_agent.py:137-157`) para usar el contrato del bloque 3; el chat debe respetar el usuario demo seleccionado.
  - [x] Crear `ChatGroq` de forma perezosa con error claro si falta `GROQ_API_KEY` (hoy `ChatGroq(api_key=None)` en `agent.py:33`, `savings_agent.py:33`, `employee_agent.py:16` rompe el import). No imprimir ni loguear la clave.
  - [x] Formato monetario **decidido: `X COP`** (sin `$`, separador de miles con punto, p. ej. `3.200.000 COP`). Mantener el post-procesado actual (`agent.py:156-157`, `savings_agent.py:213-214`, `employee_agent.py:210-211`) y alinear los prompts (`agent.py:110-145`, `savings_agent.py:184-202`, `employee_agent.py:173-199`) para que pidan `COP` en vez de `$X.XXX.XXX`. Anotar en el PR que el bloque 11 debe actualizar la convención de montos en AGENTS.md.
  - [x] Cachear la guía interna (`employee_agent.py:25-27`) en vez de releer 51 KB por mensaje.
  - [x] Limpieza: quitar `import json` (`agent.py:3`), `import sys` (`employee_agent.py:2`); mover los `import re` internos (`agent.py:155`, `savings_agent.py:212`, `employee_agent.py:209`) al tope.
  - [x] Conservar sin cambios las reglas de negocio de los prompts (cupo disponible = `cupo_total - saldo_actual`, concisión, texto plano sin markdown, confidencialidad de la guía).
- **Verificación**: `python -m compileall -q src`; con `.env` válido, prueba funcional por CLI: seleccionar `user_context_valentina.json` y preguntar "¿cómo me llamo?" → responde con Valentina. Sin `GROQ_API_KEY`, el import no revienta y el error es explícito al invocar.

### [x] Bloque 5 — Módulo compartido de UI (CSS + navegación)
- **Worktree**: `wt-ui-shared`
- **Agente**: OpenCode (UI/tareas repetitivas)
- **Archivos permitidos** (solo archivos **nuevos**):
  - `src/ui/__init__.py`
  - `src/ui/styles.py` (CSS común extraído de `inicio.py` y las 4 páginas, ~100 líneas duplicadas)
  - `src/ui/navigation.py` (helper `ir_a_inicio()` con ruta válida de `st.switch_page` relativa al script principal `inicio.py`, y helper para rutas de datos basadas en `Path(__file__).parent.parent / "data"`)
- **Tareas**:
  - [x] Extraer el bloque `<style>` común a `styles.py` con función `inject_base_css()`; los estilos propios de cada página se quedan en su página.
  - [x] Implementar el helper de navegación y de rutas de datos que usarán los bloques 7, 8 y 9.
  - [x] No editar ninguna página aquí (evita colisiones).
- **Verificación**: `python -m compileall -q src/ui`; `python -c "import sys; sys.path.insert(0,'src'); import ui.styles, ui.navigation"`.

### [x] Bloque 6 — CLI y limpieza de archivos muertos
- **Worktree**: `wt-cli-cleanup`
- **Agente**: OpenCode (tarea repetitiva)
- **Archivos permitidos**:
  - `src/main.py`
  - `src/app.py` (eliminar: archivo vacío)
  - `src/user_context.json` (eliminar: copia huérfana)
- **Tareas**:
  - [x] Eliminar `src/app.py` y `src/user_context.json` tras comprobar con `Grep` que nada los importa/lee.
  - [x] En `main.py`: permitir elegir backend (`FINNBOT_DATA_BACKEND`) y usuario demo en el CLI usando la API del bloque 3; mantener `salir` / `cambiar` y la alerta inicial.
- **Verificación**: `python -m compileall -q src`; `Grep "app.py|user_context.json"` sin referencias vivas; ejecución manual `python src/main.py` (FinnBot y Nova arrancan y responden).

---

## Ola 4 — Páginas Streamlit y tests (en paralelo)

> Todas dependen de los bloques 3–5 en `main`. Cada página es un bloque independiente (un archivo cada uno).

### [x] Bloque 7 — Pantalla de inicio
- **Worktree**: `wt-ui-inicio`
- **Agente**: OpenCode
- **Archivos permitidos**: `src/inicio.py`
- **Tareas**:
  - [x] Reemplazar el CSS duplicado por `ui.styles.inject_base_css()`.
  - [x] Ruta de `demo_users.json` (`inicio.py:184`) relativa a `__file__`, no al CWD.
  - [x] **No relajar** la guarda de `inicio.py:127-128`.
- **Verificación**: `python -m compileall -q src`; `streamlit run src/inicio.py` desde la raíz **y** desde otro directorio (`streamlit run <ruta>\src\inicio.py`): carga los 3 usuarios demo y el rol empleado.

### [x] Bloque 8 — Páginas de chat (FinnBot / Nova)
- **Worktree**: `wt-ui-chats`
- **Agente**: OpenCode
- **Archivos permitidos**:
  - `src/pages/1_chatbot.py`
  - `src/pages/2_reportes.py`
- **Tareas**:
  - [x] Corregir `st.switch_page("src/pages/inicio.py")` (`1_chatbot.py:111`, `2_reportes.py:103`) usando `ui.navigation`.
  - [x] Pasar el usuario demo seleccionado a los agentes con la API del bloque 3/4; mantener claves de historial por usuario (`historial_finnbot_{ctx_path}`, `lc_history_*`).
  - [x] Ruta de datos independiente del CWD (`1_chatbot.py:128`).
  - [x] Usar CSS compartido; no relajar las guardas (`1_chatbot.py:108-112`, `2_reportes.py:100-104`).
- **Verificación**: `python -m compileall -q src`; prueba funcional: sin sesión, el botón de volver a inicio navega sin `StreamlitAPIException`; con Valentina seleccionada, el chat saluda/usa datos de Valentina (coherente con el dashboard).

### [x] Bloque 9 — Dashboard de clientes y página de empleados
- **Worktree**: `wt-ui-clientes-empleados`
- **Agente**: OpenCode
- **Archivos permitidos**:
  - `src/pages/3_clientes.py`
  - `src/pages/4_empleados.py`
- **Tareas**:
  - [x] Corregir `st.switch_page("../src/inicio.py")` (`3_clientes.py:16`, `4_empleados.py:133,138`).
  - [x] Rutas `data/...` (`3_clientes.py:20-21,130-139`) relativas a `__file__`.
  - [x] `4_empleados.py`: arreglar `sys.path` (`:6`, debe apuntar a `src/`), quitar import sin uso `load_context` (`:9`), factorizar el selector repetido tres veces (`:105-119`).
  - [x] Unificar formato de moneda del dashboard (`3_clientes.py:178-181`, hoy con coma) a `X COP` con separador de miles con punto, según la decisión del bloque 4.
  - [x] No relajar guardas (`3_clientes.py:13-17`, `4_empleados.py:130-134`).
- **Verificación**: `python -m compileall -q src`; `streamlit run src/inicio.py`: botón de volver funciona desde ambas páginas, dashboard coincide con el chat para los 3 usuarios, empleado accede solo con rol `empleado`.

### [x] Bloque 10 — Tests y linter
- **Worktree**: `wt-tests-lint`
- **Agente**: Claude Code (contratos de datos/seguridad)
- **Archivos permitidos** (solo archivos **nuevos**; no tocar `requirements.txt`):
  - `pyproject.toml` (solo configuración de ruff y pytest, sin metadatos de empaquetado)
  - `requirements-dev.txt`
  - `tests/__init__.py`
  - `tests/test_repositories.py` (paridad JSON/SQLite para los 3 usuarios demo)
  - `tests/test_compat_layer.py` (cambio de usuario, TTL de caché)
  - `tests/test_agents_offline.py` (post-procesado de moneda y construcción de prompts con LLM simulado; sin llamadas a Groq)
- **Verificación**: `python -m pytest -q tests` en verde; `python -m ruff check src tests` sin errores bloqueantes (documentar excepciones en `pyproject.toml`).

---

## Ola 5 — Documentación

### [x] Bloque 11 — Actualizar AGENTS.md y AUDIT.md
- **Worktree**: `wt-docs`
- **Agente**: OpenCode
- **Archivos permitidos**:
  - `AGENTS.md`
  - `AUDIT.md`
  - `ROADMAP.md` (solo para marcar casillas)
- **Tareas**:
  - [x] AGENTS.md: añadir comandos reales de verificación (pytest/ruff del bloque 10), la convención de montos `X COP` (reemplaza la de `$X.XXX.XXX`, bloque 4), el módulo `src/ui/` y la nueva API de usuario por parámetro; retirar de "Deuda conocida" lo resuelto (`_set_rutas`, `st.switch_page`).
  - [x] AUDIT.md: marcar como resueltos los hallazgos cerrados y dejar solo la deuda vigente.
  - [x] `CLAUDE.md` no se toca (solo importa `AGENTS.md`).
- **Verificación**: revisión manual de que cada comando citado en AGENTS.md se ejecuta sin error desde la raíz; `python -m compileall -q src`.

---

## Matriz de colisiones (comprobación)

| Archivo / carpeta | Bloque único |
|---|---|
| `.gitignore`, `.env.example`, índice `.venv`/`.pyc` | 1 |
| `src/data_access/*` | 2 |
| `src/transactions.py`, `src/user_context.py`, `src/knowledge.py` | 3 |
| `src/agent.py`, `src/savings_agent.py`, `src/employee_agent.py` | 4 |
| `src/ui/*` (nuevo) | 5 |
| `src/main.py`, `src/app.py`, `src/user_context.json` | 6 |
| `src/inicio.py` | 7 |
| `src/pages/1_chatbot.py`, `src/pages/2_reportes.py` | 8 |
| `src/pages/3_clientes.py`, `src/pages/4_empleados.py` | 9 |
| `pyproject.toml`, `requirements-dev.txt`, `tests/*` | 10 |
| `AGENTS.md`, `AUDIT.md`, `ROADMAP.md` | 11 |

Fuera de alcance (no tocar): `data/*.json`, `requirements.txt`, `CLAUDE.md`, `.env`.
