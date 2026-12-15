"""Capa de abstracción de datos (Data Access Layer) de FinnBot.

Este paquete aísla el almacenamiento de los datos del resto del sistema.
Permite cambiar entre JSON (modo demo) y SQLite (modo demo mejorada) sin
tocar la lógica de los agentes.

Uso típico:

    from data_access.repository_factory import get_repositories
    repos = get_repositories()           # respeta FINNBOT_DATA_BACKEND
    txns  = repos.transactions.list_all()

El resto del código (transactions.py, user_context.py, knowledge.py, agent.py)
debe depender de esta capa y nunca de archivos JSON directamente.
"""

from .base_repository import (
    BaseRepository,
    TransactionsRepository,
    UserContextRepository,
    ProductsRepository,
)
from .cache import SimpleCache
from .repository_factory import (
    get_repositories,
    get_backend_name,
    Repositories,
)

__all__ = [
    "BaseRepository",
    "TransactionsRepository",
    "UserContextRepository",
    "ProductsRepository",
    "SimpleCache",
    "get_repositories",
    "get_backend_name",
    "Repositories",
]
