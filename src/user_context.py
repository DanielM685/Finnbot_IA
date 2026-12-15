"""Capa de compatibilidad sobre el repositorio de contexto de usuario.

Mantiene la API pública histórica (``load_context``, ``save_context``,
``update_usuario``, ``add_producto``, ``update_resumen_financiero``,
``get_context_for_prompt``, ``clear_context``) y delega en el
repositorio (JSON o SQLite) seleccionado por la factory.
El usuario se elige con ``set_user(...)``.
"""

import copy
import sys
from contextvars import ContextVar
from pathlib import Path

if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
    sys.stdout.reconfigure(encoding="utf-8")

_THIS_DIR = Path(__file__).parent
if str(_THIS_DIR) not in sys.path:
    sys.path.insert(0, str(_THIS_DIR))

from data_access.repository_factory import get_repositories, Repositories  # noqa: E402

_active_data_dir: Path | None = None
_active_backend: str | None = None

# Usuario activo: (context_file, transactions_file). Va en un ContextVar para
# que las sesiones de Streamlit (un hilo cada una) no se pisen entre sí.
_active_user: ContextVar[tuple] = ContextVar("ctx_user", default=(None, None))
_cache: dict[tuple, Repositories] = {}


def _get_repos() -> Repositories:
    """Devuelve el bundle del usuario activo, creándolo si hace falta."""
    global _active_data_dir, _active_backend
    user = _active_user.get()
    repos = _cache.get(user)
    if repos is None:
        context_file, transactions_file = user
        repos = get_repositories(
            backend=_active_backend,
            data_dir=_active_data_dir,
            context_file=context_file,
            transactions_file=transactions_file,
        )
        _active_data_dir = repos.data_dir
        _active_backend = repos.backend
        _cache[user] = repos
    return repos


def _reset() -> None:
    _cache.clear()


# ─── Configuración ───────────────────────────────────────────────
def set_data_dir(data_dir: Path | str) -> None:
    global _active_data_dir
    _active_data_dir = Path(data_dir)
    _reset()


def set_backend(backend: str) -> None:
    global _active_backend
    _active_backend = backend
    _reset()


def set_user(
    context_file: Path | str | None = None,
    transactions_file: Path | str | None = None,
) -> None:
    """Selecciona el usuario activo por sus archivos de datos.

    Acepta las rutas de ``demo_users.json``. Sin argumentos vuelve al usuario
    por defecto. Solo afecta al hilo actual y a este módulo.
    """
    user = (context_file, transactions_file)
    _active_user.set(user)
    _cache.pop(user, None)


def get_backend() -> str:
    return _get_repos().backend


# ─── Helpers de formato ─────────────────────────────────────────
def _fmt(amount: float) -> str:
    return "$" + f"{amount:,.0f}".replace(",", ".")


# ─── 1. load_context ────────────────────────────────────────────
def load_context() -> dict:
    return copy.deepcopy(_get_repos().user_context.load())


# ─── 2. save_context ─────────────────────────────────────────────
def save_context(data: dict) -> bool:
    return _get_repos().user_context.save(data)


# ─── 3. update_usuario ───────────────────────────────────────────
def update_usuario(
    nombre: str = None,
    cedula: str = None,
    edad: int = None,
    ciudad: str = None,
    ocupacion: str = None,
    ingresos_mensuales: float = None,
    antiguedad_cliente_años: int = None,
    perfil_riesgo: str = None,
) -> bool:
    return _get_repos().user_context.update_usuario(
        nombre=nombre,
        cedula=cedula,
        edad=edad,
        ciudad=ciudad,
        ocupacion=ocupacion,
        ingresos_mensuales=ingresos_mensuales,
        antiguedad_cliente_años=antiguedad_cliente_años,
        perfil_riesgo=perfil_riesgo,
    )


# ─── 4. add_producto ─────────────────────────────────────────────
def add_producto(
    tipo: str,
    nombre: str,
    saldo_actual: float = 0,
    cupo_total: float = 0,
    cuota_mensual: float = 0,
    tasa_ea: float = 0,
    fecha_apertura: str = "",
    fecha_vencimiento: str = "",
    cuotas_pagadas: int = 0,
    cuotas_totales: int = 0,
    estado: str = "activo",
) -> bool:
    return _get_repos().user_context.upsert_producto(
        tipo=tipo,
        nombre=nombre,
        saldo_actual=saldo_actual,
        cupo_total=cupo_total,
        cuota_mensual=cuota_mensual,
        tasa_ea=tasa_ea,
        fecha_apertura=fecha_apertura,
        fecha_vencimiento=fecha_vencimiento,
        cuotas_pagadas=cuotas_pagadas,
        cuotas_totales=cuotas_totales,
        estado=estado,
    )


# ─── 5. update_resumen_financiero ────────────────────────────────
def update_resumen_financiero() -> bool:
    return _get_repos().user_context.recompute_resumen()


# ─── 6. get_context_for_prompt ───────────────────────────────────
def get_context_for_prompt() -> str:
    ctx = load_context()
    nombre = ctx["usuario"].get("nombre", "").strip()
    if not nombre:
        return ""

    u = ctx["usuario"]
    resumen = ctx["resumen_financiero"]
    productos = ctx["productos_activos"]

    ingreso_txt = _fmt(u.get("ingresos_mensuales", 0))
    indicador = resumen.get("indicador_salud_financiera", "")

    productos_detalle = []
    for p in productos:
        tipo = p["tipo"]
        linea = f"- {p['nombre']} (tipo: {tipo})"
        linea += f" | saldo actual (deuda/saldo usado): {_fmt(p['saldo_actual'])}"

        if tipo == "tarjeta":
            cupo = float(p.get("cupo_total", 0))
            saldo = float(p.get("saldo_actual", 0))
            disponible = cupo - saldo
            linea += f" | cupo total: {_fmt(cupo)} | cupo disponible: {_fmt(disponible)}"
        elif tipo == "credito":
            linea += f" | cuotas pagadas: {p.get('cuotas_pagadas',0)} de {p.get('cuotas_totales',0)}"
        elif tipo in ("cdt", "ahorro"):
            linea += f" | tasa E.A.: {p.get('tasa_ea',0)}%"
            if p.get("fecha_vencimiento"):
                linea += f" | vence: {p['fecha_vencimiento']}"

        if p.get("cuota_mensual", 0) > 0:
            linea += f" | cuota mensual: {_fmt(p['cuota_mensual'])}"

        productos_detalle.append(linea)

    productos_txt = "\n".join(productos_detalle) if productos_detalle else "ninguno"

    return (
        "PERFIL DEL USUARIO:\n"
        f"Nombre: {nombre} | Ciudad: {u.get('ciudad','')} | "
        f"Ocupacion: {u.get('ocupacion','')} | Ingresos: {ingreso_txt}\n"
        f"Deudas totales: {_fmt(resumen['total_deudas'])} | "
        f"Ahorros e inversiones: {_fmt(resumen['total_ahorros_e_inversiones'])} | "
        f"Cuota mensual: {_fmt(resumen['cuota_mensual_total'])} | "
        f"Salud financiera: {indicador}\n\n"
        f"PRODUCTOS ACTIVOS ({len(productos)}):\n{productos_txt}"
    )


# ─── 7. clear_context ────────────────────────────────────────────
def clear_context() -> bool:
    return _get_repos().user_context.clear()


# ─── Prueba de integración ────────────────────────────────────────
if __name__ == "__main__":
    print("=" * 60)
    print("  PRUEBA DE INTEGRACION — user_context.py  (backend:", get_backend(), ")")
    print("=" * 60)

    ctx = load_context()
    u = ctx["usuario"]
    r = ctx["resumen_financiero"]

    print(f"\nUsuario cargado : {u['nombre']}")
    print(f"Ciudad          : {u.get('ciudad','')}")
    print(f"Ingresos        : {_fmt(u.get('ingresos_mensuales', 0))}")
    print(f"Perfil riesgo   : {u.get('perfil_riesgo','')}")

    print("\n" + "─" * 60)
    print("  RESUMEN FINANCIERO")
    print("─" * 60)
    print(f"  Total deudas                 : {_fmt(r['total_deudas'])}")
    print(f"  Total ahorros e inversiones  : {_fmt(r['total_ahorros_e_inversiones'])}")
    print(f"  Cuota mensual total          : {_fmt(r['cuota_mensual_total'])}")
    print(f"  Capacidad endeudamiento      : {_fmt(r['capacidad_endeudamiento_restante'])}")
    print(f"  Indicador salud financiera   : {r['indicador_salud_financiera']}")

    print("\n" + "─" * 60)
    print("  PRODUCTOS ACTIVOS")
    print("─" * 60)
    for p in ctx["productos_activos"]:
        print(f"  [{p['tipo'].upper()}] {p['nombre']}")
        print(f"    Saldo actual : {_fmt(p['saldo_actual'])}  |  Tasa EA: {p.get('tasa_ea',0)}%")

    print("\n" + "─" * 60)
    print("  ALERTAS")
    print("─" * 60)
    for a in ctx.get("alertas", []):
        tag = "(!)" if a["tipo"] == "advertencia" else "(i)"
        print(f"  {tag} {a['mensaje'][:80]}...")

    print("\n" + "─" * 60)
    print("  CONTEXTO PARA EL AGENTE")
    print("─" * 60)
    print(get_context_for_prompt())
    print()
