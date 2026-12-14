"""Informes técnicos vinculados a órdenes de servicio."""
from __future__ import annotations

from typing import Dict, List, Optional

from database.db import now_iso
from models.entities import Filters
from services import order_service
from services.base import ServiceError, check_date, clean, db, log_activity, next_number, require, today

_SQL = """SELECT r.*, o.number AS order_number, o.type AS order_type, o.status AS order_status,
    o.client_id, c.name AS client, IFNULL(i.name,'') AS installation,
    (SELECT GROUP_CONCAT(t.name, ', ') FROM order_technicians ot JOIN technicians t ON t.id=ot.technician_id
     WHERE ot.order_id=o.id) AS technicians
    FROM reports r JOIN orders o ON o.id=r.order_id JOIN clients c ON c.id=o.client_id
    LEFT JOIN installations i ON i.id=o.installation_id"""

EDITABLE = ("diagnosis", "work_done", "activities", "results", "observations", "recommendations",
            "execution_date", "closing_date", "tech_name", "client_name", "client_conformity",
            "tech_signature", "client_signature")


def list_reports(f: Optional[Filters] = None) -> List[Dict]:
    f = f or Filters()
    sql = _SQL + " WHERE 1=1"
    params: list = []
    if f.text:
        sql += " AND (r.number LIKE ? OR o.number LIKE ? OR c.name LIKE ?)"
        params += [f"%{f.text}%"] * 3
    if f.status:
        sql += " AND r.status=?"
        params.append(f.status)
    if f.client_id:
        sql += " AND o.client_id=?"
        params.append(f.client_id)
    if f.technician_id:
        sql += " AND EXISTS(SELECT 1 FROM order_technicians ot WHERE ot.order_id=o.id AND ot.technician_id=?)"
        params.append(f.technician_id)
    if f.date_from:
        sql += " AND COALESCE(NULLIF(r.execution_date,''), substr(r.created_at,1,10))>=?"
        params.append(f.date_from)
    if f.date_to:
        sql += " AND COALESCE(NULLIF(r.execution_date,''), substr(r.created_at,1,10))<=?"
        params.append(f.date_to)
    if f.tab in ("borrador", "finalizado"):
        sql += " AND r.status=?"
        params.append(f.tab)
    return db().query(sql + " ORDER BY r.id DESC", params)


def get_report(report_id: int) -> Optional[Dict]:
    rows = db().query(_SQL + " WHERE r.id=?", (report_id,))
    if not rows:
        return None
    r = rows[0]
    o = order_service.get_order(r["order_id"])
    r["order"] = o
    r["materials"] = o["materials"]
    r["materials_total"] = sum(m["subtotal"] for m in o["materials"])
    r["photos_before"] = [a for a in o["attachments"] if a["kind"] == "antes" and a["is_image"] and a["exists"]]
    r["photos_after"] = [a for a in o["attachments"] if a["kind"] == "despues" and a["is_image"] and a["exists"]]
    return r


def report_for_order(order_id: int) -> Optional[int]:
    return db().scalar("SELECT id FROM reports WHERE order_id=?", (order_id,), None)


def orders_without_report() -> List[Dict]:
    return db().query("""SELECT o.id, o.number, o.status, c.name AS client FROM orders o
        JOIN clients c ON c.id=o.client_id WHERE o.status IN ('en_ejecucion','completado')
        AND NOT EXISTS(SELECT 1 FROM reports r WHERE r.order_id=o.id) ORDER BY o.id DESC""")


def create_report(order_id: int) -> int:
    if report_for_order(order_id):
        raise ServiceError("La orden ya tiene un informe técnico.")
    o = order_service.get_order(order_id)
    if not o:
        raise ServiceError("La orden no existe.")
    if o["status"] not in ("en_ejecucion", "completado"):
        raise ServiceError("Solo se crean informes de órdenes en ejecución o completadas.")
    acts = "\n".join(f"- {a['description']}" for a in o["activities"])
    number = next_number("report", "reports")
    rid = db().execute("""INSERT INTO reports(number, order_id, work_done, activities, execution_date, tech_name,
                          client_name, created_at, updated_at) VALUES(?,?,?,?,?,?,?,?,?)""",
                       (number, order_id, o["description"], acts, o["scheduled_date"] or today(),
                        o["technicians"] or "", o["contact_name"] or "", now_iso(), now_iso()))
    order_service._history(order_id, f"Informe técnico {number} creado")
    log_activity("informe", rid, f"Nuevo informe {number}")
    return rid


def save_report(report_id: int, data: Dict):
    """Guardado (también automático) del borrador."""
    r = db().query_one("SELECT status FROM reports WHERE id=?", (report_id,))
    if not r:
        raise ServiceError("El informe no existe.")
    if r["status"] == "finalizado":
        raise ServiceError("El informe está finalizado. Reábralo para editarlo.")
    d = clean({k: v for k, v in data.items() if k in EDITABLE})
    if not d:
        return
    db().execute(f"UPDATE reports SET {', '.join(k + '=?' for k in d)}, updated_at=? WHERE id=?",
                 list(d.values()) + [now_iso(), report_id])


def finalize(report_id: int):
    r = get_report(report_id)
    if not r:
        raise ServiceError("El informe no existe.")
    labels = {"diagnosis": "Diagnóstico", "work_done": "Trabajo ejecutado", "results": "Resultados",
              "tech_name": "Nombre del técnico", "client_name": "Nombre del cliente",
              "execution_date": "Fecha de ejecución", "closing_date": "Fecha de cierre"}
    require(r, list(labels), labels)
    check_date(r["execution_date"], "execution_date")
    check_date(r["closing_date"], "closing_date")
    if r["closing_date"] < r["execution_date"]:
        raise ServiceError("La fecha de cierre no puede ser anterior a la de ejecución.", "closing_date")
    if not r["tech_signature"]:
        raise ServiceError("Falta la firma del técnico.", "tech_signature")
    if not r["client_conformity"]:
        raise ServiceError("Marque la conformidad del cliente para finalizar.", "client_conformity")
    db().execute("UPDATE reports SET status='finalizado', updated_at=? WHERE id=?", (now_iso(), report_id))
    if r["order_status"] == "en_ejecucion":
        order_service.change_status(r["order_id"], "completado", note=f"al cerrar el informe {r['number']}")
    order_service._history(r["order_id"], f"Informe {r['number']} finalizado")
    log_activity("informe", report_id, f"Informe {r['number']} finalizado")


def reopen(report_id: int):
    db().execute("UPDATE reports SET status='borrador', updated_at=? WHERE id=?", (now_iso(), report_id))


def set_pdf_path(report_id: int, path: str):
    db().execute("UPDATE reports SET pdf_path=? WHERE id=?", (path, report_id))


def delete_report(report_id: int):
    r = db().query_one("SELECT * FROM reports WHERE id=?", (report_id,))
    if not r:
        return
    if r["status"] == "finalizado":
        raise ServiceError("No se puede eliminar un informe finalizado. Reábralo primero.")
    db().execute("DELETE FROM reports WHERE id=?", (report_id,))
    log_activity("informe", report_id, f"Informe eliminado {r['number']}")


def summary() -> Dict:
    q = db()
    month = today()[:7]
    return {
        "total": q.scalar("SELECT COUNT(*) FROM reports"),
        "final": q.scalar("SELECT COUNT(*) FROM reports WHERE status='finalizado'"),
        "draft": q.scalar("SELECT COUNT(*) FROM reports WHERE status='borrador'"),
        "pending": len(orders_without_report()),
        "month": q.scalar("SELECT COUNT(*) FROM reports WHERE substr(COALESCE(NULLIF(closing_date,''),created_at),1,7)=?",
                          (month,)),
        "photos": q.scalar("""SELECT COUNT(*) FROM attachments a JOIN reports r ON r.order_id=a.order_id
                              WHERE a.kind IN ('antes','despues')"""),
    }
