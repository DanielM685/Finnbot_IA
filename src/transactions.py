"""Capa de compatibilidad sobre los repositorios.

Este módulo conserva la API pública que usaban los agentes y los tests
(``load_transactions``, ``get_transactions_summary``, ``get_by_categoria``,
``get_by_periodo``, ``get_context_for_prompt``), pero internamente
delega en un repositorio (JSON o SQLite) seleccionado por la factory.

Para elegir la ruta del JSON o el backend, los agentes pueden llamar a
``set_data_dir(...)`` o ``set_backend(...)`` antes de usar las funciones.
El usuario se elige con ``set_user(...)``.
"""

import sys
from contextvars import ContextVar
from datetime import date, timedelta
from pathlib import Path

if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
    sys.stdout.reconfigure(encoding="utf-8")

# Importamos la factory dentro del paquete src/
_THIS_DIR = Path(__file__).parent
if str(_THIS_DIR) not in sys.path:
    sys.path.insert(0, str(_THIS_DIR))

from data_access.repository_factory import get_repositories, Repositories  # noqa: E402

_TIPOS_GASTO = {"compra", "pago"}

_active_data_dir: Path | None = None
_active_backend: str | None = None

# Usuario activo: (context_file, transactions_file). Va en un ContextVar para
# que las sesiones de Streamlit (un hilo cada una) no se pisen entre sí.
_active_user: ContextVar[tuple] = ContextVar("txn_user", default=(None, None))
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
    """Permite a los agentes apuntar a otro directorio de datos."""
    global _active_data_dir
    _active_data_dir = Path(data_dir)
    _reset()


def set_backend(backend: str) -> None:
    """Permite a los agentes cambiar de backend en tiempo de ejecución."""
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
    """Devuelve el nombre del backend activo (json/sqlite)."""
    return _get_repos().backend


# ─── API pública ────────────────────────────────────────────────
def _fmt(amount: float) -> str:
    return "$" + f"{amount:,.0f}".replace(",", ".")


# ─── 1. load_transactions ────────────────────────────────────────
def load_transactions() -> list:
    return _get_repos().transactions.list_all()


# ─── 2. get_transactions_summary ─────────────────────────────────
def get_transactions_summary() -> dict:
    """Return financial summary for the current and previous calendar months.

    Only counts expense transactions (tipo compra/pago, estado aprobada).
    """
    today = date.today()
    mes_actual = (today.year, today.month)
    primer_dia = today.replace(day=1)
    mes_anterior = (
        (primer_dia - timedelta(days=1)).replace(day=1).year,
        (primer_dia - timedelta(days=1)).replace(day=1).month,
    )

    repo = _get_repos().transactions

    gastos_actual = repo.find_aprobadas_del_mes(*mes_actual)
    gastos_anterior = repo.find_aprobadas_del_mes_anterior(*mes_actual)

    categorias_actual: dict[str, float] = {}
    for t in gastos_actual:
        cat = t.get("categoria", "Otro")
        categorias_actual[cat] = categorias_actual.get(cat, 0) + float(t["monto"])

    total_actual = sum(float(t["monto"]) for t in gastos_actual)
    total_anterior = sum(float(t["monto"]) for t in gastos_anterior)
    n_actual = len(gastos_actual)
    promedio = total_actual / n_actual if n_actual else 0.0
    cat_mayor = (
        max(categorias_actual, key=categorias_actual.get)
        if categorias_actual else ""
    )

    return {
        "total_gastado_mes_actual": total_actual,
        "total_gastado_mes_anterior": total_anterior,
        "categoria_mayor_gasto": cat_mayor,
        "numero_transacciones_mes": n_actual,
        "promedio_transaccion": promedio,
    }


# ─── 3. get_by_categoria ─────────────────────────────────────────
def get_by_categoria(categoria: str) -> list:
    return _get_repos().transactions.find_by_categoria(categoria)


# ─── 4. get_by_periodo ───────────────────────────────────────────
def get_by_periodo(fecha_inicio: str, fecha_fin: str) -> list:
    return _get_repos().transactions.find_by_periodo(fecha_inicio, fecha_fin)


# ─── 5. get_context_for_prompt ───────────────────────────────────
def get_context_for_prompt() -> str:
    """Return a compact spending summary (max ~150 words) for the last 30 days."""
    repo = _get_repos().transactions
    recientes = repo.find_recientes(30)

    if not recientes:
        return "RESUMEN DE GASTOS RECIENTES: Sin transacciones en los ultimos 30 dias."

    total = sum(float(t["monto"]) for t in recientes)
    cats: dict[str, float] = {}
    for t in recientes:
        cat = t.get("categoria", "Otro")
        cats[cat] = cats.get(cat, 0) + float(t["monto"])

    top3 = sorted(cats.items(), key=lambda x: x[1], reverse=True)[:3]
    top3_txt = " | ".join(f"{c}: {_fmt(v)}" for c, v in top3)
    ultimas = sorted(recientes, key=lambda t: t["fecha"], reverse=True)[:3]
    ult_txt = " | ".join(
        f"{t['comercio']} {_fmt(t['monto'])}" for t in ultimas
    )
    return (
        f"RESUMEN DE GASTOS RECIENTES (ultimos 30 dias):\n"
        f"Total gastado: {_fmt(total)} en {len(recientes)} transacciones.\n"
        f"Top categorias: {top3_txt}.\n"
        f"Ultimas compras: {ult_txt}."
    )


# ─── Test ────────────────────────────────────────────────────────
if __name__ == "__main__":
    print("=" * 60)
    print("  TEST — transactions.py  (backend:", get_backend(), ")")
    print("=" * 60)

    txns = load_transactions()
    print(f"\n[1] Total de transacciones cargadas : {len(txns)}")

    resumen = get_transactions_summary()
    print("\n[2] Resumen mes actual:")
    print(f"    Total gastado mes actual    : {_fmt(resumen['total_gastado_mes_actual'])}")
    print(f"    Total gastado mes anterior  : {_fmt(resumen['total_gastado_mes_anterior'])}")
    print(f"    Categoria mayor gasto       : {resumen['categoria_mayor_gasto']}")
    print(f"    No. transacciones mes       : {resumen['numero_transacciones_mes']}")
    print(f"    Promedio por transaccion    : {_fmt(resumen['promedio_transaccion'])}")

    gastos = [
        t for t in txns
        if t.get("tipo") in _TIPOS_GASTO and t.get("estado") == "aprobada"
    ]
    gastos_ord = sorted(gastos, key=lambda t: (t["fecha"], t.get("hora", "")), reverse=True)[:5]
    print("\n[3] Las 5 transacciones mas recientes:")
    for t in gastos_ord:
        print(f"    {t['id']}  {t['fecha']}  {t['comercio']:<30}  {_fmt(t['monto'])}")

    ctx_txt = get_context_for_prompt()
    num_words = len(ctx_txt.split())
    ok = "OK" if num_words < 150 else "EXCEDE LIMITE"
    print(f"\n[4] get_context_for_prompt() -> {num_words} palabras [{ok}]")
    print("\n" + "─" * 60)
    print(ctx_txt)
    print("─" * 60)
