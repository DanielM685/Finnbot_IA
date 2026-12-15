"""Implementaciones de los repositorios sobre SQLite.

Pensado para la demo mejorada: los mismos datos que están en JSON, pero
en una base de datos local `finnbot.db`. Esto permite consultas SQL
eficientes y sentar las bases para migrar luego a una base de datos
real (Postgres, MySQL, etc.).

La primera vez que se construye el repositorio, si la base está vacía,
se cargan los datos desde el archivo JSON correspondiente.

La base es multiusuario: cada repositorio solo ve las filas de su
`user_key`, y siembra ese usuario la primera vez que se usa.
"""

from __future__ import annotations

import json
import logging
import sqlite3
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


logger = logging.getLogger(__name__)


_TIPOS_GASTO = {"compra", "pago"}
_TIPOS_DEUDA = {"credito", "tarjeta"}
_TIPOS_AHORRO = {"cdt", "ahorro", "cuenta"}
_LIMITE_ENDEUDAMIENTO = 0.30

# Fallos esperables al escribir: errores de la BD o datos mal formados.
_WRITE_ERRORS = (sqlite3.Error, TypeError, ValueError, KeyError, AttributeError)


# ─── Esquema multiusuario ────────────────────────────────────────
# Cada tabla de datos de usuario se particiona por `user_key` (el archivo
# JSON de origen relativo a `data_dir`). El catálogo de productos es común.
_DEFAULT_TXN_KEY = "transactions.json"
_DEFAULT_CTX_KEY = "user_context.json"

_TRANSACTIONS_TABLE = """
    CREATE TABLE IF NOT EXISTS transactions (
        user_key        TEXT NOT NULL,
        id              TEXT NOT NULL,
        fecha           TEXT NOT NULL,
        hora            TEXT,
        tipo            TEXT NOT NULL,
        canal           TEXT,
        comercio        TEXT,
        categoria       TEXT,
        subcategoria    TEXT,
        monto           REAL NOT NULL,
        moneda          TEXT,
        producto_origen TEXT,
        ciudad          TEXT,
        pais            TEXT,
        descripcion     TEXT,
        cuotas          INTEGER DEFAULT 1,
        estado          TEXT,
        es_recurrente   INTEGER DEFAULT 0,
        latitud         REAL DEFAULT 0,
        longitud        REAL DEFAULT 0,
        PRIMARY KEY (user_key, id)
    )
"""

_CONTEXT_TABLES = {
    "usuario": """
        CREATE TABLE IF NOT EXISTS usuario (
            user_key                    TEXT PRIMARY KEY,
            nombre                      TEXT,
            cedula                      TEXT,
            edad                        INTEGER,
            ciudad                      TEXT,
            ocupacion                   TEXT,
            ingresos_mensuales          REAL,
            antiguedad_cliente_anos     INTEGER,
            perfil_riesgo               TEXT
        )
    """,
    "productos_activos": """
        CREATE TABLE IF NOT EXISTS productos_activos (
            user_key            TEXT NOT NULL,
            id                  TEXT,
            tipo                TEXT,
            nombre              TEXT,
            saldo_actual        REAL,
            cupo_total          REAL,
            cuota_mensual       REAL,
            fecha_apertura      TEXT,
            fecha_vencimiento   TEXT,
            cuotas_pagadas      INTEGER,
            cuotas_totales      INTEGER,
            tasa_ea             REAL,
            estado              TEXT,
            PRIMARY KEY (user_key, id),
            UNIQUE (user_key, nombre)
        )
    """,
    "resumen_financiero": """
        CREATE TABLE IF NOT EXISTS resumen_financiero (
            user_key                            TEXT PRIMARY KEY,
            total_deudas                        REAL,
            total_ahorros_e_inversiones         REAL,
            cuota_mensual_total                 REAL,
            capacidad_endeudamiento_restante    REAL,
            indicador_salud_financiera          TEXT
        )
    """,
    "alertas": """
        CREATE TABLE IF NOT EXISTS alertas (
            id                   INTEGER PRIMARY KEY AUTOINCREMENT,
            user_key             TEXT NOT NULL,
            tipo                 TEXT,
            mensaje              TEXT,
            producto_relacionado TEXT,
            fecha                TEXT
        )
    """,
    "context_meta": """
        CREATE TABLE IF NOT EXISTS context_meta (
            user_key TEXT NOT NULL,
            key      TEXT NOT NULL,
            value    TEXT,
            PRIMARY KEY (user_key, key)
        )
    """,
}


# ─── Helpers comunes ─────────────────────────────────────────────
def _connect(db_path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def _row_to_dict(row: sqlite3.Row) -> dict:
    return {k: row[k] for k in row.keys()}


def _create_or_migrate(
    conn: sqlite3.Connection, table: str, ddl: str, default_key: str
) -> None:
    """Crea la tabla; si existe con el esquema monousuario, la migra.

    Las filas antiguas (incluidos los cambios guardados) se asignan al
    usuario por defecto.
    """
    old_cols = [r["name"] for r in conn.execute(f"PRAGMA table_info({table})")]
    if not old_cols or "user_key" in old_cols:
        conn.execute(ddl)
        return
    conn.execute(f"ALTER TABLE {table} RENAME TO {table}_old")
    conn.execute(ddl)
    new_cols = {r["name"] for r in conn.execute(f"PRAGMA table_info({table})")}
    cols = ", ".join(c for c in old_cols if c in new_cols)
    conn.execute(
        f"INSERT INTO {table} (user_key, {cols}) SELECT ?, {cols} FROM {table}_old",
        (default_key,),
    )
    conn.execute(f"DROP TABLE {table}_old")


# ─── Transacciones (SQLite) ──────────────────────────────────────
class SqliteTransactionsRepository(BaseRepository, TransactionsRepository):
    backend_name = "sqlite"

    def __init__(self, data_dir, db_filename: str = "finnbot.db",
                 json_filename: str = "transactions.json",
                 cache_ttl: float = 15.0):
        super().__init__(data_dir)
        self._db_path = Path(data_dir) / db_filename
        self._json_path = Path(data_dir) / json_filename
        self._user_key = user_key_for(data_dir, self._json_path.resolve())
        self._cache = SimpleCache(ttl_seconds=cache_ttl, namespace=self._user_key)
        self._init_schema()
        self._seed_from_json_if_empty()

    def _connect(self) -> sqlite3.Connection:
        return _connect(self._db_path)

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            _create_or_migrate(
                conn, "transactions", _TRANSACTIONS_TABLE, _DEFAULT_TXN_KEY
            )
            conn.execute("CREATE INDEX IF NOT EXISTS idx_txn_fecha ON transactions(fecha)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_txn_categoria ON transactions(categoria)")
            conn.commit()

    def _seed_from_json_if_empty(self) -> None:
        with self._connect() as conn:
            count = conn.execute(
                "SELECT COUNT(*) FROM transactions WHERE user_key = ?",
                (self._user_key,),
            ).fetchone()[0]
            if count > 0 or not self._json_path.exists():
                return
            with open(self._json_path, encoding="utf-8") as f:
                rows = json.load(f)
            conn.executemany(
                """
                INSERT INTO transactions (
                    user_key, id, fecha, hora, tipo, canal, comercio, categoria, subcategoria,
                    monto, moneda, producto_origen, ciudad, pais, descripcion,
                    cuotas, estado, es_recurrente, latitud, longitud
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        self._user_key, t.get("id"), t.get("fecha"), t.get("hora", ""), t.get("tipo"),
                        t.get("canal"), t.get("comercio"), t.get("categoria"),
                        t.get("subcategoria"), float(t.get("monto", 0)),
                        t.get("moneda"), t.get("producto_origen"), t.get("ciudad"),
                        t.get("pais"), t.get("descripcion"),
                        int(t.get("cuotas", 1)), t.get("estado"),
                        1 if t.get("es_recurrente") else 0,
                        float(t.get("latitud", 0.0)), float(t.get("longitud", 0.0)),
                    )
                    for t in rows
                ],
            )
            conn.commit()

    def invalidate(self) -> None:
        self._cache.invalidate_all()

    # --- API del Protocol ---
    def list_all(self) -> list[dict]:
        return self._cache.get_or_set(
            "transactions:all",
            lambda: self._fetch_all_from_db(),
        )

    def _fetch_all_from_db(self) -> list[dict]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM transactions WHERE user_key = ? "
                "ORDER BY fecha DESC, hora DESC",
                (self._user_key,),
            ).fetchall()
            return [self._normalize(r) for r in rows]

    @staticmethod
    def _normalize(row: sqlite3.Row) -> dict:
        d = _row_to_dict(row)
        d.pop("user_key", None)
        d["es_recurrente"] = bool(d.get("es_recurrente", 0))
        return d

    def find_by_categoria(self, categoria: str) -> list[dict]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM transactions "
                "WHERE user_key = ? AND LOWER(categoria) = LOWER(?)",
                (self._user_key, categoria.strip()),
            ).fetchall()
            return [self._normalize(r) for r in rows]

    def find_by_periodo(self, fecha_inicio: str, fecha_fin: str) -> list[dict]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM transactions "
                "WHERE user_key = ? AND fecha BETWEEN ? AND ? ORDER BY fecha DESC",
                (self._user_key, fecha_inicio, fecha_fin),
            ).fetchall()
            return [self._normalize(r) for r in rows]

    def find_recientes(self, dias: int = 30) -> list[dict]:
        hoy = date.today()
        inicio = (hoy - timedelta(days=dias)).isoformat()
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT * FROM transactions
                WHERE user_key = ?
                  AND fecha >= ?
                  AND tipo IN ('compra','pago')
                  AND estado = 'aprobada'
                ORDER BY fecha DESC
                """,
                (self._user_key, inicio),
            ).fetchall()
            return [self._normalize(r) for r in rows]

    def find_aprobadas_del_mes(self, year: int, month: int) -> list[dict]:
        month_str = f"{year:04d}-{month:02d}"
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT * FROM transactions
                WHERE user_key = ?
                  AND substr(fecha, 1, 7) = ?
                  AND tipo IN ('compra','pago')
                  AND estado = 'aprobada'
                ORDER BY fecha DESC
                """,
                (self._user_key, month_str),
            ).fetchall()
            return [self._normalize(r) for r in rows]

    def find_aprobadas_del_mes_anterior(self, year: int, month: int) -> list[dict]:
        primer_dia = date(year, month, 1)
        mes_anterior = (primer_dia - timedelta(days=1)).replace(day=1)
        return self.find_aprobadas_del_mes(mes_anterior.year, mes_anterior.month)


# ─── Contexto de Usuario (SQLite) ────────────────────────────────
class SqliteUserContextRepository(BaseRepository, UserContextRepository):
    backend_name = "sqlite"

    def __init__(self, data_dir, db_filename: str = "finnbot.db",
                 json_filename: str = "user_context.json"):
        super().__init__(data_dir)
        self._db_path = Path(data_dir) / db_filename
        self._json_path = Path(data_dir) / json_filename
        self._user_key = user_key_for(data_dir, self._json_path.resolve())
        self._init_schema()
        self._seed_from_json_if_empty()

    def _connect(self) -> sqlite3.Connection:
        return _connect(self._db_path)

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            for table, ddl in _CONTEXT_TABLES.items():
                _create_or_migrate(conn, table, ddl, _DEFAULT_CTX_KEY)
            conn.commit()

    def _seed_from_json_if_empty(self) -> None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT COUNT(*) FROM usuario WHERE user_key = ?",
                (self._user_key,),
            ).fetchone()[0]
            if row > 0 or not self._json_path.exists():
                return
            with open(self._json_path, encoding="utf-8") as f:
                raw = json.load(f)
            self._write_all(conn, raw)
            conn.commit()

    def _write_all(self, conn: sqlite3.Connection, data: dict) -> None:
        u = data.get("usuario", {})
        conn.execute(
            """
            INSERT OR REPLACE INTO usuario (
                user_key, nombre, cedula, edad, ciudad, ocupacion,
                ingresos_mensuales, antiguedad_cliente_anos, perfil_riesgo
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                self._user_key, u.get("nombre"), u.get("cedula"), u.get("edad"),
                u.get("ciudad"), u.get("ocupacion"),
                u.get("ingresos_mensuales"),
                u.get("antiguedad_cliente_años", u.get("antiguedad_cliente_anos")),
                u.get("perfil_riesgo"),
            ),
        )
        conn.execute(
            "DELETE FROM productos_activos WHERE user_key = ?", (self._user_key,)
        )
        for p in data.get("productos_activos", []):
            conn.execute(
                """
                INSERT INTO productos_activos (
                    user_key, id, tipo, nombre, saldo_actual, cupo_total, cuota_mensual,
                    fecha_apertura, fecha_vencimiento, cuotas_pagadas,
                    cuotas_totales, tasa_ea, estado
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    self._user_key, p.get("id") or p.get("nombre"),
                    p.get("tipo"), p.get("nombre"),
                    float(p.get("saldo_actual", 0)),
                    float(p.get("cupo_total", 0)),
                    float(p.get("cuota_mensual", 0)),
                    p.get("fecha_apertura"), p.get("fecha_vencimiento"),
                    int(p.get("cuotas_pagadas", 0)),
                    int(p.get("cuotas_totales", 0)),
                    float(p.get("tasa_ea", 0)),
                    p.get("estado", "activo"),
                ),
            )
        r = data.get("resumen_financiero", {})
        conn.execute(
            """
            INSERT OR REPLACE INTO resumen_financiero (
                user_key, total_deudas, total_ahorros_e_inversiones,
                cuota_mensual_total, capacidad_endeudamiento_restante,
                indicador_salud_financiera
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                self._user_key,
                r.get("total_deudas", 0),
                r.get("total_ahorros_e_inversiones", 0),
                r.get("cuota_mensual_total", 0),
                r.get("capacidad_endeudamiento_restante", 0),
                r.get("indicador_salud_financiera", "saludable"),
            ),
        )
        conn.execute("DELETE FROM alertas WHERE user_key = ?", (self._user_key,))
        for a in data.get("alertas", []):
            conn.execute(
                """
                INSERT INTO alertas (
                    user_key, tipo, mensaje, producto_relacionado, fecha
                ) VALUES (?, ?, ?, ?, ?)
                """,
                (
                    self._user_key, a.get("tipo"), a.get("mensaje"),
                    a.get("producto_relacionado"), a.get("fecha"),
                ),
            )
        conn.execute(
            "INSERT OR REPLACE INTO context_meta (user_key, key, value) "
            "VALUES (?, ?, ?)",
            (self._user_key, "ultima_actualizacion",
             data.get("ultima_actualizacion", "")),
        )

    def _read_all(self) -> dict:
        with self._connect() as conn:
            key = (self._user_key,)
            u_row = conn.execute(
                "SELECT * FROM usuario WHERE user_key = ?", key
            ).fetchone()
            productos = conn.execute(
                "SELECT * FROM productos_activos WHERE user_key = ?", key
            ).fetchall()
            r_row = conn.execute(
                "SELECT * FROM resumen_financiero WHERE user_key = ?", key
            ).fetchone()
            alertas = conn.execute(
                "SELECT * FROM alertas WHERE user_key = ?", key
            ).fetchall()
            meta = conn.execute(
                "SELECT value FROM context_meta "
                "WHERE user_key = ? AND key = 'ultima_actualizacion'", key
            ).fetchone()

        usuario = {k: u_row[k] for k in u_row.keys()} if u_row else {}
        usuario.pop("user_key", None)
        # Renombrar para mantener la forma del JSON original
        usuario["antiguedad_cliente_años"] = usuario.pop("antiguedad_cliente_anos", 0)

        productos_list = []
        for p in productos:
            d = {k: p[k] for k in p.keys() if k != "user_key"}
            productos_list.append(d)

        resumen = (
            {k: r_row[k] for k in r_row.keys() if k != "user_key"}
            if r_row else {}
        )

        alertas_list = [
            {k: a[k] for k in a.keys() if k != "user_key"} for a in alertas
        ]

        return {
            "usuario": usuario,
            "productos_activos": productos_list,
            "resumen_financiero": resumen,
            "alertas": alertas_list,
            "ultima_actualizacion": meta["value"] if meta else "",
        }

    # --- API del Protocol ---
    def load(self) -> dict:
        return self._read_all()

    def save(self, data: dict) -> bool:
        try:
            with self._connect() as conn:
                self._write_all(conn, data)
                conn.commit()
            return True
        except _WRITE_ERRORS:
            logger.exception("No se pudo guardar el contexto (%s)", self._user_key)
            return False

    def update_usuario(self, **fields) -> bool:
        if not fields:
            return True
        assignments = []
        values = []
        for key, value in fields.items():
            if value is None:
                continue
            col = "antiguedad_cliente_anos" if key == "antiguedad_cliente_años" else key
            assignments.append(f"{col} = ?")
            values.append(value)
        if not assignments:
            return True
        try:
            with self._connect() as conn:
                # Asegurar fila inicial
                conn.execute(
                    "INSERT OR IGNORE INTO usuario (user_key, nombre) VALUES (?, '')",
                    (self._user_key,),
                )
                conn.execute(
                    f"UPDATE usuario SET {', '.join(assignments)} WHERE user_key = ?",
                    values + [self._user_key],
                )
                conn.commit()
            return True
        except _WRITE_ERRORS:
            logger.exception("No se pudo actualizar el usuario (%s)", self._user_key)
            return False

    def upsert_producto(self, tipo: str, nombre: str, **fields) -> bool:
        try:
            with self._connect() as conn:
                # Mapeo de antiguedad por si llegara
                for k in ("antiguedad_cliente_años",):
                    if k in fields:
                        fields["antiguedad_cliente_anos"] = fields.pop(k)
                existing = conn.execute(
                    "SELECT id FROM productos_activos "
                    "WHERE user_key = ? AND LOWER(nombre) = LOWER(?)",
                    (self._user_key, nombre.strip()),
                ).fetchone()
                if existing:
                    sets = ", ".join(f"{k} = ?" for k in fields)
                    values = list(fields.values()) + [self._user_key, nombre.strip()]
                    conn.execute(
                        f"UPDATE productos_activos SET tipo = ?, {sets} "
                        f"WHERE user_key = ? AND LOWER(nombre) = LOWER(?)",
                        [tipo] + values,
                    )
                else:
                    cols = ["user_key", "id", "tipo", "nombre"] + list(fields.keys())
                    placeholders = ",".join("?" for _ in cols)
                    conn.execute(
                        f"INSERT INTO productos_activos ({','.join(cols)}) "
                        f"VALUES ({placeholders})",
                        [self._user_key, nombre, tipo, nombre] + list(fields.values()),
                    )
                conn.commit()
            return True
        except _WRITE_ERRORS:
            logger.exception("No se pudo guardar el producto (%s)", self._user_key)
            return False

    def recompute_resumen(self) -> bool:
        with self._connect() as conn:
            productos = conn.execute(
                "SELECT * FROM productos_activos WHERE user_key = ?",
                (self._user_key,),
            ).fetchall()
            usuario = conn.execute(
                "SELECT ingresos_mensuales FROM usuario WHERE user_key = ?",
                (self._user_key,),
            ).fetchone()
        total_deudas = 0.0
        total_ahorros = 0.0
        cuota_mensual_total = 0.0
        for p in productos:
            tipo = (p["tipo"] or "").lower()
            saldo = float(p["saldo_actual"] or 0)
            cuota = float(p["cuota_mensual"] or 0)
            if tipo in _TIPOS_DEUDA:
                total_deudas += saldo
                cuota_mensual_total += cuota
            elif tipo in _TIPOS_AHORRO:
                total_ahorros += saldo
        ingresos = float(usuario["ingresos_mensuales"] or 0) if usuario else 0.0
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
        try:
            with self._connect() as conn:
                conn.execute(
                    """
                    INSERT OR REPLACE INTO resumen_financiero (
                        user_key, total_deudas, total_ahorros_e_inversiones,
                        cuota_mensual_total, capacidad_endeudamiento_restante,
                        indicador_salud_financiera
                    ) VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        self._user_key,
                        total_deudas, total_ahorros, cuota_mensual_total,
                        capacidad, indicador,
                    ),
                )
                conn.commit()
            return True
        except sqlite3.Error:
            logger.exception("No se pudo recalcular el resumen (%s)", self._user_key)
            return False

    def clear(self) -> bool:
        try:
            with self._connect() as conn:
                key = (self._user_key,)
                conn.execute("DELETE FROM productos_activos WHERE user_key = ?", key)
                conn.execute("DELETE FROM alertas WHERE user_key = ?", key)
                conn.execute(
                    """INSERT OR REPLACE INTO usuario (
                        user_key, nombre, cedula, edad, ciudad, ocupacion,
                        ingresos_mensuales, antiguedad_cliente_anos, perfil_riesgo
                    ) VALUES (?, '', '', 0, '', '', 0, 0, '')""",
                    key,
                )
                conn.execute(
                    """INSERT OR REPLACE INTO resumen_financiero (
                        user_key, total_deudas, total_ahorros_e_inversiones,
                        cuota_mensual_total, capacidad_endeudamiento_restante,
                        indicador_salud_financiera
                    ) VALUES (?, 0, 0, 0, 0, 'saludable')""",
                    key,
                )
                conn.execute(
                    "INSERT OR REPLACE INTO context_meta (user_key, key, value) "
                    "VALUES (?, ?, ?)",
                    (self._user_key, "ultima_actualizacion", ""),
                )
                conn.commit()
            return True
        except sqlite3.Error:
            logger.exception("No se pudo limpiar el contexto (%s)", self._user_key)
            return False


# ─── Productos / Catálogo (SQLite) ───────────────────────────────
class SqliteProductsRepository(BaseRepository, ProductsRepository):
    backend_name = "sqlite"

    def __init__(self, data_dir, db_filename: str = "finnbot.db",
                 json_filename: str = "products.json"):
        super().__init__(data_dir)
        self._db_path = Path(data_dir) / db_filename
        self._json_path = Path(data_dir) / json_filename
        self._init_schema()
        self._seed_from_json_if_empty()

    def _connect(self) -> sqlite3.Connection:
        return _connect(self._db_path)

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS products (
                    nombre        TEXT PRIMARY KEY,
                    categoria     TEXT,
                    publico       TEXT,
                    url           TEXT,
                    contenido     TEXT,
                    palabras_clave TEXT
                );
                CREATE TABLE IF NOT EXISTS product_keywords (
                    product_name TEXT,
                    keyword      TEXT,
                    FOREIGN KEY (product_name) REFERENCES products(nombre)
                );
                CREATE INDEX IF NOT EXISTS idx_product_kw ON product_keywords(keyword);
            """)
            conn.commit()

    def _seed_from_json_if_empty(self) -> None:
        with self._connect() as conn:
            row = conn.execute("SELECT COUNT(*) FROM products").fetchone()[0]
            if row > 0 or not self._json_path.exists():
                return
            with open(self._json_path, encoding="utf-8") as f:
                data = json.load(f)
            for p in data.get("productos", []):
                conn.execute(
                    """
                    INSERT INTO products (nombre, categoria, publico, url, contenido, palabras_clave)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        p.get("nombre"), p.get("categoria"),
                        p.get("publico"), p.get("url"),
                        p.get("contenido"),
                        json.dumps(p.get("palabras_clave", []), ensure_ascii=False),
                    ),
                )
                for kw in p.get("palabras_clave", []):
                    conn.execute(
                        "INSERT INTO product_keywords (product_name, keyword) VALUES (?, ?)",
                        (p.get("nombre"), kw.lower()),
                    )
            conn.commit()

    def _row_to_product(self, row: sqlite3.Row) -> dict:
        d = {k: row[k] for k in row.keys() if k != "palabras_clave"}
        raw = row["palabras_clave"]
        try:
            d["palabras_clave"] = json.loads(raw) if raw else []
        except (ValueError, TypeError):
            logger.warning(
                "palabras_clave ilegibles en el producto %r", row["nombre"],
                exc_info=True,
            )
            d["palabras_clave"] = []
        return d

    # --- API del Protocol ---
    def list_all(self) -> list[dict]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM products").fetchall()
            return [self._row_to_product(r) for r in rows]

    def find_by_nombre(self, nombre: str) -> dict:
        needle = nombre.lower()
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM products").fetchall()
            for r in rows:
                if needle in (r["nombre"] or "").lower():
                    return self._row_to_product(r)
            return {}

    def search_relevant(self, query: str, limit: int = 4) -> list[dict]:
        q = query.lower().strip()
        with self._connect() as conn:
            if not q:
                rows = conn.execute(
                    "SELECT * FROM products LIMIT ?", (limit,)
                ).fetchall()
                return [self._row_to_product(r) for r in rows]
            # Palabras de la query con >3 caracteres para hacer match por nombre
            palabras = [w for w in q.split() if len(w) > 2]
            rows = conn.execute(
                """
                SELECT DISTINCT p.* FROM products p
                LEFT JOIN product_keywords k ON k.product_name = p.nombre
                WHERE LOWER(p.nombre) LIKE ?
                   OR k.keyword IN ({})
                """.format(",".join("?" for _ in palabras)),
                tuple([f"%{q}%"] + palabras),
            ).fetchall()
            products = [self._row_to_product(r) for r in rows]
            if products:
                return products[:limit]
            fallback = conn.execute(
                "SELECT * FROM products LIMIT ?", (limit,)
            ).fetchall()
            return [self._row_to_product(r) for r in fallback]
