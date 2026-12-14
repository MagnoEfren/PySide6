"""Técnicos: registro, estado derivado e historial."""
from __future__ import annotations

import sqlite3
from typing import Dict, List, Optional

from database.db import now_iso
from models.entities import Filters
from services.base import (ServiceError, check_email, check_phone, clean, db, integrity_message,
                           log_activity, require)

# Estado calculado: inactivo > asignado (órdenes activas) > disponible
_STATUS_SQL = """CASE WHEN t.active=0 THEN 'inactivo'
    WHEN EXISTS(SELECT 1 FROM order_technicians ot JOIN orders o ON o.id=ot.order_id
                WHERE ot.technician_id=t.id AND o.status IN ('programado','en_ejecucion','en_espera'))
    THEN 'asignado' ELSE 'disponible' END"""


def list_technicians(f: Optional[Filters] = None) -> List[Dict]:
    f = f or Filters()
    sql = f"""SELECT * FROM (SELECT t.*, {_STATUS_SQL} AS status,
        (SELECT COUNT(*) FROM order_technicians ot JOIN orders o ON o.id=ot.order_id
         WHERE ot.technician_id=t.id AND o.status IN ('pendiente','programado','en_ejecucion','en_espera')) AS open_orders,
        (SELECT COUNT(*) FROM order_technicians ot JOIN orders o ON o.id=ot.order_id
         WHERE ot.technician_id=t.id AND o.status='completado') AS done_orders
        FROM technicians t) WHERE 1=1"""
    params: list = []
    if f.text:
        sql += " AND (name LIKE ? OR specialties LIKE ? OR skills LIKE ? OR doc_number LIKE ?)"
        params += [f"%{f.text}%"] * 4
    if f.status:
        sql += " AND status=?"
        params.append(f.status)
    if f.tab in ("disponible", "asignado", "inactivo"):
        sql += " AND status=?"
        params.append(f.tab)
    if f.technician_id:
        sql += " AND id=?"
        params.append(f.technician_id)
    return db().query(sql + " ORDER BY name COLLATE NOCASE", params)


def get_technician(tech_id: int) -> Optional[Dict]:
    rows = db().query(f"SELECT t.*, {_STATUS_SQL} AS status FROM technicians t WHERE t.id=?", (tech_id,))
    return rows[0] if rows else None


def save_technician(data: Dict, tech_id: Optional[int] = None) -> int:
    d = clean(data)
    require(d, ["name", "doc_number", "phone"], {"name": "Nombre", "doc_number": "DNI", "phone": "Teléfono"})
    if not d["doc_number"].isdigit() or not 8 <= len(d["doc_number"]) <= 12:
        raise ServiceError("El documento debe tener entre 8 y 12 dígitos.", "doc_number")
    check_phone(d.get("phone", ""))
    check_email(d.get("email", ""))
    fields = ("name", "doc_number", "phone", "email", "specialties", "skills")
    values = [d.get(k, "") for k in fields]
    try:
        if tech_id:
            db().execute(f"UPDATE technicians SET {', '.join(k + '=?' for k in fields)} WHERE id=?", values + [tech_id])
            log_activity("tecnico", tech_id, f"Técnico actualizado: {d['name']}")
            return tech_id
        new_id = db().execute(f"INSERT INTO technicians({', '.join(fields)}, created_at) VALUES({', '.join('?' * len(fields))}, ?)",
                              values + [now_iso()])
    except sqlite3.IntegrityError as e:
        raise ServiceError(integrity_message(e, "Ya existe un técnico con ese documento."), "doc_number")
    log_activity("tecnico", new_id, f"Nuevo técnico: {d['name']}")
    return new_id


def set_active(tech_id: int, active: bool):
    if not active and db().scalar("""SELECT COUNT(*) FROM order_technicians ot JOIN orders o ON o.id=ot.order_id
            WHERE ot.technician_id=? AND o.status IN ('programado','en_ejecucion')""", (tech_id,)):
        raise ServiceError("El técnico tiene órdenes programadas o en ejecución. Reasígnelas antes de desactivarlo.")
    db().execute("UPDATE technicians SET active=? WHERE id=?", (1 if active else 0, tech_id))
    log_activity("tecnico", tech_id, "Técnico activado" if active else "Técnico desactivado")


def delete_technician(tech_id: int):
    q = db()
    if q.scalar("SELECT COUNT(*) FROM order_technicians WHERE technician_id=?", (tech_id,)) or \
            q.scalar("SELECT COUNT(*) FROM visit_technicians WHERE technician_id=?", (tech_id,)):
        raise ServiceError("No se puede eliminar: el técnico tiene servicios en su historial. Puede desactivarlo.")
    q.execute("DELETE FROM technicians WHERE id=?", (tech_id,))


def technician_history(tech_id: int) -> List[Dict]:
    return db().query("""SELECT o.id, o.number, o.type, o.status, o.created_at, o.completed_at, o.scheduled_date,
                                c.name AS client, o.description
                         FROM order_technicians ot JOIN orders o ON o.id=ot.order_id
                         JOIN clients c ON c.id=o.client_id WHERE ot.technician_id=?
                         ORDER BY o.created_at DESC""", (tech_id,))


def upcoming_visits(tech_id: int, from_date: str) -> int:
    return db().scalar("""SELECT COUNT(*) FROM visit_technicians vt JOIN visits v ON v.id=vt.visit_id
                          WHERE vt.technician_id=? AND v.status='programada' AND v.date>=?""", (tech_id, from_date))


def summary() -> Dict:
    rows = list_technicians()
    out = {"total": len(rows), "disponible": 0, "asignado": 0, "inactivo": 0}
    for r in rows:
        out[r["status"]] += 1
    out["workload"] = [(r["name"], r["open_orders"]) for r in rows if r["status"] != "inactivo"]
    return out


def technician_options(only_active: bool = True) -> List[Dict]:
    sql = f"SELECT t.id, t.name, t.specialties, {_STATUS_SQL} AS status FROM technicians t"
    if only_active:
        sql += " WHERE t.active=1"
    return db().query(sql + " ORDER BY t.name COLLATE NOCASE")
