"""Capa de compatibilidad sobre el repositorio de productos del catálogo.

Mantiene la API pública (``get_product_context``, ``get_product_info``)
mientras delega en el repositorio (JSON o SQLite).
"""

import sys
from pathlib import Path

_THIS_DIR = Path(__file__).parent
if str(_THIS_DIR) not in sys.path:
    sys.path.insert(0, str(_THIS_DIR))

from data_access.repository_factory import get_repositories, Repositories  # noqa: E402

_current: Repositories | None = None
_active_data_dir: Path | None = None
_active_backend: str | None = None


def _get_repos() -> Repositories:
    global _current, _active_data_dir, _active_backend
    if _current is None:
        _current = get_repositories(
            backend=_active_backend,
            data_dir=_active_data_dir,
        )
        _active_data_dir = _current.data_dir
        _active_backend = _current.backend
    return _current


def _reset() -> None:
    global _current
    _current = None


def set_data_dir(data_dir: Path | str) -> None:
    global _active_data_dir
    _active_data_dir = Path(data_dir)
    _reset()


def set_backend(backend: str) -> None:
    global _active_backend
    _active_backend = backend
    _reset()


def get_backend() -> str:
    return _get_repos().backend


# ─── Compatibilidad con código antiguo ──────────────────────────
def __getattr__(name):
    if name == "_PRODUCTS_PATH":
        repo = _get_repos()
        return repo.data_dir / "products.json"
    raise AttributeError(name)


# ─── API pública ────────────────────────────────────────────────
def get_product_context(query: str = "") -> str:
    """Devuelve solo los productos relevantes según la query del usuario."""
    repo = _get_repos().products
    relevantes = repo.search_relevant(query, limit=4)

    context = "=== PRODUCTOS SERFINANZA RELEVANTES ===\n\n"
    for p in relevantes:
        context += f"Producto: {p.get('nombre', '')}\n"
        context += f"Categoría: {p.get('categoria', '')}\n"
        context += f"Detalle: {p.get('contenido', '')}\n"
        context += "-" * 40 + "\n"

    return context


def get_product_info(nombre: str) -> dict:
    """Busca un producto por nombre (búsqueda parcial, ignora mayúsculas)."""
    return _get_repos().products.find_by_nombre(nombre)


# ─── Test ────────────────────────────────────────────────────────
if __name__ == "__main__":
    print("=" * 60)
    print("  TEST — knowledge.py  (backend:", get_backend(), ")")
    print("=" * 60)
    print("\n[1] get_product_context() — sin filtro")
    print("-" * 60)
    print(get_product_context()[:600], "...")
    print("\n[2] get_product_info('Tarjeta de Crédito Serfinanza')")
    print("-" * 60)
    info = get_product_info("Tarjeta de Crédito Serfinanza")
    print(info.get("nombre"), "|", info.get("categoria"))
    print("\n[3] get_product_context('quiero un CDT digital')")
    print("-" * 60)
    print(get_product_context("quiero un CDT digital")[:600], "...")
