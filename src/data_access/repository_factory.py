"""Fábrica de repositorios.

Selecciona la implementación (JSON o SQLite) según la variable de
entorno `FINNBOT_DATA_BACKEND`. Si no está definida, usa `json` para
mantener 100% de compatibilidad con la demo actual.

Uso:

    from data_access.repository_factory import get_repositories
    repos = get_repositories()       # lee FINNBOT_DATA_BACKEND
    # o explícito:
    repos = get_repositories(backend="sqlite")

Si se llama con `data_dir=None`, se usa `<raíz del proyecto>/data/`.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from .base_repository import (
    ProductsRepository,
    TransactionsRepository,
    UserContextRepository,
)
from .json_repositories import (
    JsonProductsRepository,
    JsonTransactionsRepository,
    JsonUserContextRepository,
)
from .sqlite_repositories import (
    SqliteProductsRepository,
    SqliteTransactionsRepository,
    SqliteUserContextRepository,
)


# Resuelve la raíz del proyecto (.../Finnbot_IA) sin importar desde dónde
# se ejecute Python.
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
DEFAULT_DATA_DIR = PROJECT_ROOT / "data"

VALID_BACKENDS = ("json", "sqlite")
_ENV_KEY = "FINNBOT_DATA_BACKEND"


@dataclass
class Repositories:
    """Agrupa los tres repositorios para inyectar a los consumidores."""
    transactions: TransactionsRepository
    user_context: UserContextRepository
    products: ProductsRepository
    backend: str
    data_dir: Path


def get_backend_name() -> str:
    """Lee la variable de entorno y devuelve el backend normalizado."""
    raw = os.getenv(_ENV_KEY, "json").strip().lower()
    if raw not in VALID_BACKENDS:
        return "json"
    return raw


def get_repositories(
    backend: Optional[str] = None,
    data_dir: Optional[Path | str] = None,
) -> Repositories:
    """Devuelve un bundle de repositorios listos para usar."""
    backend = (backend or get_backend_name()).lower()
    if backend not in VALID_BACKENDS:
        backend = "json"

    if data_dir is None:
        data_dir = DEFAULT_DATA_DIR
    data_dir = Path(data_dir)
    data_dir.mkdir(parents=True, exist_ok=True)

    if backend == "sqlite":
        return Repositories(
            transactions=SqliteTransactionsRepository(data_dir),
            user_context=SqliteUserContextRepository(data_dir),
            products=SqliteProductsRepository(data_dir),
            backend=backend,
            data_dir=data_dir,
        )
    return Repositories(
        transactions=JsonTransactionsRepository(data_dir),
        user_context=JsonUserContextRepository(data_dir),
        products=JsonProductsRepository(data_dir),
        backend=backend,
        data_dir=data_dir,
    )
