"""Implementaciones de los repositorios sobre archivos JSON.

Mantiene el comportamiento original (cargar/escribir el JSON completo)
para garantizar compatibilidad al 100% con la demo. La lectura usa un
caché pequeño para evitar releer el archivo en cada llamada.
"""

from __future__ import annotations

import copy
import json
from datetime import date, timedelta
from pathlib import Path

from .base_repository import (
    BaseRepository,
    ProductsRepository,
    TransactionsRepository,
    UserContextRepository,
    user_key_for,
)
from .cache import SimpleCache


# ─── Constantes de dominio (mismas que tenía user_context.py) ────
_TIPOS_GASTO = {"compra", "pago"}
_TIPOS_DEUDA = {"credito", "tarjeta"}
_TIPOS_AHORRO = {"cdt", "ahorro", "cuenta"}
_LIMITE_ENDEUDAMIENTO = 0.30

_EMPTY_CONTEXT: dict = {
    "usuario": {
        "nombre": "",
        "cedula": "",
        "edad": 0,
        "ciudad": "",
        "ocupacion": "",
        "ingresos_mensuales": 0,
        "antiguedad_cliente_años": 0,
        "perfil_riesgo": "",
    },
    "productos_activos": [],
    "resumen_financiero": {
        "total_deudas": 0,
        "total_ahorros_e_inversiones": 0,
        "cuota_mensual_total": 0,
        "capacidad_endeudamiento_restante": 0,
        "indicador_salud_financiera": "saludable",
    },
    "alertas": [],
    "ultima_actualizacion": "",
}


# ─── Transacciones (JSON) ────────────────────────────────────────
class JsonTransactionsRepository(BaseRepository, TransactionsRepository):
    backend_name = "json"

    def __init__(self, data_dir, filename: str = "transactions.json",
                 cache_ttl: float = 30.0):
        super().__init__(data_dir)
        self._path = Path(data_dir) / filename
        self._cache = SimpleCache(
            ttl_seconds=cache_ttl, namespace=user_key_for(data_dir, self._path.resolve())
        )

    def _load(self) -> list[dict]:
        return self._cache.get_or_set(
            "transactions",
            lambda: self._read_disk(),
        )

    def _read_disk(self) -> list[dict]:
        with open(self._path, encoding="utf-8") as f:
            return json.load(f)

    def invalidate(self) -> None:
        self._cache.invalidate("transactions")

    # --- API del Protocol ---
    def list_all(self) -> list[dict]:
        return list(self._load())

    def find_by_categoria(self, categoria: str) -> list[dict]:
        needle = categoria.strip().lower()
        return [
            t for t in self._load()
            if t.get("categoria", "").lower() == needle
        ]

    def find_by_periodo(self, fecha_inicio: str, fecha_fin: str) -> list[dict]:
        inicio = date.fromisoformat(fecha_inicio)
        fin = date.fromisoformat(fecha_fin)
        return [
            t for t in self._load()
            if inicio <= date.fromisoformat(t["fecha"]) <= fin
        ]

    def find_recientes(self, dias: int = 30) -> list[dict]:
        hoy = date.today()
        inicio = hoy - timedelta(days=dias)
        return [
            t for t in self._load()
            if t.get("tipo") in _TIPOS_GASTO
            and t.get("estado") == "aprobada"
            and date.fromisoformat(t["fecha"]) >= inicio
        ]

    def find_aprobadas_del_mes(self, year: int, month: int) -> list[dict]:
        return [
            t for t in self._load()
            if t.get("estado") == "aprobada"
            and t.get("tipo") in _TIPOS_GASTO
            and date.fromisoformat(t["fecha"]).year == year
            and date.fromisoformat(t["fecha"]).month == month
        ]

    def find_aprobadas_del_mes_anterior(self, year: int, month: int) -> list[dict]:
        primer_dia = date(year, month, 1)
        mes_anterior = (primer_dia - timedelta(days=1)).replace(day=1)
        return self.find_aprobadas_del_mes(mes_anterior.year, mes_anterior.month)


# ─── Contexto de Usuario (JSON) ─────────────────────────────────
class JsonUserContextRepository(BaseRepository, UserContextRepository):
    backend_name = "json"

    def __init__(self, data_dir, filename: str = "user_context.json",
                 cache_ttl: float = 30.0):
        super().__init__(data_dir)
        self._path = Path(data_dir) / filename
        self._cache = SimpleCache(
            ttl_seconds=cache_ttl, namespace=user_key_for(data_dir, self._path.resolve())
        )

    def _key(self) -> str:
        return "context"

    def invalidate(self) -> None:
        self._cache.invalidate(self._key())

    def _read_disk(self) -> dict:
        if not self._path.exists():
            data = copy.deepcopy(_EMPTY_CONTEXT)
            self._write_disk(data)
            return data
        with open(self._path, encoding="utf-8") as f:
            return json.load(f)

    def _write_disk(self, data: dict) -> None:
        with open(self._path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    def _load(self) -> dict:
        return self._cache.get_or_set(self._key(), self._read_disk)

    # --- API del Protocol ---
    def load(self) -> dict:
        return copy.deepcopy(self._load())

    def save(self, data: dict) -> bool:
        try:
            self._write_disk(data)
            self.invalidate()
            return True
        except OSError:
            return False

    def update_usuario(self, **fields) -> bool:
        ctx = self.load()
        u = ctx["usuario"]
        for key, value in fields.items():
            if value is not None:
                u[key] = value
        return self.save(ctx)

    def upsert_producto(
        self,
        tipo: str,
        nombre: str,
        **fields,
    ) -> bool:
        ctx = self.load()
        key = nombre.strip().lower()
        for producto in ctx["productos_activos"]:
            if producto["nombre"].strip().lower() == key:
                producto["tipo"] = tipo
                for k, v in fields.items():
                    producto[k] = v
                return self.save(ctx)
        nuevo = {"tipo": tipo, "nombre": nombre, **fields}
        ctx["productos_activos"].append(nuevo)
        return self.save(ctx)

    def recompute_resumen(self) -> bool:
        ctx = self.load()
        total_deudas = 0.0
        total_ahorros = 0.0
        cuota_mensual_total = 0.0
        for p in ctx["productos_activos"]:
            tipo = p.get("tipo", "").lower()
            saldo = float(p.get("saldo_actual", 0))
            cuota = float(p.get("cuota_mensual", 0))
            if tipo in _TIPOS_DEUDA:
                total_deudas += saldo
                cuota_mensual_total += cuota
            elif tipo in _TIPOS_AHORRO:
                total_ahorros += saldo
        ingresos = float(ctx["usuario"].get("ingresos_mensuales", 0))
        limite_cuota = ingresos * _LIMITE_ENDEUDAMIENTO
        capacidad = max(0.0, limite_cuota - cuota_mensual_total)
        if ingresos > 0:
            ratio = cuota_mensual_total / ingresos
            if ratio < 0.30:
                indicador = "saludable"
            elif ratio <= 0.40:
                indicador = "moderado"
            else:
                indicador = "en riesgo"
        else:
            indicador = "saludable"
        ctx["resumen_financiero"] = {
            "total_deudas": total_deudas,
            "total_ahorros_e_inversiones": total_ahorros,
            "cuota_mensual_total": cuota_mensual_total,
            "capacidad_endeudamiento_restante": capacidad,
            "indicador_salud_financiera": indicador,
        }
        return self.save(ctx)

    def clear(self) -> bool:
        return self.save(copy.deepcopy(_EMPTY_CONTEXT))


# ─── Productos / Catálogo (JSON) ─────────────────────────────────
class JsonProductsRepository(BaseRepository, ProductsRepository):
    backend_name = "json"

    def __init__(self, data_dir, filename: str = "products.json",
                 cache_ttl: float = 60.0):
        super().__init__(data_dir)
        self._path = Path(data_dir) / filename
        self._cache = SimpleCache(ttl_seconds=cache_ttl)

    def _load(self) -> list[dict]:
        return self._cache.get_or_set(
            "products",
            lambda: json.load(open(self._path, encoding="utf-8"))["productos"],
        )

    def invalidate(self) -> None:
        self._cache.invalidate("products")

    # --- API del Protocol ---
    def list_all(self) -> list[dict]:
        return list(self._load())

    def find_by_nombre(self, nombre: str) -> dict:
        needle = nombre.lower()
        for p in self._load():
            if needle in p.get("nombre", "").lower():
                return p
        return {}

    def search_relevant(self, query: str, limit: int = 4) -> list[dict]:
        productos = self._load()
        q = query.lower()
        if not q:
            return productos[:limit]
        relevantes = [
            p for p in productos
            if any(kw in q for kw in p.get("palabras_clave", []))
            or any(palabra in q for palabra in p.get("nombre", "").lower().split())
        ]
        return relevantes if relevantes else productos[:limit]
