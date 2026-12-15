"""Implementaciones de los repositorios sobre SQLite.

Pensado para la demo mejorada: los mismos datos que están en JSON, pero
en una base de datos local `finnbot.db`. Esto permite consultas SQL
eficientes y sentar las bases para migrar luego a una base de datos
real (Postgres, MySQL, etc.).

La primera vez que se construye el repositorio, si la base está vacía,
se cargan los datos desde el archivo JSON correspondiente.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import date, timedelta
from pathlib import Path

from .base_repository import (
    BaseRepository,
    ProductsRepository,
    TransactionsRepository,
    UserContextRepository,
)
from .cache import SimpleCache


_TIPOS_GASTO = {"compra", "pago"}
_TIPOS_DEUDA = {"credito", "tarjeta"}
_TIPOS_AHORRO = {"cdt", "ahorro", "cuenta"}
_LIMITE_ENDEUDAMIENTO = 0.30


# ─── Helpers comunes ─────────────────────────────────────────────
def _connect(db_path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def _row_to_dict(row: sqlite3.Row) -> dict:
    return {k: row[k] for k in row.keys()}


# ─── Transacciones (SQLite) ──────────────────────────────────────
class SqliteTransactionsRepository(BaseRepository, TransactionsRepository):
    backend_name = "sqlite"

    def __init__(self, data_dir, db_filename: str = "finnbot.db",
                 json_filename: str = "transactions.json",
                 cache_ttl: float = 15.0):
        super().__init__(data_dir)
        self._db_path = Path(data_dir) / db_filename
        self._json_path = Path(data_dir) / json_filename
        self._cache = SimpleCache(ttl_seconds=cache_ttl)
        self._init_schema()
        self._seed_from_json_if_empty()

    def _connect(self) -> sqlite3.Connection:
        return _connect(self._db_path)

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS transactions (
                    id              TEXT PRIMARY KEY,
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
                    longitud        REAL DEFAULT 0
                )
            """)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_txn_fecha ON transactions(fecha)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_txn_categoria ON transactions(categoria)")
            conn.commit()

    def _seed_from_json_if_empty(self) -> None:
        with self._connect() as conn:
            count = conn.execute("SELECT COUNT(*) FROM transactions").fetchone()[0]
            if count > 0 or not self._json_path.exists():
                return
            with open(self._json_path, encoding="utf-8") as f:
                rows = json.load(f)
            conn.executemany(
                """
                INSERT INTO transactions (
                    id, fecha, hora, tipo, canal, comercio, categoria, subcategoria,
                    monto, moneda, producto_origen, ciudad, pais, descripcion,
                    cuotas, estado, es_recurrente, latitud, longitud
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        t.get("id"), t.get("fecha"), t.get("hora", ""), t.get("tipo"),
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
                "SELECT * FROM transactions ORDER BY fecha DESC, hora DESC"
            ).fetchall()
            return [self._normalize(r) for r in rows]

    @staticmethod
    def _normalize(row: sqlite3.Row) -> dict:
        d = _row_to_dict(row)
        d["es_recurrente"] = bool(d.get("es_recurrente", 0))
        return d

    def find_by_categoria(self, categoria: str) -> list[dict]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM transactions WHERE LOWER(categoria) = LOWER(?)",
                (categoria.strip(),),
            ).fetchall()
            return [self._normalize(r) for r in rows]

    def find_by_periodo(self, fecha_inicio: str, fecha_fin: str) -> list[dict]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM transactions WHERE fecha BETWEEN ? AND ? ORDER BY fecha DESC",
                (fecha_inicio, fecha_fin),
            ).fetchall()
            return [self._normalize(r) for r in rows]

    def find_recientes(self, dias: int = 30) -> list[dict]:
        hoy = date.today()
        inicio = (hoy - timedelta(days=dias)).isoformat()
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT * FROM transactions
                WHERE fecha >= ?
                  AND tipo IN ('compra','pago')
                  AND estado = 'aprobada'
                ORDER BY fecha DESC
                """,
                (inicio,),
            ).fetchall()
            return [self._normalize(r) for r in rows]

    def find_aprobadas_del_mes(self, year: int, month: int) -> list[dict]:
        month_str = f"{year:04d}-{month:02d}"
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT * FROM transactions
                WHERE substr(fecha, 1, 7) = ?
                  AND tipo IN ('compra','pago')
                  AND estado = 'aprobada'
                ORDER BY fecha DESC
                """,
                (month_str,),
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
        self._init_schema()
        self._seed_from_json_if_empty()

    def _connect(self) -> sqlite3.Connection:
        return _connect(self._db_path)

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS usuario (
                    id                          INTEGER PRIMARY KEY CHECK (id = 1),
                    nombre                      TEXT,
                    cedula                      TEXT,
                    edad                        INTEGER,
                    ciudad                      TEXT,
                    ocupacion                   TEXT,
                    ingresos_mensuales          REAL,
                    antiguedad_cliente_anos     INTEGER,
                    perfil_riesgo               TEXT
                );

                CREATE TABLE IF NOT EXISTS productos_activos (
                    id                  TEXT PRIMARY KEY,
                    tipo                TEXT,
                    nombre              TEXT UNIQUE,
                    saldo_actual        REAL,
                    cupo_total          REAL,
                    cuota_mensual       REAL,
                    fecha_apertura      TEXT,
                    fecha_vencimiento   TEXT,
                    cuotas_pagadas      INTEGER,
                    cuotas_totales      INTEGER,
                    tasa_ea             REAL,
                    estado              TEXT
                );

                CREATE TABLE IF NOT EXISTS resumen_financiero (
                    id                                  INTEGER PRIMARY KEY CHECK (id = 1),
                    total_deudas                        REAL,
                    total_ahorros_e_inversiones         REAL,
                    cuota_mensual_total                 REAL,
                    capacidad_endeudamiento_restante    REAL,
                    indicador_salud_financiera          TEXT
                );

                CREATE TABLE IF NOT EXISTS alertas (
                    id                   INTEGER PRIMARY KEY AUTOINCREMENT,
                    tipo                 TEXT,
                    mensaje              TEXT,
                    producto_relacionado TEXT,
                    fecha                TEXT
                );

                CREATE TABLE IF NOT EXISTS context_meta (
                    key   TEXT PRIMARY KEY,
                    value TEXT
                );
            """)
            conn.commit()

    def _seed_from_json_if_empty(self) -> None:
        with self._connect() as conn:
            row = conn.execute("SELECT COUNT(*) FROM usuario").fetchone()[0]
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
                id, nombre, cedula, edad, ciudad, ocupacion,
                ingresos_mensuales, antiguedad_cliente_anos, perfil_riesgo
            ) VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                u.get("nombre"), u.get("cedula"), u.get("edad"),
                u.get("ciudad"), u.get("ocupacion"),
                u.get("ingresos_mensuales"), u.get("antiguedad_cliente_anos"),
                u.get("perfil_riesgo"),
            ),
        )
        conn.execute("DELETE FROM productos_activos")
        for p in data.get("productos_activos", []):
            conn.execute(
                """
                INSERT INTO productos_activos (
                    id, tipo, nombre, saldo_actual, cupo_total, cuota_mensual,
                    fecha_apertura, fecha_vencimiento, cuotas_pagadas,
                    cuotas_totales, tasa_ea, estado
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    p.get("id") or p.get("nombre"),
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
                id, total_deudas, total_ahorros_e_inversiones,
                cuota_mensual_total, capacidad_endeudamiento_restante,
                indicador_salud_financiera
            ) VALUES (1, ?, ?, ?, ?, ?)
            """,
            (
                r.get("total_deudas", 0),
                r.get("total_ahorros_e_inversiones", 0),
                r.get("cuota_mensual_total", 0),
                r.get("capacidad_endeudamiento_restante", 0),
                r.get("indicador_salud_financiera", "saludable"),
            ),
        )
        conn.execute("DELETE FROM alertas")
        for a in data.get("alertas", []):
            conn.execute(
                """
                INSERT INTO alertas (tipo, mensaje, producto_relacionado, fecha)
                VALUES (?, ?, ?, ?)
                """,
                (
                    a.get("tipo"), a.get("mensaje"),
                    a.get("producto_relacionado"), a.get("fecha"),
                ),
            )
        conn.execute(
            "INSERT OR REPLACE INTO context_meta (key, value) VALUES (?, ?)",
            ("ultima_actualizacion", data.get("ultima_actualizacion", "")),
        )

    def _read_all(self) -> dict:
        with self._connect() as conn:
            u_row = conn.execute("SELECT * FROM usuario WHERE id = 1").fetchone()
            productos = conn.execute(
                "SELECT * FROM productos_activos"
            ).fetchall()
            r_row = conn.execute(
                "SELECT * FROM resumen_financiero WHERE id = 1"
            ).fetchone()
            alertas = conn.execute("SELECT * FROM alertas").fetchall()
            meta = conn.execute(
                "SELECT value FROM context_meta WHERE key = 'ultima_actualizacion'"
            ).fetchone()

        usuario = {k: u_row[k] for k in u_row.keys()} if u_row else {}
        # Renombrar para mantener la forma del JSON original
        usuario["antiguedad_cliente_años"] = usuario.pop("antiguedad_cliente_anos", 0)

        productos_list = []
        for p in productos:
            d = {k: p[k] for k in p.keys()}
            productos_list.append(d)

        resumen = (
            {k: r_row[k] for k in r_row.keys()} if r_row else {}
        )

        alertas_list = [
            {k: a[k] for k in a.keys()} for a in alertas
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
        except Exception:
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
                    "INSERT OR IGNORE INTO usuario (id, nombre) VALUES (1, '')"
                )
                conn.execute(
                    f"UPDATE usuario SET {', '.join(assignments)} WHERE id = 1",
                    values,
                )
                conn.commit()
            return True
        except Exception:
            return False

    def upsert_producto(self, tipo: str, nombre: str, **fields) -> bool:
        try:
            with self._connect() as conn:
                # Mapeo de antiguedad por si llegara
                for k in ("antiguedad_cliente_años",):
                    if k in fields:
                        fields["antiguedad_cliente_anos"] = fields.pop(k)
                existing = conn.execute(
                    "SELECT id FROM productos_activos WHERE LOWER(nombre) = LOWER(?)",
                    (nombre.strip(),),
                ).fetchone()
                if existing:
                    sets = ", ".join(f"{k} = ?" for k in fields)
                    values = list(fields.values()) + [nombre.strip()]
                    conn.execute(
                        f"UPDATE productos_activos SET tipo = ?, {sets} "
                        f"WHERE LOWER(nombre) = LOWER(?)",
                        [tipo] + values,
                    )
                else:
                    cols = ["tipo", "nombre"] + list(fields.keys())
                    placeholders = ",".join("?" for _ in cols)
                    conn.execute(
                        f"INSERT INTO productos_activos ({','.join(cols)}) "
                        f"VALUES ({placeholders})",
                        [tipo, nombre] + list(fields.values()),
                    )
                conn.commit()
            return True
        except Exception:
            return False

    def recompute_resumen(self) -> bool:
        with self._connect() as conn:
            productos = conn.execute(
                "SELECT * FROM productos_activos"
            ).fetchall()
            usuario = conn.execute(
                "SELECT ingresos_mensuales FROM usuario WHERE id = 1"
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
                        id, total_deudas, total_ahorros_e_inversiones,
                        cuota_mensual_total, capacidad_endeudamiento_restante,
                        indicador_salud_financiera
                    ) VALUES (1, ?, ?, ?, ?, ?)
                    """,
                    (
                        total_deudas, total_ahorros, cuota_mensual_total,
                        capacidad, indicador,
                    ),
                )
                conn.commit()
            return True
        except Exception:
            return False

    def clear(self) -> bool:
        try:
            with self._connect() as conn:
                conn.execute("DELETE FROM productos_activos")
                conn.execute("DELETE FROM alertas")
                conn.execute(
                    """INSERT OR REPLACE INTO usuario (
                        id, nombre, cedula, edad, ciudad, ocupacion,
                        ingresos_mensuales, antiguedad_cliente_anos, perfil_riesgo
                    ) VALUES (1, '', '', 0, '', '', 0, 0, '')"""
                )
                conn.execute(
                    """INSERT OR REPLACE INTO resumen_financiero (
                        id, total_deudas, total_ahorros_e_inversiones,
                        cuota_mensual_total, capacidad_endeudamiento_restante,
                        indicador_salud_financiera
                    ) VALUES (1, 0, 0, 0, 0, 'saludable')"""
                )
                conn.execute(
                    "INSERT OR REPLACE INTO context_meta (key, value) VALUES (?, ?)",
                    ("ultima_actualizacion", ""),
                )
                conn.commit()
            return True
        except Exception:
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
        except Exception:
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
