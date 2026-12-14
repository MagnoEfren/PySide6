"""Acceso a SQLite: conexión, esquema, semillas de configuración y utilidades."""
from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable, Iterator, Optional

SCHEMA = """
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL, email TEXT UNIQUE COLLATE NOCASE,
    role TEXT NOT NULL DEFAULT 'Técnico', pin_hash TEXT DEFAULT '', active INTEGER DEFAULT 1,
    created_at TEXT);
CREATE TABLE IF NOT EXISTS clients (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL, doc_type TEXT DEFAULT 'RUC',
    doc_number TEXT NOT NULL UNIQUE, phone TEXT DEFAULT '', email TEXT DEFAULT '',
    address TEXT DEFAULT '', notes TEXT DEFAULT '', created_at TEXT);
CREATE TABLE IF NOT EXISTS installations (
    id INTEGER PRIMARY KEY, client_id INTEGER NOT NULL REFERENCES clients(id) ON DELETE CASCADE,
    name TEXT NOT NULL, location TEXT DEFAULT '', description TEXT DEFAULT '',
    contact_name TEXT DEFAULT '', contact_phone TEXT DEFAULT '', notes TEXT DEFAULT '', created_at TEXT,
    UNIQUE(client_id, name));
CREATE TABLE IF NOT EXISTS equipment (
    id INTEGER PRIMARY KEY, installation_id INTEGER NOT NULL REFERENCES installations(id) ON DELETE CASCADE,
    name TEXT NOT NULL, brand TEXT DEFAULT '', model TEXT DEFAULT '', serial TEXT DEFAULT '',
    specs TEXT DEFAULT '', created_at TEXT);
CREATE TABLE IF NOT EXISTS technicians (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL, doc_number TEXT NOT NULL UNIQUE,
    phone TEXT DEFAULT '', email TEXT DEFAULT '', specialties TEXT DEFAULT '', skills TEXT DEFAULT '',
    active INTEGER DEFAULT 1, created_at TEXT);
CREATE TABLE IF NOT EXISTS order_types (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE COLLATE NOCASE, active INTEGER DEFAULT 1);
CREATE TABLE IF NOT EXISTS order_status (
    key TEXT PRIMARY KEY, label TEXT NOT NULL, color TEXT NOT NULL, sort INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS orders (
    id INTEGER PRIMARY KEY, number TEXT NOT NULL UNIQUE,
    client_id INTEGER NOT NULL REFERENCES clients(id) ON DELETE RESTRICT,
    installation_id INTEGER REFERENCES installations(id) ON DELETE RESTRICT,
    type TEXT NOT NULL, description TEXT NOT NULL, priority TEXT DEFAULT 'normal',
    status TEXT DEFAULT 'pendiente', created_at TEXT, scheduled_date TEXT DEFAULT '',
    completed_at TEXT DEFAULT '', quote_id INTEGER, notes TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS order_technicians (
    order_id INTEGER NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
    technician_id INTEGER NOT NULL REFERENCES technicians(id) ON DELETE RESTRICT,
    PRIMARY KEY(order_id, technician_id));
CREATE TABLE IF NOT EXISTS order_materials (
    id INTEGER PRIMARY KEY, order_id INTEGER NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
    catalog_id INTEGER REFERENCES catalog_items(id) ON DELETE SET NULL, kind TEXT DEFAULT 'Material',
    description TEXT NOT NULL, unit TEXT DEFAULT 'und', quantity REAL DEFAULT 1, unit_price REAL DEFAULT 0,
    discount REAL DEFAULT 0);
CREATE TABLE IF NOT EXISTS order_activities (
    id INTEGER PRIMARY KEY, order_id INTEGER NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
    description TEXT NOT NULL, done INTEGER DEFAULT 0, created_at TEXT);
CREATE TABLE IF NOT EXISTS order_history (
    id INTEGER PRIMARY KEY, order_id INTEGER NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
    created_at TEXT, user_name TEXT, action TEXT);
CREATE TABLE IF NOT EXISTS attachments (
    id INTEGER PRIMARY KEY, order_id INTEGER NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
    kind TEXT DEFAULT 'evidencia', file_path TEXT NOT NULL, caption TEXT DEFAULT '', created_at TEXT);
CREATE TABLE IF NOT EXISTS visits (
    id INTEGER PRIMARY KEY, order_id INTEGER NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
    date TEXT NOT NULL, start_time TEXT NOT NULL, end_time TEXT NOT NULL,
    status TEXT DEFAULT 'programada', notes TEXT DEFAULT '', rescheduled_from INTEGER, created_at TEXT);
CREATE TABLE IF NOT EXISTS visit_technicians (
    visit_id INTEGER NOT NULL REFERENCES visits(id) ON DELETE CASCADE,
    technician_id INTEGER NOT NULL REFERENCES technicians(id) ON DELETE RESTRICT,
    PRIMARY KEY(visit_id, technician_id));
CREATE TABLE IF NOT EXISTS catalog_items (
    id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE COLLATE NOCASE, name TEXT NOT NULL,
    kind TEXT DEFAULT 'Material', unit TEXT DEFAULT 'und', price REAL DEFAULT 0, active INTEGER DEFAULT 1);
CREATE TABLE IF NOT EXISTS quotes (
    id INTEGER PRIMARY KEY, number TEXT NOT NULL UNIQUE,
    client_id INTEGER NOT NULL REFERENCES clients(id) ON DELETE RESTRICT,
    installation_id INTEGER REFERENCES installations(id) ON DELETE SET NULL,
    order_id INTEGER REFERENCES orders(id) ON DELETE SET NULL,
    title TEXT NOT NULL, status TEXT DEFAULT 'borrador', issue_date TEXT, valid_until TEXT,
    tax_rate REAL DEFAULT 18, notes TEXT DEFAULT '', created_at TEXT, converted_order_id INTEGER);
CREATE TABLE IF NOT EXISTS quote_items (
    id INTEGER PRIMARY KEY, quote_id INTEGER NOT NULL REFERENCES quotes(id) ON DELETE CASCADE,
    catalog_id INTEGER REFERENCES catalog_items(id) ON DELETE SET NULL, kind TEXT DEFAULT 'Material',
    description TEXT NOT NULL, unit TEXT DEFAULT 'und', quantity REAL DEFAULT 1, unit_price REAL DEFAULT 0,
    discount REAL DEFAULT 0);
CREATE TABLE IF NOT EXISTS reports (
    id INTEGER PRIMARY KEY, number TEXT NOT NULL UNIQUE,
    order_id INTEGER NOT NULL UNIQUE REFERENCES orders(id) ON DELETE CASCADE,
    status TEXT DEFAULT 'borrador', diagnosis TEXT DEFAULT '', work_done TEXT DEFAULT '',
    activities TEXT DEFAULT '', results TEXT DEFAULT '', observations TEXT DEFAULT '',
    recommendations TEXT DEFAULT '', execution_date TEXT DEFAULT '', closing_date TEXT DEFAULT '',
    tech_name TEXT DEFAULT '', tech_signature TEXT DEFAULT '', client_name TEXT DEFAULT '',
    client_signature TEXT DEFAULT '', client_conformity INTEGER DEFAULT 0, pdf_path TEXT DEFAULT '',
    created_at TEXT, updated_at TEXT);
CREATE TABLE IF NOT EXISTS activity_log (
    id INTEGER PRIMARY KEY, created_at TEXT, user_name TEXT, entity TEXT, entity_id INTEGER,
    action TEXT);
CREATE INDEX IF NOT EXISTS idx_orders_status ON orders(status);
CREATE INDEX IF NOT EXISTS idx_orders_client ON orders(client_id);
CREATE INDEX IF NOT EXISTS idx_visits_date ON visits(date);
CREATE INDEX IF NOT EXISTS idx_quotes_status ON quotes(status);
"""

DEFAULT_SETTINGS = {
    "company_name": "Mi Empresa de Servicios Técnicos",
    "company_ruc": "",
    "company_phone": "",
    "company_email": "",
    "company_address": "",
    "company_web": "",
    "company_logo": "",
    "currency_symbol": "S/",
    "currency_code": "PEN",
    "tax_name": "IGV",
    "tax_rate": "18",
    "quote_validity_days": "15",
    "order_prefix": "OS-",
    "order_next": "1",
    "quote_prefix": "COT-",
    "quote_next": "1",
    "report_prefix": "INF-",
    "report_next": "1",
    "number_digits": "4",
    "number_with_year": "1",
    "backup_dir": "",
    "auto_backup": "1",
    "last_backup": "",
    "pdf_color": "#5B4CE6",
    "report_footer": "Gracias por confiar en nuestros servicios.",
}

DEFAULT_TYPES = ["Instalación", "Mantenimiento preventivo", "Mantenimiento correctivo", "Inspección", "Reparación"]

DEFAULT_STATUS = [
    ("pendiente", "Pendiente", "#E8930C", 1),
    ("programado", "Programado", "#3B82F6", 2),
    ("en_ejecucion", "En ejecución", "#7C5CFA", 3),
    ("en_espera", "En espera", "#F2711C", 4),
    ("completado", "Completado", "#22A55B", 5),
    ("cancelado", "Cancelado", "#8B8A9C", 6),
]

DEFAULT_CATALOG = [
    ("MO-001", "Mano de obra técnica (hora)", "Mano de obra", "h", 45.0),
    ("SV-001", "Visita técnica de diagnóstico", "Servicio", "und", 80.0),
]


def now_iso() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def data_dir() -> Path:
    # Carpeta de datos del usuario (~/.filedpy)
    base = Path(os.environ.get("FILEDPY_HOME") or (Path.home() / ".filedpy"))
    for sub in ("", "attachments", "signatures", "pdf", "backups", "branding"):
        (base / sub).mkdir(parents=True, exist_ok=True)
    return base


class Database:
    """Conexión única; cada escritura se confirma al momento."""

    def __init__(self, path: Optional[Path] = None):
        self.path = Path(path) if path else data_dir() / "filedpy.db"
        self.conn: Optional[sqlite3.Connection] = None
        self.open()

    def open(self):
        self.conn = sqlite3.connect(str(self.path))
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.conn.executescript(SCHEMA)
        self._migrate()
        self._seed()

    def close(self):
        if self.conn is not None:
            self.conn.close()
            self.conn = None

    def _seed(self):
        cur = self.conn
        for k, v in DEFAULT_SETTINGS.items():
            cur.execute("INSERT OR IGNORE INTO settings(key, value) VALUES(?, ?)", (k, v))
        if not cur.execute("SELECT 1 FROM order_types LIMIT 1").fetchone():
            cur.executemany("INSERT INTO order_types(name) VALUES(?)", [(t,) for t in DEFAULT_TYPES])
        for row in DEFAULT_STATUS:
            cur.execute("INSERT OR IGNORE INTO order_status(key, label, color, sort) VALUES(?,?,?,?)", row)
        if not cur.execute("SELECT 1 FROM catalog_items LIMIT 1").fetchone():
            cur.executemany("INSERT INTO catalog_items(code, name, kind, unit, price) VALUES(?,?,?,?,?)",
                            DEFAULT_CATALOG)
        if not cur.execute("SELECT 1 FROM users LIMIT 1").fetchone():
            # Usuario inicial: solo el nombre; correo y contraseña se agregan en Configuración
            cur.execute("INSERT INTO users(name, email, role, created_at) VALUES(?,?,?,?)",
                        ("Magno", None, "Administrador", now_iso()))
        cur.commit()

    def _migrate(self):
        """Ajustes de versiones anteriores: correo opcional y nuevo usuario inicial."""
        cols = {r[1]: r for r in self.conn.execute("PRAGMA table_info(users)").fetchall()}
        if cols.get("email") and cols["email"][3] == 1:  # correo NOT NULL en la versión anterior
            with self.conn:
                self.conn.executescript("""
                    ALTER TABLE users RENAME TO users_old;
                    CREATE TABLE users (
                        id INTEGER PRIMARY KEY, name TEXT NOT NULL, email TEXT UNIQUE COLLATE NOCASE,
                        role TEXT NOT NULL DEFAULT 'Técnico', pin_hash TEXT DEFAULT '', active INTEGER DEFAULT 1,
                        created_at TEXT);
                    INSERT INTO users SELECT id, name, NULLIF(email, ''), role, pin_hash, active, created_at FROM users_old;
                    DROP TABLE users_old;""")
        with self.conn:
            self.conn.execute("""UPDATE users SET name='Magno', email=NULL
                                 WHERE name='Jesús David' AND email='jesusdavid@gmail.com'""")

    # --- Consultas ---
    def query(self, sql: str, params: Iterable[Any] = ()) -> list:
        return [dict(r) for r in self.conn.execute(sql, tuple(params)).fetchall()]

    def query_one(self, sql: str, params: Iterable[Any] = ()) -> Optional[dict]:
        row = self.conn.execute(sql, tuple(params)).fetchone()
        return dict(row) if row else None

    def scalar(self, sql: str, params: Iterable[Any] = (), default: Any = 0) -> Any:
        row = self.conn.execute(sql, tuple(params)).fetchone()
        return row[0] if row and row[0] is not None else default

    def execute(self, sql: str, params: Iterable[Any] = ()) -> int:
        with self.conn:
            cur = self.conn.execute(sql, tuple(params))
        return cur.lastrowid

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        # Bloque atómico: todo o nada
        try:
            yield self.conn
            self.conn.commit()
        except Exception:
            self.conn.rollback()
            raise

    def backup_to(self, target: Path):
        dest = sqlite3.connect(str(target))
        with dest:
            self.conn.backup(dest)
        dest.close()


_db: Optional[Database] = None


def get_db() -> Database:
    global _db
    if _db is None:
        _db = Database()
    return _db


def reset_db(path: Optional[Path] = None) -> Database:
    """Reabre la base (tras restaurar una copia o en pruebas)."""
    global _db
    if _db is not None:
        _db.close()
    _db = Database(path)
    return _db
