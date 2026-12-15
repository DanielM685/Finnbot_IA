"""Caché en memoria simple con TTL y método `invalidate`.

Pensada para lecturas repetidas dentro de la misma sesión de Streamlit
(u cada invocación CLI). No es un caché distribuido; un nuevo proceso
arranca con la caché vacía.

Uso:

    cache = SimpleCache(ttl_seconds=30)
    value = cache.get_or_set("transacciones", lambda: load_from_disk())
    cache.invalidate("transacciones")      # tras una escritura
    cache.invalidate_all()                 # al recargar el usuario demo

Con `namespace` (la clave del usuario) las entradas quedan separadas por
perfil, de modo que nunca se mezclen datos de usuarios distintos.
"""

from __future__ import annotations

import time
from typing import Any, Callable


class SimpleCache:
    def __init__(self, ttl_seconds: float = 30.0, namespace: str = ""):
        self._ttl = ttl_seconds
        self._namespace = namespace
        self._store: dict[str, tuple[float, Any]] = {}

    def _full_key(self, key: str) -> str:
        return f"{self._namespace}::{key}" if self._namespace else key

    def get(self, key: str) -> Any:
        key = self._full_key(key)
        entry = self._store.get(key)
        if entry is None:
            return None
        expires_at, value = entry
        if time.monotonic() >= expires_at:
            self._store.pop(key, None)
            return None
        return value

    def set(self, key: str, value: Any) -> None:
        self._store[self._full_key(key)] = (time.monotonic() + self._ttl, value)

    def get_or_set(self, key: str, loader: Callable[[], Any]) -> Any:
        cached = self.get(key)
        if cached is not None:
            return cached
        value = loader()
        self.set(key, value)
        return value

    def invalidate(self, key: str) -> None:
        self._store.pop(self._full_key(key), None)

    def invalidate_all(self) -> None:
        self._store.clear()
