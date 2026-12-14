"""Configuración: empresa, impuestos, numeración, tipos/estados y usuarios."""
from __future__ import annotations

import hashlib
import secrets
import shutil
import sqlite3
from pathlib import Path
from typing import Dict, List, Optional

from database.db import DEFAULT_SETTINGS, data_dir, now_iso
from models.entities import ROLES
from services.base import (ServiceError, check_email, check_phone, clean, db, integrity_message, require,
                           set_setting, setting)


def get_all() -> Dict[str, str]:
    out = dict(DEFAULT_SETTINGS)
    out.update({r["key"]: r["value"] for r in db().query("SELECT key, value FROM settings")})
    return out


def save_company(data: Dict):
    d = clean(data)
    require(d, ["company_name"], {"company_name": "Nombre de la empresa"})
    if d.get("company_ruc") and (not d["company_ruc"].isdigit() or len(d["company_ruc"]) != 11):
        raise ServiceError("El RUC de la empresa debe tener 11 dígitos.", "company_ruc")
    check_email(d.get("company_email", ""), "company_email")
    check_phone(d.get("company_phone", ""), "company_phone")
    for k in ("company_name", "company_ruc", "company_phone", "company_email", "company_address",
              "company_web", "report_footer", "pdf_color"):
        if k in d:
            set_setting(k, d[k])


def set_logo(source: str) -> str:
    src = Path(source)
    if not src.is_file():
        raise ServiceError("No se encontró la imagen del logotipo.")
    dest = data_dir() / "branding" / f"logo{src.suffix.lower()}"
    for old in (data_dir() / "branding").glob("logo.*"):
        old.unlink(missing_ok=True)
    shutil.copy2(src, dest)
    set_setting("company_logo", str(dest))
    return str(dest)


def clear_logo():
    p = setting("company_logo")
    if p:
        Path(p).unlink(missing_ok=True)
    set_setting("company_logo", "")


def save_finance(data: Dict):
    d = clean(data)
    require(d, ["currency_symbol", "tax_name"], {"currency_symbol": "Símbolo de moneda", "tax_name": "Nombre del impuesto"})
    try:
        rate = float(d.get("tax_rate", 0))
        days = int(d.get("quote_validity_days", 15))
    except (TypeError, ValueError):
        raise ServiceError("El impuesto y la validez deben ser numéricos.")
    if not 0 <= rate <= 100:
        raise ServiceError("El impuesto debe estar entre 0 y 100 %.", "tax_rate")
    if not 1 <= days <= 365:
        raise ServiceError("La validez debe estar entre 1 y 365 días.", "quote_validity_days")
    set_setting("currency_symbol", d["currency_symbol"])
    set_setting("currency_code", d.get("currency_code", "").upper())
    set_setting("tax_name", d["tax_name"])
    set_setting("tax_rate", f"{rate:g}")
    set_setting("quote_validity_days", str(days))


def save_numbering(data: Dict):
    d = clean(data)
    for kind in ("order", "quote", "report"):
        prefix = d.get(f"{kind}_prefix", "")
        if len(prefix) > 8:
            raise ServiceError("El prefijo no puede superar los 8 caracteres.", f"{kind}_prefix")
        try:
            nxt = int(d.get(f"{kind}_next", 1))
        except (TypeError, ValueError):
            raise ServiceError("El correlativo debe ser numérico.", f"{kind}_next")
        if nxt < 1:
            raise ServiceError("El correlativo debe ser mayor que cero.", f"{kind}_next")
        set_setting(f"{kind}_prefix", prefix)
        set_setting(f"{kind}_next", str(nxt))
    digits = int(d.get("number_digits", 4))
    if not 2 <= digits <= 8:
        raise ServiceError("Los dígitos deben estar entre 2 y 8.", "number_digits")
    set_setting("number_digits", str(digits))
    set_setting("number_with_year", "1" if d.get("number_with_year") else "0")


def preview_number(prefix: str, nxt: int, digits: int, with_year: bool) -> str:
    from datetime import date
    return f"{prefix}{str(date.today().year) + '-' if with_year else ''}{nxt:0{digits}d}"


# --- Tipos y estados ---
def save_order_type(name: str, type_id: Optional[int] = None, active: bool = True) -> int:
    name = name.strip()
    if not name:
        raise ServiceError("Escriba el nombre del tipo de servicio.")
    try:
        if type_id:
            old = db().scalar("SELECT name FROM order_types WHERE id=?", (type_id,), "")
            db().execute("UPDATE order_types SET name=?, active=? WHERE id=?", (name, 1 if active else 0, type_id))
            if old and old != name:
                db().execute("UPDATE orders SET type=? WHERE type=?", (name, old))
            return type_id
        return db().execute("INSERT INTO order_types(name) VALUES(?)", (name,))
    except sqlite3.IntegrityError as e:
        raise ServiceError(integrity_message(e, "Ya existe un tipo con ese nombre."))


def delete_order_type(type_id: int) -> bool:
    name = db().scalar("SELECT name FROM order_types WHERE id=?", (type_id,), "")
    if db().scalar("SELECT COUNT(*) FROM orders WHERE type=?", (name,)):
        db().execute("UPDATE order_types SET active=0 WHERE id=?", (type_id,))
        return False
    db().execute("DELETE FROM order_types WHERE id=?", (type_id,))
    return True


def save_status(key: str, label: str, color: str):
    label = label.strip()
    if not label:
        raise ServiceError("La etiqueta del estado no puede estar vacía.")
    db().execute("UPDATE order_status SET label=?, color=? WHERE key=?", (label, color, key))


def list_statuses() -> List[Dict]:
    return db().query("SELECT * FROM order_status ORDER BY sort")


# --- Usuarios ---
def hash_password(password: str) -> str:
    """PBKDF2 con sal aleatoria: «sal$hash»."""
    if not password:
        return ""
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt), 200_000).hex()
    return f"{salt}${digest}"


def verify_password(password: str, stored: str) -> bool:
    if not stored:
        return True
    if "$" not in stored:  # formato anterior (PIN con SHA-256)
        return stored == hashlib.sha256(("filedpy:" + password).encode("utf-8")).hexdigest()
    salt, digest = stored.split("$", 1)
    calc = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt), 200_000).hex()
    return secrets.compare_digest(calc, digest)


def list_users() -> List[Dict]:
    return db().query("SELECT id, name, email, role, active, pin_hash<>'' AS has_pin, created_at FROM users ORDER BY name")


def get_user(user_id: int) -> Optional[Dict]:
    return db().query_one("SELECT id, name, email, role, active, pin_hash<>'' AS has_pin FROM users WHERE id=?", (user_id,))


def save_user(data: Dict, user_id: Optional[int] = None, password: Optional[str] = None) -> int:
    """password: None = sin cambios, "" = quitar contraseña, texto = nueva contraseña."""
    d = clean(data)
    require(d, ["name"], {"name": "Nombre"})
    d["email"] = d.get("email") or None
    if d["email"]:
        check_email(d["email"])
    if d.get("role") not in ROLES:
        raise ServiceError("Rol no válido.", "role")
    if password and not 4 <= len(password) <= 64:
        raise ServiceError("La contraseña debe tener entre 4 y 64 caracteres.", "password")
    active = 1 if d.get("active", True) else 0
    if user_id:
        cur = db().query_one("SELECT role, active FROM users WHERE id=?", (user_id,))
        if cur["role"] == "Administrador" and (d["role"] != "Administrador" or not active):
            admins = db().scalar("SELECT COUNT(*) FROM users WHERE role='Administrador' AND active=1 AND id<>?", (user_id,))
            if not admins:
                raise ServiceError("Debe existir al menos un administrador activo.", "role")
    try:
        if user_id:
            db().execute("UPDATE users SET name=?, email=?, role=?, active=? WHERE id=?",
                         (d["name"], d["email"], d["role"], active, user_id))
        else:
            user_id = db().execute("INSERT INTO users(name, email, role, active, created_at) VALUES(?,?,?,?,?)",
                                   (d["name"], d["email"], d["role"], active, now_iso()))
    except sqlite3.IntegrityError as e:
        raise ServiceError(integrity_message(e, "Ya existe un usuario con ese correo."), "email")
    if password is not None:
        db().execute("UPDATE users SET pin_hash=? WHERE id=?", (hash_password(password), user_id))
    return user_id


def delete_user(user_id: int, current_id: int):
    if user_id == current_id:
        raise ServiceError("No puede eliminar el usuario con el que inició sesión.")
    u = db().query_one("SELECT role FROM users WHERE id=?", (user_id,))
    if u and u["role"] == "Administrador" and db().scalar(
            "SELECT COUNT(*) FROM users WHERE role='Administrador' AND active=1 AND id<>?", (user_id,)) == 0:
        raise ServiceError("Debe existir al menos un administrador activo.")
    db().execute("DELETE FROM users WHERE id=?", (user_id,))


def authenticate(user_id: int, password: str) -> Optional[Dict]:
    row = db().query_one("SELECT * FROM users WHERE id=? AND active=1", (user_id,))
    if not row or not verify_password(password, row["pin_hash"] or ""):
        return None
    return {k: row[k] for k in ("id", "name", "email", "role")}


def needs_login() -> bool:
    active = db().query("SELECT pin_hash FROM users WHERE active=1")
    return len(active) > 1 or any(r["pin_hash"] for r in active)


def default_user() -> Dict:
    row = db().query_one("SELECT id, name, email, role FROM users WHERE active=1 ORDER BY role='Administrador' DESC, id LIMIT 1")
    return row or {"id": 0, "name": "Magno", "email": None, "role": "Administrador"}
