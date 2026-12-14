"""Usuario inicial, migración desde la versión anterior y contraseñas."""
from __future__ import annotations

import os
import sqlite3
import sys
import tempfile
from pathlib import Path

home = tempfile.mkdtemp()
os.environ["FILEDPY_HOME"] = home
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

# Base con el esquema anterior (correo obligatorio y usuario antiguo)
old = sqlite3.connect(str(Path(home) / "filedpy.db"))
old.executescript("""CREATE TABLE users (id INTEGER PRIMARY KEY, name TEXT NOT NULL, email TEXT NOT NULL UNIQUE COLLATE NOCASE,
    role TEXT NOT NULL DEFAULT 'Técnico', pin_hash TEXT DEFAULT '', active INTEGER DEFAULT 1, created_at TEXT);
    INSERT INTO users(name, email, role) VALUES('Jesús David', 'jesusdavid@gmail.com', 'Administrador');""")
old.commit()
old.close()

from services import settings_service as ss  # noqa: E402
from services.base import ServiceError  # noqa: E402

users = ss.list_users()
assert [u["name"] for u in users] == ["Magno"] and users[0]["email"] is None, users
assert not ss.needs_login()
uid = users[0]["id"]
ss.save_user({"name": "Magno Rojas", "email": "", "role": "Administrador", "active": 1}, uid, "clave-segura")
assert ss.needs_login()
assert ss.authenticate(uid, "clave-segura")["name"] == "Magno Rojas"
assert ss.authenticate(uid, "otra") is None
ss.save_user({"name": "Técnico Uno", "role": "Técnico", "active": 1})
ss.save_user({"name": "Técnico Dos", "role": "Técnico", "active": 1})  # varios sin correo
try:
    ss.save_user({"name": "X", "email": "malo", "role": "Técnico"})
    raise AssertionError("debía fallar")
except ServiceError:
    pass
ss.save_user({"name": "Magno Rojas", "role": "Administrador", "active": 1}, uid, "")
assert ss.authenticate(uid, "") is not None
print("OK usuarios:", [u["name"] for u in ss.list_users()])
