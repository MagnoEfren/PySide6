"""Órdenes de servicio: ciclo de vida, técnicos, materiales, actividades, evidencias e historial."""
from __future__ import annotations

import shutil
import uuid
from datetime import date
from pathlib import Path
from typing import Dict, List, Optional

from database.db import data_dir, now_iso
from models.entities import ORDER_FLOW, PRIORITIES, Filters, LineItem
from services.base import ServiceError, clean, db, log_activity, next_number, require, session_user

_LIST_SQL = """SELECT o.*, c.name AS client, IFNULL(i.name,'') AS installation,
    IFNULL(i.location, c.address) AS address,
    (SELECT GROUP_CONCAT(t.name, ', ') FROM order_technicians ot JOIN technicians t ON t.id=ot.technician_id
     WHERE ot.order_id=o.id) AS technicians,
    (SELECT IFNULL(SUM(m.quantity*m.unit_price*(1-m.discount/100.0)),0) FROM order_materials m
     WHERE m.order_id=o.id) AS materials_total,
    (SELECT id FROM reports r WHERE r.order_id=o.id) AS report_id
    FROM orders o JOIN clients c ON c.id=o.client_id LEFT JOIN installations i ON i.id=o.installation_id"""


def status_map() -> Dict[str, tuple]:
    return {r["key"]: (r["label"], r["color"]) for r in db().query("SELECT * FROM order_status ORDER BY sort")}


def order_types(include_inactive: bool = False) -> List[Dict]:
    sql = "SELECT * FROM order_types" + ("" if include_inactive else " WHERE active=1")
    return db().query(sql + " ORDER BY id")


def list_orders(f: Optional[Filters] = None) -> List[Dict]:
    f = f or Filters()
    sql = _LIST_SQL + " WHERE 1=1"
    params: list = []
    if f.text:
        sql += " AND (o.number LIKE ? OR c.name LIKE ? OR o.description LIKE ? OR o.type LIKE ?)"
        params += [f"%{f.text}%"] * 4
    if f.status:
        sql += " AND o.status=?"
        params.append(f.status)
    if f.client_id:
        sql += " AND o.client_id=?"
        params.append(f.client_id)
    if f.technician_id:
        sql += " AND EXISTS(SELECT 1 FROM order_technicians ot WHERE ot.order_id=o.id AND ot.technician_id=?)"
        params.append(f.technician_id)
    if f.date_from:
        sql += " AND COALESCE(NULLIF(o.scheduled_date,''), substr(o.created_at,1,10)) >= ?"
        params.append(f.date_from)
    if f.date_to:
        sql += " AND COALESCE(NULLIF(o.scheduled_date,''), substr(o.created_at,1,10)) <= ?"
        params.append(f.date_to)
    if f.tab == "open":
        sql += " AND o.status IN ('pendiente','programado','en_ejecucion','en_espera')"
    elif f.tab == "urgent":
        sql += " AND o.priority IN ('alta','urgente') AND o.status NOT IN ('completado','cancelado')"
    elif f.tab == "closed":
        sql += " AND o.status IN ('completado','cancelado')"
    sql += """ ORDER BY CASE o.status WHEN 'en_ejecucion' THEN 0 WHEN 'programado' THEN 1 WHEN 'pendiente' THEN 2
               WHEN 'en_espera' THEN 3 ELSE 4 END,
               CASE o.priority WHEN 'urgente' THEN 0 WHEN 'alta' THEN 1 WHEN 'normal' THEN 2 ELSE 3 END, o.id DESC"""
    return db().query(sql, params)


def get_order(order_id: int) -> Optional[Dict]:
    rows = db().query(_LIST_SQL + " WHERE o.id=?", (order_id,))
    if not rows:
        return None
    o = rows[0]
    o["technician_ids"] = [r["technician_id"] for r in
                           db().query("SELECT technician_id FROM order_technicians WHERE order_id=?", (order_id,))]
    o["materials"] = list_materials(order_id)
    o["activities"] = list_activities(order_id)
    o["attachments"] = list_attachments(order_id)
    inst = db().query_one("SELECT * FROM installations WHERE id=?", (o["installation_id"],)) if o["installation_id"] else None
    o["contact_name"] = inst["contact_name"] if inst else ""
    o["contact_phone"] = inst["contact_phone"] if inst else ""
    o["client_phone"] = db().scalar("SELECT phone FROM clients WHERE id=?", (o["client_id"],), "")
    return o


def _history(order_id: int, action: str):
    db().execute("INSERT INTO order_history(order_id, created_at, user_name, action) VALUES(?,?,?,?)",
                 (order_id, now_iso(), session_user(), action))


def save_order(data: Dict, order_id: Optional[int] = None, technician_ids: Optional[List[int]] = None) -> int:
    d = clean(data)
    require(d, ["client_id", "type", "description"],
            {"client_id": "Cliente", "type": "Tipo de servicio", "description": "Descripción"})
    if d.get("priority", "normal") not in PRIORITIES:
        raise ServiceError("Prioridad no válida.", "priority")
    inst_id = d.get("installation_id") or None
    if inst_id and not db().query_one("SELECT 1 FROM installations WHERE id=? AND client_id=?", (inst_id, d["client_id"])):
        raise ServiceError("La instalación no pertenece al cliente seleccionado.", "installation_id")
    sched = d.get("scheduled_date", "")
    fields = {"client_id": d["client_id"], "installation_id": inst_id, "type": d["type"],
              "description": d["description"], "priority": d.get("priority", "normal"),
              "scheduled_date": sched, "notes": d.get("notes", "")}
    if order_id:
        old = db().query_one("SELECT * FROM orders WHERE id=?", (order_id,))
        db().execute(f"UPDATE orders SET {', '.join(k + '=?' for k in fields)} WHERE id=?",
                     list(fields.values()) + [order_id])
        changes = [k for k in fields if str(old.get(k) or "") != str(fields[k] or "")]
        if changes:
            _history(order_id, "Orden editada (" + ", ".join(_FIELD_NAMES.get(k, k) for k in changes) + ")")
    else:
        number = next_number("order", "orders")
        order_id = db().execute(
            f"INSERT INTO orders(number, status, created_at, quote_id, {', '.join(fields)}) VALUES(?,?,?,?, {', '.join('?' * len(fields))})",
            [number, "pendiente", now_iso(), d.get("quote_id")] + list(fields.values()))
        _history(order_id, f"Orden creada ({number})")
        log_activity("orden", order_id, f"Nueva orden {number}")
    if technician_ids is not None:
        set_technicians(order_id, technician_ids)
    auto_schedule(order_id)
    return order_id


def auto_schedule(order_id: int):
    """Una orden pendiente con fecha y técnicos pasa a «programado»."""
    o = db().query_one("SELECT status, scheduled_date FROM orders WHERE id=?", (order_id,))
    has_tech = db().scalar("SELECT COUNT(*) FROM order_technicians WHERE order_id=?", (order_id,))
    if o and o["status"] == "pendiente" and o["scheduled_date"] and has_tech:
        change_status(order_id, "programado", note="(fecha y técnico asignados)")


_FIELD_NAMES = {"client_id": "cliente", "installation_id": "instalación", "type": "tipo", "description": "descripción",
                "priority": "prioridad", "scheduled_date": "fecha programada", "notes": "observaciones"}


def change_status(order_id: int, new_status: str, note: str = ""):
    o = db().query_one("SELECT * FROM orders WHERE id=?", (order_id,))
    if not o:
        raise ServiceError("La orden no existe.")
    if new_status == o["status"]:
        return
    if new_status not in ORDER_FLOW.get(o["status"], []):
        labels = status_map()
        raise ServiceError(f"No se puede pasar de «{labels[o['status']][0]}» a «{labels[new_status][0]}».")
    if new_status in ("programado", "en_ejecucion") and not db().scalar(
            "SELECT COUNT(*) FROM order_technicians WHERE order_id=?", (order_id,)):
        raise ServiceError("Asigne al menos un técnico antes de programar o ejecutar la orden.")
    completed = now_iso() if new_status == "completado" else ""
    db().execute("UPDATE orders SET status=?, completed_at=? WHERE id=?", (new_status, completed, order_id))
    label = status_map()[new_status][0]
    _history(order_id, f"Estado cambiado a «{label}»" + (f" {note}" if note else ""))
    log_activity("orden", order_id, f"{o['number']}: {label}")


def set_technicians(order_id: int, technician_ids: List[int]):
    ids = sorted(set(int(t) for t in technician_ids))
    for tid in ids:
        t = db().query_one("SELECT name, active FROM technicians WHERE id=?", (tid,))
        if not t:
            raise ServiceError("Técnico no encontrado.")
        if not t["active"]:
            raise ServiceError(f"El técnico {t['name']} está inactivo.")
    o = db().query_one("SELECT status FROM orders WHERE id=?", (order_id,))
    if not ids and o and o["status"] in ("programado", "en_ejecucion"):
        raise ServiceError("Una orden programada o en ejecución necesita al menos un técnico.")
    current = {r["technician_id"] for r in db().query("SELECT technician_id FROM order_technicians WHERE order_id=?", (order_id,))}
    if current == set(ids):
        return
    with db().transaction() as conn:
        conn.execute("DELETE FROM order_technicians WHERE order_id=?", (order_id,))
        conn.executemany("INSERT INTO order_technicians(order_id, technician_id) VALUES(?,?)", [(order_id, t) for t in ids])
    names = [r["name"] for r in db().query(f"SELECT name FROM technicians WHERE id IN ({','.join('?' * len(ids))})", ids)] if ids else []
    _history(order_id, "Técnicos asignados: " + (", ".join(names) if names else "ninguno"))


def delete_order(order_id: int):
    o = db().query_one("SELECT * FROM orders WHERE id=?", (order_id,))
    if not o:
        return
    if db().scalar("SELECT COUNT(*) FROM reports WHERE order_id=? AND status='finalizado'", (order_id,)):
        raise ServiceError("No se puede eliminar: la orden tiene un informe técnico finalizado.")
    files = [r["file_path"] for r in db().query("SELECT file_path FROM attachments WHERE order_id=?", (order_id,))]
    db().execute("UPDATE quotes SET converted_order_id=NULL WHERE converted_order_id=?", (order_id,))
    db().execute("DELETE FROM orders WHERE id=?", (order_id,))
    for fp in files:
        Path(fp).unlink(missing_ok=True)
    log_activity("orden", order_id, f"Orden eliminada {o['number']}")


# --- Materiales ---
def list_materials(order_id: int) -> List[Dict]:
    rows = db().query("SELECT * FROM order_materials WHERE order_id=? ORDER BY id", (order_id,))
    for r in rows:
        r["subtotal"] = round(r["quantity"] * r["unit_price"] * (1 - r["discount"] / 100.0), 2)
    return rows


def set_materials(order_id: int, items: List[LineItem]):
    for it in items:
        if not it.description.strip():
            raise ServiceError("Cada material debe tener una descripción.")
        if it.quantity <= 0:
            raise ServiceError(f"La cantidad de «{it.description}» debe ser mayor que cero.")
        if it.unit_price < 0:
            raise ServiceError("El precio no puede ser negativo.")
    with db().transaction() as conn:
        conn.execute("DELETE FROM order_materials WHERE order_id=?", (order_id,))
        conn.executemany("""INSERT INTO order_materials(order_id, catalog_id, kind, description, unit, quantity, unit_price, discount)
                            VALUES(?,?,?,?,?,?,?,?)""",
                         [(order_id, it.catalog_id, it.kind, it.description.strip(), it.unit, it.quantity,
                           it.unit_price, it.discount) for it in items])
    _history(order_id, f"Materiales actualizados ({len(items)} ítems)")


# --- Actividades ---
def list_activities(order_id: int) -> List[Dict]:
    return db().query("SELECT * FROM order_activities WHERE order_id=? ORDER BY id", (order_id,))


def add_activity(order_id: int, description: str) -> int:
    description = description.strip()
    if not description:
        raise ServiceError("Escriba la descripción de la actividad.")
    aid = db().execute("INSERT INTO order_activities(order_id, description, created_at) VALUES(?,?,?)",
                       (order_id, description, now_iso()))
    _history(order_id, f"Actividad agregada: {description}")
    return aid


def set_activity_done(activity_id: int, done: bool):
    db().execute("UPDATE order_activities SET done=? WHERE id=?", (1 if done else 0, activity_id))


def delete_activity(activity_id: int):
    db().execute("DELETE FROM order_activities WHERE id=?", (activity_id,))


# --- Evidencias y adjuntos ---
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".bmp", ".gif", ".webp"}


def list_attachments(order_id: int, kind: str = "") -> List[Dict]:
    sql = "SELECT * FROM attachments WHERE order_id=?"
    params: list = [order_id]
    if kind:
        sql += " AND kind=?"
        params.append(kind)
    rows = db().query(sql + " ORDER BY id", params)
    for r in rows:
        r["is_image"] = Path(r["file_path"]).suffix.lower() in IMAGE_EXT
        r["exists"] = Path(r["file_path"]).exists()
    return rows


def add_attachment(order_id: int, source: str, kind: str = "evidencia", caption: str = "") -> int:
    src = Path(source)
    if not src.is_file():
        raise ServiceError(f"No se encontró el archivo: {src.name}")
    if src.stat().st_size > 25 * 1024 * 1024:
        raise ServiceError(f"El archivo {src.name} supera los 25 MB.")
    folder = data_dir() / "attachments" / str(order_id)
    folder.mkdir(parents=True, exist_ok=True)
    dest = folder / f"{uuid.uuid4().hex[:10]}{src.suffix.lower()}"
    shutil.copy2(src, dest)
    aid = db().execute("INSERT INTO attachments(order_id, kind, file_path, caption, created_at) VALUES(?,?,?,?,?)",
                       (order_id, kind, str(dest), caption or src.stem, now_iso()))
    _history(order_id, f"Adjunto agregado ({kind}): {src.name}")
    return aid


def update_attachment(att_id: int, kind: str, caption: str):
    db().execute("UPDATE attachments SET kind=?, caption=? WHERE id=?", (kind, caption.strip(), att_id))


def delete_attachment(att_id: int):
    row = db().query_one("SELECT * FROM attachments WHERE id=?", (att_id,))
    if not row:
        return
    db().execute("DELETE FROM attachments WHERE id=?", (att_id,))
    Path(row["file_path"]).unlink(missing_ok=True)
    _history(row["order_id"], f"Adjunto eliminado: {row['caption']}")


def history(order_id: int) -> List[Dict]:
    return db().query("SELECT * FROM order_history WHERE order_id=? ORDER BY id DESC", (order_id,))


# --- Resúmenes ---
def counts_by_status() -> Dict[str, int]:
    out = {k: 0 for k in ORDER_FLOW}
    for r in db().query("SELECT status, COUNT(*) AS n FROM orders GROUP BY status"):
        out[r["status"]] = r["n"]
    return out


def monthly(kind: str = "completed", months: int = 6) -> List[tuple]:
    """Órdenes por mes (completadas o creadas) de los últimos N meses."""
    names = ["Ene", "Feb", "Mar", "Abr", "May", "Jun", "Jul", "Ago", "Sep", "Oct", "Nov", "Dic"]
    today_d = date.today()
    out = []
    for back in range(months - 1, -1, -1):
        y, m = today_d.year, today_d.month - back
        while m <= 0:
            m += 12
            y -= 1
        key = f"{y}-{m:02d}"
        col = "completed_at" if kind == "completed" else "created_at"
        extra = " AND status='completado'" if kind == "completed" else ""
        n = db().scalar(f"SELECT COUNT(*) FROM orders WHERE substr({col},1,7)=?{extra}", (key,))
        out.append((names[m - 1], n))
    return out


def upcoming(limit: int = 30) -> List[Dict]:
    return db().query(_LIST_SQL + """ WHERE o.status IN ('pendiente','programado','en_ejecucion','en_espera')
        ORDER BY CASE WHEN o.scheduled_date='' THEN 1 ELSE 0 END, o.scheduled_date,
        CASE o.priority WHEN 'urgente' THEN 0 WHEN 'alta' THEN 1 ELSE 2 END LIMIT ?""", (limit,))


def order_options(statuses: Optional[tuple] = None) -> List[Dict]:
    sql = "SELECT o.id, o.number, o.status, c.name AS client FROM orders o JOIN clients c ON c.id=o.client_id"
    params: list = []
    if statuses:
        sql += f" WHERE o.status IN ({','.join('?' * len(statuses))})"
        params = list(statuses)
    return db().query(sql + " ORDER BY o.id DESC", params)
