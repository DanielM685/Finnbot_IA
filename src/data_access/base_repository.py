"""Interfaces base (Protocol classes) para los repositorios de FinnBot.

Las clases aquí definidas no contienen lógica: solo describen el contrato
que cualquier implementación (JSON, SQLite, futura BD real) debe respetar.

Usamos `typing.Protocol` para que las implementaciones concretas no tengan
que heredar de estas clases: basta con implementar los métodos. Esto da
flexibilidad y mantiene bajo el acoplamiento.
"""

from __future__ import annotations

from pathlib import Path
from typing import Protocol, runtime_checkable


# ─── Clase base opcional ─────────────────────────────────────────
# Las clases de Protocol ya garantizan el contrato, pero exponemos esta
# clase vacía para que las implementaciones puedan compartir helpers
# comunes (logging, normalización de tipos, etc.) si lo desean.

class BaseRepository:
    """Hook común para todos los repositorios.

    Las subclases concretas reciben `data_dir` (carpeta de datos) y, si
    aplica, los nombres de archivo. La fábrica es la responsable de
    pasar estas rutas; los repositorios no leen configuración por su
    cuenta.
    """

    backend_name: str = "base"

    def __init__(self, data_dir):
        self.data_dir = data_dir


# ─── Archivos por usuario ───────────────────────────────────────
def resolve_data_file(data_dir, filename) -> Path:
    """Resuelve el archivo de datos de un usuario a una ruta absoluta.

    Acepta un nombre ("user_context_carlos.json"), la forma usada en
    `demo_users.json` ("data/user_context_carlos.json") o una ruta absoluta.
    """
    path = Path(filename)
    if not path.is_absolute():
        base = Path(data_dir)
        if len(path.parts) > 1 and path.parts[0] == base.resolve().name:
            path = base.resolve().parent / path
        else:
            path = base / path
    return path.resolve()


def user_key_for(data_dir, filename) -> str:
    """Clave que identifica al usuario dueño de un archivo de datos.

    Es la ruta del archivo relativa a `data_dir` (absoluta si está fuera),
    así todas las formas de nombrar el mismo archivo dan la misma clave.
    """
    path = resolve_data_file(data_dir, filename)
    try:
        return path.relative_to(Path(data_dir).resolve()).as_posix()
    except ValueError:
        return path.as_posix()


# ─── Repositorio de Transacciones ───────────────────────────────
@runtime_checkable
class TransactionsRepository(Protocol):
    """Contrato del repositorio de transacciones."""

    def list_all(self) -> list[dict]:
        """Devuelve la lista completa de transacciones (como dicts)."""
        ...

    def find_by_categoria(self, categoria: str) -> list[dict]:
        """Devuelve las transacciones cuya categoría coincide (case-insensitive)."""
        ...

    def find_by_periodo(self, fecha_inicio: str, fecha_fin: str) -> list[dict]:
        """Devuelve transacciones con fecha entre fecha_inicio y fecha_fin (YYYY-MM-DD)."""
        ...

    def find_recientes(self, dias: int = 30) -> list[dict]:
        """Devuelve gastos (tipo compra/pago, estado aprobada) de los últimos N días."""
        ...

    def find_aprobadas_del_mes(self, year: int, month: int) -> list[dict]:
        """Devuelve gastos aprobados para el mes/year dado."""
        ...

    def find_aprobadas_del_mes_anterior(
        self, year: int, month: int
    ) -> list[dict]:
        """Devuelve gastos aprobados del mes anterior al (year, month)."""
        ...


# ─── Repositorio de Contexto de Usuario ─────────────────────────
@runtime_checkable
class UserContextRepository(Protocol):
    """Contrato del repositorio de contexto del cliente."""

    def load(self) -> dict:
        """Devuelve el contexto completo. Si no existe, crea uno vacío."""
        ...

    def save(self, data: dict) -> bool:
        """Persiste el contexto completo. Devuelve True si tuvo éxito."""
        ...

    def update_usuario(self, **fields) -> bool:
        """Actualiza campos del bloque 'usuario'. Solo actualiza los que no sean None."""
        ...

    def upsert_producto(
        self,
        tipo: str,
        nombre: str,
        **fields,
    ) -> bool:
        """Inserta o actualiza un producto en 'productos_activos' (clave = nombre)."""
        ...

    def recompute_resumen(self) -> bool:
        """Recalcula y persiste 'resumen_financiero' a partir de los productos activos."""
        ...

    def clear(self) -> bool:
        """Restablece el contexto al estado vacío inicial."""
        ...


# ─── Repositorio de Productos (catálogo) ────────────────────────
@runtime_checkable
class ProductsRepository(Protocol):
    """Contrato del repositorio de productos/catálogo."""

    def list_all(self) -> list[dict]:
        """Devuelve todos los productos del catálogo."""
        ...

    def find_by_nombre(self, nombre: str) -> dict:
        """Búsqueda parcial por nombre (case-insensitive). Devuelve {} si no hay match."""
        ...

    def search_relevant(self, query: str, limit: int = 4) -> list[dict]:
        """Devuelve productos relevantes para la consulta. Si query vacía,
        devuelve los primeros `limit` productos."""
        ...
