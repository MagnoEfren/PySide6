"""Clientes, instalaciones y equipos."""
from __future__ import annotations

import sqlite3
from typing import Dict, List, Optional

from database.db import now_iso
from models.entities import Filters
from services.base import (ServiceError, check_doc, check_email, check_phone, clean, db,
                           integrity_message, log_activity, require)

CLIENT_LABELS = {"name": "Nombre o razón social", "doc_number": "RUC/DNI"}


# --- Clientes ---
def list_clients(f: Optional[Filters] = None) -> List[Dict]:
    f = f or Filters()
    sql = """SELECT c.*,
        (SELECT COUNT(*) FROM installations i WHERE i.client_id=c.id) AS installations,
        (SELECT COUNT(*) FROM orders o WHERE o.client_id=c.id) AS orders,
        (SELECT COUNT(*) FROM orders o WHERE o.client_id=c.id AND o.status IN
            ('pendiente','programado','en_ejecucion','en_espera')) AS open_orders,
        (SELECT MAX(o.created_at) FROM orders o WHERE o.client_id=c.id) AS last_order
        FROM clients c WHERE 1=1"""
    params: list = []
    if f.text:
        sql += " AND (c.name LIKE ? OR c.doc_number LIKE ? OR c.email LIKE ? OR c.phone LIKE ?)"
        params += [f"%{f.text}%"] * 4
    if f.client_id:
        sql += " AND c.id=?"
        params.append(f.client_id)
    if f.date_from:
        sql += " AND substr(c.created_at,1,10) >= ?"
        params.append(f.date_from)
    if f.date_to:
        sql += " AND substr(c.created_at,1,10) <= ?"
        params.append(f.date_to)
    if f.tab == "active":
        sql += " AND open_orders > 0"
    elif f.tab == "empresa":
        sql += " AND c.doc_type='RUC'"
    sql += " ORDER BY c.name COLLATE NOCASE"
    return db().query(sql, params)


def get_client(client_id: int) -> Optional[Dict]:
    return db().query_one("SELECT * FROM clients WHERE id=?", (client_id,))


def save_client(data: Dict, client_id: Optional[int] = None) -> int:
    d = clean(data)
    require(d, ["name", "doc_number"], CLIENT_LABELS)
    check_doc(d.get("doc_type", "RUC"), d["doc_number"])
    check_email(d.get("email", ""))
    check_phone(d.get("phone", ""))
    fields = ("name", "doc_type", "doc_number", "phone", "email", "address", "notes")
    values = [d.get(k, "") for k in fields]
    try:
        if client_id:
            db().execute(f"UPDATE clients SET {', '.join(k + '=?' for k in fields)} WHERE id=?",
                         values + [client_id])
            log_activity("cliente", client_id, f"Cliente actualizado: {d['name']}")
            return client_id
        new_id = db().execute(f"INSERT INTO clients({', '.join(fields)}, created_at) VALUES({', '.join('?' * len(fields))}, ?)",
                              values + [now_iso()])
    except sqlite3.IntegrityError as e:
        raise ServiceError(integrity_message(e, "Ya existe un cliente con ese RUC/DNI."), "doc_number")
    log_activity("cliente", new_id, f"Nuevo cliente: {d['name']}")
    return new_id


def delete_client(client_id: int):
    c = get_client(client_id)
    if not c:
        return
    if db().scalar("SELECT COUNT(*) FROM orders WHERE client_id=?", (client_id,)):
        raise ServiceError("No se puede eliminar: el cliente tiene órdenes de servicio registradas.")
    if db().scalar("SELECT COUNT(*) FROM quotes WHERE client_id=?", (client_id,)):
        raise ServiceError("No se puede eliminar: el cliente tiene cotizaciones registradas.")
    db().execute("DELETE FROM clients WHERE id=?", (client_id,))
    log_activity("cliente", client_id, f"Cliente eliminado: {c['name']}")


def client_stats(client_id: int) -> Dict:
    q = db()
    return {
        "installations": q.scalar("SELECT COUNT(*) FROM installations WHERE client_id=?", (client_id,)),
        "equipment": q.scalar("""SELECT COUNT(*) FROM equipment e JOIN installations i ON i.id=e.installation_id
                                 WHERE i.client_id=?""", (client_id,)),
        "orders": q.scalar("SELECT COUNT(*) FROM orders WHERE client_id=?", (client_id,)),
        "open": q.scalar("""SELECT COUNT(*) FROM orders WHERE client_id=? AND status IN
                            ('pendiente','programado','en_ejecucion','en_espera')""", (client_id,)),
        "completed": q.scalar("SELECT COUNT(*) FROM orders WHERE client_id=? AND status='completado'", (client_id,)),
        "approved_amount": q.scalar("""SELECT SUM(qi.quantity*qi.unit_price*(1-qi.discount/100.0)*(1+q.tax_rate/100.0))
            FROM quotes q JOIN quote_items qi ON qi.quote_id=q.id WHERE q.client_id=? AND q.status='aprobada'""",
                                    (client_id,), 0.0),
    }


def client_history(client_id: int, installation_id: Optional[int] = None) -> List[Dict]:
    sql = """SELECT o.id, o.number, o.type, o.status, o.created_at, o.scheduled_date, o.completed_at,
                    o.description, IFNULL(i.name,'—') AS installation
             FROM orders o LEFT JOIN installations i ON i.id=o.installation_id WHERE o.client_id=?"""
    params: list = [client_id]
    if installation_id:
        sql += " AND o.installation_id=?"
        params.append(installation_id)
    return db().query(sql + " ORDER BY o.created_at DESC", params)


# --- Instalaciones ---
def list_installations(client_id: int) -> List[Dict]:
    return db().query("""SELECT i.*, (SELECT COUNT(*) FROM equipment e WHERE e.installation_id=i.id) AS equipment_count
                         FROM installations i WHERE client_id=? ORDER BY name COLLATE NOCASE""", (client_id,))


def get_installation(inst_id: int) -> Optional[Dict]:
    return db().query_one("SELECT * FROM installations WHERE id=?", (inst_id,))


def save_installation(client_id: int, data: Dict, inst_id: Optional[int] = None) -> int:
    d = clean(data)
    require(d, ["name", "location"], {"name": "Nombre de la instalación", "location": "Ubicación"})
    check_phone(d.get("contact_phone", ""), "contact_phone")
    fields = ("name", "location", "description", "contact_name", "contact_phone", "notes")
    values = [d.get(k, "") for k in fields]
    try:
        if inst_id:
            db().execute(f"UPDATE installations SET {', '.join(k + '=?' for k in fields)} WHERE id=?",
                         values + [inst_id])
            return inst_id
        new_id = db().execute(f"INSERT INTO installations(client_id, {', '.join(fields)}, created_at) VALUES(?, {', '.join('?' * len(fields))}, ?)",
                              [client_id] + values + [now_iso()])
    except sqlite3.IntegrityError as e:
        raise ServiceError(integrity_message(e, "El cliente ya tiene una instalación con ese nombre."), "name")
    log_activity("instalacion", new_id, f"Nueva instalación: {d['name']}")
    return new_id


def delete_installation(inst_id: int):
    if db().scalar("SELECT COUNT(*) FROM orders WHERE installation_id=?", (inst_id,)):
        raise ServiceError("No se puede eliminar: la instalación tiene órdenes de servicio.")
    db().execute("DELETE FROM installations WHERE id=?", (inst_id,))


# --- Equipos ---
def list_equipment(installation_id: int) -> List[Dict]:
    return db().query("SELECT * FROM equipment WHERE installation_id=? ORDER BY name COLLATE NOCASE", (installation_id,))


def count_equipment_all() -> int:
    return db().scalar("SELECT COUNT(*) FROM equipment")


def save_equipment(installation_id: int, data: Dict, eq_id: Optional[int] = None) -> int:
    d = clean(data)
    require(d, ["name"], {"name": "Nombre del equipo"})
    if d.get("serial"):
        dup = db().query_one("""SELECT id FROM equipment WHERE installation_id=? AND serial=? AND id<>?""",
                             (installation_id, d["serial"], eq_id or 0))
        if dup:
            raise ServiceError("Ya existe un equipo con ese número de serie en la instalación.", "serial")
    fields = ("name", "brand", "model", "serial", "specs")
    values = [d.get(k, "") for k in fields]
    if eq_id:
        db().execute(f"UPDATE equipment SET {', '.join(k + '=?' for k in fields)} WHERE id=?", values + [eq_id])
        return eq_id
    return db().execute(f"INSERT INTO equipment(installation_id, {', '.join(fields)}, created_at) VALUES(?, {', '.join('?' * len(fields))}, ?)",
                        [installation_id] + values + [now_iso()])


def delete_equipment(eq_id: int):
    db().execute("DELETE FROM equipment WHERE id=?", (eq_id,))


def summary() -> Dict:
    q = db()
    return {
        "clients": q.scalar("SELECT COUNT(*) FROM clients"),
        "companies": q.scalar("SELECT COUNT(*) FROM clients WHERE doc_type='RUC'"),
        "installations": q.scalar("SELECT COUNT(*) FROM installations"),
        "equipment": q.scalar("SELECT COUNT(*) FROM equipment"),
        "with_open": q.scalar("""SELECT COUNT(DISTINCT client_id) FROM orders WHERE status IN
                                 ('pendiente','programado','en_ejecucion','en_espera')"""),
    }


def client_options() -> List[Dict]:
    return db().query("SELECT id, name FROM clients ORDER BY name COLLATE NOCASE")
