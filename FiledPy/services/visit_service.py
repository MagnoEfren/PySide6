"""Agenda de visitas técnicas con control de conflictos de horario."""
from __future__ import annotations

from datetime import date, timedelta
from typing import Dict, List, Optional

from database.db import now_iso
from models.entities import VISIT_STATUSES, Filters
from services import order_service
from services.base import ServiceError, check_date, check_time, db, log_activity

_SQL = """SELECT v.*, o.number AS order_number, o.status AS order_status, o.type AS order_type,
    o.description AS order_description, c.name AS client, c.phone AS client_phone,
    IFNULL(i.name,'') AS installation, IFNULL(NULLIF(i.location,''), c.address) AS address,
    IFNULL(i.contact_name,'') AS contact_name, IFNULL(NULLIF(i.contact_phone,''), c.phone) AS contact_phone,
    (SELECT GROUP_CONCAT(t.name, ', ') FROM visit_technicians vt JOIN technicians t ON t.id=vt.technician_id
     WHERE vt.visit_id=v.id) AS technicians
    FROM visits v JOIN orders o ON o.id=v.order_id JOIN clients c ON c.id=o.client_id
    LEFT JOIN installations i ON i.id=o.installation_id"""


def list_visits(date_from: str = "", date_to: str = "", f: Optional[Filters] = None) -> List[Dict]:
    f = f or Filters()
    sql = _SQL + " WHERE 1=1"
    params: list = []
    if date_from:
        sql += " AND v.date>=?"
        params.append(date_from)
    if date_to:
        sql += " AND v.date<=?"
        params.append(date_to)
    if f.text:
        sql += " AND (o.number LIKE ? OR c.name LIKE ? OR i.name LIKE ?)"
        params += [f"%{f.text}%"] * 3
    if f.status:
        sql += " AND v.status=?"
        params.append(f.status)
    if f.client_id:
        sql += " AND o.client_id=?"
        params.append(f.client_id)
    if f.technician_id:
        sql += " AND EXISTS(SELECT 1 FROM visit_technicians vt WHERE vt.visit_id=v.id AND vt.technician_id=?)"
        params.append(f.technician_id)
    return db().query(sql + " ORDER BY v.date, v.start_time", params)


def get_visit(visit_id: int) -> Optional[Dict]:
    rows = db().query(_SQL + " WHERE v.id=?", (visit_id,))
    if not rows:
        return None
    v = rows[0]
    v["technician_ids"] = [r["technician_id"] for r in
                           db().query("SELECT technician_id FROM visit_technicians WHERE visit_id=?", (visit_id,))]
    return v


def find_conflicts(tech_ids: List[int], day: str, start: str, end: str, exclude_id: int = 0) -> List[str]:
    """Visitas programadas que se cruzan en horario para los técnicos indicados."""
    if not tech_ids:
        return []
    rows = db().query(f"""SELECT t.name, v.start_time, v.end_time, o.number FROM visit_technicians vt
        JOIN visits v ON v.id=vt.visit_id JOIN technicians t ON t.id=vt.technician_id JOIN orders o ON o.id=v.order_id
        WHERE vt.technician_id IN ({','.join('?' * len(tech_ids))}) AND v.date=? AND v.status='programada'
        AND v.id<>? AND v.start_time < ? AND v.end_time > ?""", list(tech_ids) + [day, exclude_id, end, start])
    return [f"{r['name']}: {r['start_time']}–{r['end_time']} ({r['number']})" for r in rows]


def _validate(data: Dict, tech_ids: List[int], exclude_id: int = 0):
    if not data.get("order_id"):
        raise ServiceError("Seleccione la orden de servicio.", "order_id")
    o = db().query_one("SELECT status FROM orders WHERE id=?", (data["order_id"],))
    if not o:
        raise ServiceError("La orden seleccionada no existe.", "order_id")
    if o["status"] in ("completado", "cancelado") and not exclude_id:
        raise ServiceError("No se pueden programar visitas en una orden completada o cancelada.", "order_id")
    check_date(data.get("date", ""), "date")
    check_time(data.get("start_time", ""), "start_time")
    check_time(data.get("end_time", ""), "end_time")
    if data["end_time"] <= data["start_time"]:
        raise ServiceError("La hora de fin debe ser posterior a la de inicio.", "end_time")
    if not tech_ids:
        raise ServiceError("Asigne al menos un técnico a la visita.", "technicians")
    for tid in tech_ids:
        if not db().scalar("SELECT active FROM technicians WHERE id=?", (tid,)):
            raise ServiceError("Uno de los técnicos seleccionados está inactivo.", "technicians")
    conflicts = find_conflicts(tech_ids, data["date"], data["start_time"], data["end_time"], exclude_id)
    if conflicts:
        raise ServiceError("Conflicto de horario:\n• " + "\n• ".join(conflicts), "start_time")


def _sync_order(order_id: int, tech_ids: List[int], day: str):
    # Mantiene la orden coherente: técnicos de la visita y fecha programada
    current = [r["technician_id"] for r in db().query("SELECT technician_id FROM order_technicians WHERE order_id=?", (order_id,))]
    merged = sorted(set(current) | set(tech_ids))
    if merged != sorted(current):
        order_service.set_technicians(order_id, merged)
    o = db().query_one("SELECT scheduled_date FROM orders WHERE id=?", (order_id,))
    if not o["scheduled_date"] or o["scheduled_date"] > day:
        db().execute("UPDATE orders SET scheduled_date=? WHERE id=?", (day, order_id))
    order_service.auto_schedule(order_id)


def save_visit(data: Dict, tech_ids: List[int], visit_id: Optional[int] = None) -> int:
    tech_ids = sorted(set(int(t) for t in tech_ids))
    _validate(data, tech_ids, visit_id or 0)
    fields = (data["order_id"], data["date"], data["start_time"], data["end_time"], data.get("notes", "").strip())
    with db().transaction() as conn:
        if visit_id:
            conn.execute("UPDATE visits SET order_id=?, date=?, start_time=?, end_time=?, notes=? WHERE id=?",
                         fields + (visit_id,))
            conn.execute("DELETE FROM visit_technicians WHERE visit_id=?", (visit_id,))
        else:
            cur = conn.execute("INSERT INTO visits(order_id, date, start_time, end_time, notes, created_at) VALUES(?,?,?,?,?,?)",
                               fields + (now_iso(),))
            visit_id = cur.lastrowid
        conn.executemany("INSERT INTO visit_technicians(visit_id, technician_id) VALUES(?,?)",
                         [(visit_id, t) for t in tech_ids])
    _sync_order(data["order_id"], tech_ids, data["date"])
    order_service._history(data["order_id"], f"Visita programada {data['date']} {data['start_time']}–{data['end_time']}")
    log_activity("visita", visit_id, f"Visita {data['date']} {data['start_time']}")
    return visit_id


def set_status(visit_id: int, status: str):
    if status not in VISIT_STATUSES or status == "reprogramada":
        raise ServiceError("Estado de visita no válido.")
    v = get_visit(visit_id)
    if not v:
        raise ServiceError("La visita no existe.")
    if v["status"] == "reprogramada":
        raise ServiceError("La visita ya fue reprogramada; use la nueva visita.")
    db().execute("UPDATE visits SET status=? WHERE id=?", (status, visit_id))
    label = VISIT_STATUSES[status][0]
    order_service._history(v["order_id"], f"Visita del {v['date']} marcada como «{label}»")
    log_activity("visita", visit_id, f"Visita {label.lower()} ({v['order_number']})")


def reschedule(visit_id: int, day: str, start: str, end: str, reason: str = "") -> int:
    v = get_visit(visit_id)
    if not v:
        raise ServiceError("La visita no existe.")
    if v["status"] not in ("programada", "no_atendida"):
        raise ServiceError("Solo se pueden reprogramar visitas programadas o no atendidas.")
    data = {"order_id": v["order_id"], "date": day, "start_time": start, "end_time": end,
            "notes": (reason or v["notes"] or "").strip()}
    # Se libera el horario anterior; si falla, se revierte
    db().execute("UPDATE visits SET status='reprogramada' WHERE id=?", (visit_id,))
    try:
        new_id = save_visit(data, v["technician_ids"])
    except Exception:
        db().execute("UPDATE visits SET status=? WHERE id=?", (v["status"], visit_id))
        raise
    db().execute("UPDATE visits SET rescheduled_from=? WHERE id=?", (visit_id, new_id))
    order_service._history(v["order_id"], f"Visita del {v['date']} reprogramada al {day} {start}")
    return new_id


def delete_visit(visit_id: int):
    db().execute("DELETE FROM visits WHERE id=?", (visit_id,))


def summary() -> Dict:
    t = date.today()
    week_end = (t + timedelta(days=6)).isoformat()
    q = db()
    per_day = []
    for i in range(14):
        d = (t + timedelta(days=i)).isoformat()
        per_day.append((d[8:], q.scalar("SELECT COUNT(*) FROM visits WHERE date=? AND status='programada'", (d,))))
    return {
        "today": q.scalar("SELECT COUNT(*) FROM visits WHERE date=? AND status='programada'", (t.isoformat(),)),
        "week": q.scalar("SELECT COUNT(*) FROM visits WHERE date BETWEEN ? AND ? AND status='programada'",
                         (t.isoformat(), week_end)),
        "scheduled": q.scalar("SELECT COUNT(*) FROM visits WHERE date>=? AND status='programada'", (t.isoformat(),)),
        "done": q.scalar("SELECT COUNT(*) FROM visits WHERE status='realizada'"),
        "rescheduled": q.scalar("SELECT COUNT(*) FROM visits WHERE status='reprogramada'"),
        "missed": q.scalar("SELECT COUNT(*) FROM visits WHERE status='no_atendida'"),
        "overdue": q.scalar("SELECT COUNT(*) FROM visits WHERE date<? AND status='programada'", (t.isoformat(),)),
        "per_day": per_day,
    }


def days_with_visits(date_from: str, date_to: str) -> Dict[str, int]:
    rows = db().query("""SELECT date, COUNT(*) AS n FROM visits WHERE date BETWEEN ? AND ? AND status<>'reprogramada'
                         GROUP BY date""", (date_from, date_to))
    return {r["date"]: r["n"] for r in rows}
