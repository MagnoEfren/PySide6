"""Utilidades comunes de los servicios: errores, validación, numeración y registro."""
from __future__ import annotations

import re
import sqlite3
from datetime import date, datetime
from typing import Dict, Iterable, Optional

from database.db import get_db, now_iso

# Fuente de datos: SQLite local (no se usan datos de ejemplo)
DATA_SOURCE = "sqlite"

_session = {"user": "Sistema"}

EMAIL_RE = re.compile(r"^[\w.+-]+@[\w-]+(\.[\w-]+)+$")
PHONE_RE = re.compile(r"^\+?[\d\s()-]{6,20}$")
TIME_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


class ServiceError(Exception):
    """Error de negocio con mensaje para mostrar al usuario."""

    def __init__(self, message: str, field: str = ""):
        super().__init__(message)
        self.field = field


def db():
    return get_db()


def set_session_user(name: str):
    _session["user"] = name or "Sistema"


def session_user() -> str:
    return _session["user"]


def log_activity(entity: str, entity_id: int, action: str):
    db().execute("INSERT INTO activity_log(created_at, user_name, entity, entity_id, action) VALUES(?,?,?,?,?)",
                 (now_iso(), session_user(), entity, entity_id, action))


# --- Validaciones ---
def clean(data: Dict) -> Dict:
    return {k: (v.strip() if isinstance(v, str) else v) for k, v in data.items()}


def require(data: Dict, fields: Iterable[str], labels: Optional[Dict[str, str]] = None):
    for f in fields:
        v = data.get(f)
        if v is None or (isinstance(v, str) and not v.strip()):
            label = (labels or {}).get(f, f)
            raise ServiceError(f"El campo «{label}» es obligatorio.", f)


def check_email(value: str, field: str = "email"):
    if value and not EMAIL_RE.match(value):
        raise ServiceError("El correo electrónico no tiene un formato válido.", field)


def check_phone(value: str, field: str = "phone"):
    if value and not PHONE_RE.match(value):
        raise ServiceError("El teléfono debe tener entre 6 y 20 dígitos.", field)


def check_doc(doc_type: str, number: str, field: str = "doc_number"):
    if not number.isdigit():
        raise ServiceError("El documento solo debe contener números.", field)
    if doc_type == "RUC" and len(number) != 11:
        raise ServiceError("El RUC debe tener 11 dígitos.", field)
    if doc_type == "DNI" and len(number) != 8:
        raise ServiceError("El DNI debe tener 8 dígitos.", field)
    if doc_type == "CE" and not 8 <= len(number) <= 12:
        raise ServiceError("El carné de extranjería debe tener entre 8 y 12 dígitos.", field)


def check_time(value: str, field: str):
    if not TIME_RE.match(value or ""):
        raise ServiceError("La hora debe tener el formato HH:MM.", field)


def check_date(value: str, field: str, required: bool = True):
    if not value:
        if required:
            raise ServiceError("La fecha es obligatoria.", field)
        return
    try:
        datetime.strptime(value, "%Y-%m-%d")
    except ValueError:
        raise ServiceError("La fecha no es válida (AAAA-MM-DD).", field)


def integrity_message(err: sqlite3.IntegrityError, duplicate: str = "Ya existe un registro con esos datos.") -> str:
    text = str(err)
    if "UNIQUE" in text:
        return duplicate
    if "FOREIGN KEY" in text:
        return "No se puede completar: el registro está relacionado con otros datos."
    return "No se pudo guardar el registro."


# --- Configuración y numeración ---
def setting(key: str, default: str = "") -> str:
    row = db().query_one("SELECT value FROM settings WHERE key=?", (key,))
    return row["value"] if row and row["value"] is not None else default


def set_setting(key: str, value: str):
    db().execute("INSERT INTO settings(key, value) VALUES(?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                 (key, str(value)))


def next_number(kind: str, table: str) -> str:
    """Genera el siguiente correlativo (OS-2026-0001) y avanza el contador."""
    prefix = setting(f"{kind}_prefix", "")
    digits = int(setting("number_digits", "4") or 4)
    with_year = setting("number_with_year", "1") == "1"
    n = int(setting(f"{kind}_next", "1") or 1)
    while True:
        middle = f"{date.today().year}-" if with_year else ""
        number = f"{prefix}{middle}{n:0{digits}d}"
        if not db().query_one(f"SELECT 1 FROM {table} WHERE number=?", (number,)):
            break
        n += 1
    set_setting(f"{kind}_next", str(n + 1))
    return number


def money(value: float) -> str:
    symbol = setting("currency_symbol", "S/")
    return f"{symbol} {value:,.2f}"


def today() -> str:
    return date.today().isoformat()


def fmt_date(value: str) -> str:
    """AAAA-MM-DD -> DD/MM/AAAA."""
    if not value:
        return "—"
    try:
        return datetime.strptime(value[:10], "%Y-%m-%d").strftime("%d/%m/%Y")
    except ValueError:
        return value


def relative_days(value: str) -> str:
    """Texto relativo: «hoy», «en 3 días», «hace 2 días»."""
    if not value:
        return "Sin fecha"
    try:
        d = datetime.strptime(value[:10], "%Y-%m-%d").date()
    except ValueError:
        return value
    diff = (d - date.today()).days
    if diff == 0:
        return "Hoy"
    if diff == 1:
        return "Mañana"
    if diff == -1:
        return "Ayer"
    return f"En {diff} días" if diff > 0 else f"Hace {-diff} días"
