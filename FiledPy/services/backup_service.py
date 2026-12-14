"""Copias de seguridad (base de datos + adjuntos) y restauración."""
from __future__ import annotations

import shutil
import sqlite3
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path
from typing import List

from database import db as dbmod
from services.base import ServiceError, db, set_setting, setting

FOLDERS = ("attachments", "signatures", "branding")


def backup_dir() -> Path:
    p = Path(setting("backup_dir") or (dbmod.data_dir() / "backups"))
    p.mkdir(parents=True, exist_ok=True)
    return p


def create_backup(target_dir: str = "") -> Path:
    folder = Path(target_dir) if target_dir else backup_dir()
    folder.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    target = folder / f"filedpy_backup_{stamp}.zip"
    base = dbmod.data_dir()
    with tempfile.TemporaryDirectory() as tmp:
        snap = Path(tmp) / "filedpy.db"
        db().backup_to(snap)  # copia consistente aunque la base esté abierta
        with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.write(snap, "filedpy.db")
            for sub in FOLDERS:
                for f in (base / sub).rglob("*"):
                    if f.is_file():
                        zf.write(f, f"{sub}/{f.relative_to(base / sub).as_posix()}")
    set_setting("last_backup", datetime.now().strftime("%Y-%m-%d %H:%M"))
    return target


def list_backups() -> List[Path]:
    return sorted(backup_dir().glob("filedpy_backup_*.zip"), reverse=True)


def restore_backup(zip_path: str):
    src = Path(zip_path)
    if not src.is_file() or not zipfile.is_zipfile(src):
        raise ServiceError("El archivo seleccionado no es una copia de seguridad válida.")
    with zipfile.ZipFile(src) as zf:
        names = zf.namelist()
        if "filedpy.db" not in names:
            raise ServiceError("La copia no contiene la base de datos de FiledPy.")
        for n in names:
            if n.startswith("/") or ".." in Path(n).parts:
                raise ServiceError("La copia contiene rutas no permitidas.")
        with tempfile.TemporaryDirectory() as tmp:
            zf.extractall(tmp)
            candidate = Path(tmp) / "filedpy.db"
            try:
                con = sqlite3.connect(str(candidate))
                ok = con.execute("SELECT name FROM sqlite_master WHERE name='orders'").fetchone()
                con.execute("PRAGMA integrity_check").fetchone()
                con.close()
            except sqlite3.DatabaseError:
                ok = None
            if not ok:
                raise ServiceError("La base de datos de la copia está dañada o no es compatible.")
            # Copia de seguridad previa por si el usuario necesita volver atrás
            create_backup()
            base = dbmod.data_dir()
            current = db().path
            dbmod.get_db().close()
            shutil.copy2(candidate, current)
            for sub in FOLDERS:
                shutil.rmtree(base / sub, ignore_errors=True)
                if (Path(tmp) / sub).exists():
                    shutil.copytree(Path(tmp) / sub, base / sub)
                else:
                    (base / sub).mkdir(parents=True, exist_ok=True)
            dbmod.reset_db(current)
    _rebase_paths()


def _rebase_paths():
    """Ajusta las rutas absolutas de adjuntos a la carpeta de datos actual."""
    base = dbmod.data_dir()
    for table, col in (("attachments", "file_path"), ("reports", "tech_signature"), ("reports", "client_signature")):
        for r in db().query(f"SELECT id, {col} AS p FROM {table} WHERE {col}<>''"):
            p = Path(r["p"])
            for sub in FOLDERS:
                if sub in p.parts:
                    idx = p.parts.index(sub)
                    new = base.joinpath(*p.parts[idx:])
                    if str(new) != r["p"]:
                        db().execute(f"UPDATE {table} SET {col}=? WHERE id=?", (str(new), r["id"]))
                    break
    logo = setting("company_logo")
    if logo:
        set_setting("company_logo", str(base / "branding" / Path(logo).name))


def auto_backup_if_needed():
    """Copia automática diaria al iniciar, si está activada."""
    if setting("auto_backup", "1") != "1":
        return None
    last = setting("last_backup")
    if last[:10] == datetime.now().strftime("%Y-%m-%d"):
        return None
    if not db().scalar("SELECT COUNT(*) FROM clients"):
        return None
    path = create_backup()
    # Conserva solo las 15 copias más recientes
    for old in list_backups()[15:]:
        old.unlink(missing_ok=True)
    return path
