import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import transactions
import user_context
from agent         import ask_agent,         _get_nombre
from savings_agent import ask_savings_agent
from user_context  import load_context

# Rutas de datos resueltas desde el archivo, no desde el CWD.
DATA_DIR        = Path(__file__).resolve().parent.parent / "data"
DEMO_USERS_PATH = DATA_DIR / "demo_users.json"

BACKENDS_VALIDOS = ("json", "sqlite")


# ── Backend de datos ──────────────────────────────────────────────
def _backend_activo() -> str:
    """Backend elegido con FINNBOT_DATA_BACKEND (json por defecto)."""
    backend = os.getenv("FINNBOT_DATA_BACKEND", "json").strip().lower()
    if backend not in BACKENDS_VALIDOS:
        print(f"⚠️  Backend '{backend}' no reconocido; se usará 'json'.")
        return "json"
    return backend


def _aplicar_backend(backend: str) -> None:
    transactions.set_backend(backend)
    user_context.set_backend(backend)


# ── Usuarios demo ─────────────────────────────────────────────────
def _cargar_usuarios_demo() -> list:
    """Lee los perfiles demo de data/demo_users.json."""
    try:
        with open(DEMO_USERS_PATH, encoding="utf-8") as f:
            usuarios = json.load(f).get("usuarios", [])
    except (OSError, ValueError) as e:
        print(f"⚠️  No se pudo cargar {DEMO_USERS_PATH.name}: {e}")
        return []
    return [
        u for u in usuarios
        if u.get("archivo_contexto") and u.get("archivo_transacciones")
    ]


def _aplicar_usuario(usuario: dict) -> None:
    """Aplica el usuario en la capa de compatibilidad (ambos módulos)."""
    context_file      = usuario.get("archivo_contexto")
    transactions_file = usuario.get("archivo_transacciones")
    transactions.set_user(context_file, transactions_file)
    user_context.set_user(context_file, transactions_file)


def _seleccionar_usuario(usuarios: list, actual: dict | None = None) -> dict | None:
    """Pide al usuario que elija un perfil demo. Devuelve el elegido o None."""
    if not usuarios:
        return None

    print("\n¿Con qué usuario demo quieres entrar?")
    for i, u in enumerate(usuarios, 1):
        marca = "  (actual)" if actual and u.get("id") == actual.get("id") else ""
        print(f"  [{i}] {u.get('emoji', '')} {u['nombre']} — {u.get('descripcion', '')}{marca}")

    while True:
        entrada = input(f"\nElige 1-{len(usuarios)}: ").strip()
        if not entrada:
            # Enter: primer perfil al arrancar, o el actual si ya había uno.
            return actual if actual else usuarios[0]
        if entrada.isdigit() and 1 <= int(entrada) <= len(usuarios):
            return usuarios[int(entrada) - 1]
        print(f"Por favor escribe un número entre 1 y {len(usuarios)}.")


# ── Alertas ───────────────────────────────────────────────────────
def _mostrar_alertas():
    ctx     = load_context()
    alertas = ctx.get("alertas", [])
    if not alertas:
        return
    print("\n─── Alertas pendientes ───────────────────────────────")
    for a in alertas:
        icono = "⚠️ " if a["tipo"] == "advertencia" else "ℹ️ "
        print(f"{icono}{a['mensaje']}")
    print("──────────────────────────────────────────────────────")


# ── Selección de agente ───────────────────────────────────────────
def _seleccionar_agente() -> str:
    print("\n¿Con quién quieres hablar hoy?")
    print("  [1] FinnBot  — Asesor oficial de Banco Serfinanza")
    print("  [2] Nova     — Tu asesora personal de ahorro e independencia financiera")
    while True:
        opcion = input("\nElige 1 o 2: ").strip()
        if opcion in {"1", "2"}:
            return opcion
        print("Por favor escribe 1 o 2.")


# ── Main ──────────────────────────────────────────────────────────
print("=" * 54)
print("       Serfinanza — Asistentes Virtuales")
print("=" * 54)

backend = _backend_activo()
_aplicar_backend(backend)
print(f"\n🗄️  Backend de datos: {backend}")

usuarios       = _cargar_usuarios_demo()
usuario_actual = _seleccionar_usuario(usuarios)
if usuario_actual:
    _aplicar_usuario(usuario_actual)
    print(f"✅ Usuario activo: {usuario_actual['nombre']}")
else:
    print("⚠️  Sin perfiles demo disponibles: se usa el perfil por defecto.")

nombre = _get_nombre()
print(f"\n¡Hola, {nombre}! 👋")
_mostrar_alertas()

opcion = _seleccionar_agente()

if opcion == "1":
    agente_nombre = "FinnBot"
    agente_fn     = ask_agent
    print(f"\n✅ Conectando con FinnBot, el asesor oficial de Banco Serfinanza.")
else:
    agente_nombre = "Nova"
    agente_fn     = ask_savings_agent
    print(f"\n✅ Conectando con Nova, tu asesora personal de finanzas.")

print(f"Escribe 'salir' para terminar | 'cambiar' para cambiar de agente | 'usuario' para cambiar de usuario.\n")

history: list = []

while True:
    try:
        user_input = input("\nTú: ").strip()
    except (EOFError, KeyboardInterrupt):
        print(f"\n{agente_nombre}: ¡Hasta luego!")
        break

    if not user_input:
        continue

    if user_input.lower() in {"salir", "exit", "quit"}:
        print(f"\n{agente_nombre}: ¡Hasta luego, {nombre}! Que tengas un excelente día. 😊")
        break

    # Cambiar de agente en caliente
    if user_input.lower() == "cambiar":
        history = []  # reinicia el historial al cambiar
        opcion = _seleccionar_agente()
        if opcion == "1":
            agente_nombre = "FinnBot"
            agente_fn     = ask_agent
            print("✅ Ahora hablas con FinnBot.\n")
        else:
            agente_nombre = "Nova"
            agente_fn     = ask_savings_agent
            print("✅ Ahora hablas con Nova.\n")
        continue

    # Cambiar de usuario demo en caliente
    if user_input.lower() in {"usuario", "usuarios"}:
        nuevo = _seleccionar_usuario(usuarios, usuario_actual)
        if nuevo and nuevo.get("id") != (usuario_actual or {}).get("id"):
            usuario_actual = nuevo
            _aplicar_usuario(usuario_actual)
            nombre  = _get_nombre()
            history = []  # el historial anterior era de otro perfil
            print(f"✅ Ahora hablas con {usuario_actual['nombre']}. Historial reiniciado.")
            _mostrar_alertas()
        else:
            print("Sigues con el mismo usuario.")
        continue

    # Los agentes reaplican el usuario en cada turno: les pasamos sus rutas.
    if usuario_actual:
        response = agente_fn(
            user_input,
            history,
            ctx_path=usuario_actual["archivo_contexto"],
            txn_path=usuario_actual["archivo_transacciones"],
        )
    else:
        response = agente_fn(user_input, history)
    print(f"\n{agente_nombre}: {response}")

    history.append(("human", user_input))
    history.append(("ai", response))
