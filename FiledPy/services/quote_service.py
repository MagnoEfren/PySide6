"""Cotizaciones: ítems, totales, estados y conversión en orden de servicio."""
from __future__ import annotations

from datetime import date, timedelta
from typing import Dict, List, Optional

from database.db import now_iso
from models.entities import QUOTE_STATUSES, Filters, LineItem, Totals
from services import order_service
from services.base import (ServiceError, check_date, clean, db, log_activity, next_number, require,
                           setting, today)

QUOTE_FLOW = {
    "borrador": ["enviada"],
    "enviada": ["aprobada", "rechazada", "borrador"],
    "aprobada": [],
    "rechazada": ["borrador"],
    "vencida": ["borrador"],
}

_TOTAL_SQL = """(SELECT IFNULL(SUM(qi.quantity*qi.unit_price*(1-qi.discount/100.0)),0) FROM quote_items qi
                  WHERE qi.quote_id=q.id)"""


def refresh_expired():
    """Marca como vencidas las cotizaciones sin respuesta cuya validez ya pasó."""
    db().execute("UPDATE quotes SET status='vencida' WHERE status IN ('borrador','enviada') AND valid_until<>'' AND valid_until<?",
                 (today(),))


def compute_totals(items: List[LineItem], tax_rate: float) -> Totals:
    gross = sum(i.quantity * i.unit_price for i in items)
    subtotal = round(sum(i.subtotal for i in items), 2)
    tax = round(subtotal * tax_rate / 100.0, 2)
    return Totals(subtotal=subtotal, discount=round(gross - subtotal, 2), tax=tax,
                  total=round(subtotal + tax, 2), lines=items)


def list_quotes(f: Optional[Filters] = None) -> List[Dict]:
    refresh_expired()
    f = f or Filters()
    sql = f"""SELECT q.*, c.name AS client, {_TOTAL_SQL} AS subtotal,
        {_TOTAL_SQL}*(1+q.tax_rate/100.0) AS total,
        (SELECT COUNT(*) FROM quote_items qi WHERE qi.quote_id=q.id) AS items_count,
        (SELECT number FROM orders o WHERE o.id=COALESCE(q.converted_order_id, q.order_id)) AS order_number
        FROM quotes q JOIN clients c ON c.id=q.client_id WHERE 1=1"""
    params: list = []
    if f.text:
        sql += " AND (q.number LIKE ? OR c.name LIKE ? OR q.title LIKE ?)"
        params += [f"%{f.text}%"] * 3
    if f.status:
        sql += " AND q.status=?"
        params.append(f.status)
    if f.client_id:
        sql += " AND q.client_id=?"
        params.append(f.client_id)
    if f.date_from:
        sql += " AND q.issue_date>=?"
        params.append(f.date_from)
    if f.date_to:
        sql += " AND q.issue_date<=?"
        params.append(f.date_to)
    if f.tab == "pending":
        sql += " AND q.status IN ('borrador','enviada')"
    elif f.tab == "approved":
        sql += " AND q.status='aprobada'"
    return db().query(sql + " ORDER BY q.id DESC", params)


def get_items(quote_id: int) -> List[LineItem]:
    return [LineItem(description=r["description"], quantity=r["quantity"], unit_price=r["unit_price"],
                     discount=r["discount"], unit=r["unit"], kind=r["kind"], catalog_id=r["catalog_id"], id=r["id"])
            for r in db().query("SELECT * FROM quote_items WHERE quote_id=? ORDER BY id", (quote_id,))]


def get_quote(quote_id: int) -> Optional[Dict]:
    refresh_expired()
    q = db().query_one("""SELECT q.*, c.name AS client, c.doc_type, c.doc_number, c.address AS client_address,
        c.email AS client_email, c.phone AS client_phone, IFNULL(i.name,'') AS installation,
        (SELECT number FROM orders o WHERE o.id=q.order_id) AS order_number,
        (SELECT number FROM orders o WHERE o.id=q.converted_order_id) AS converted_number
        FROM quotes q JOIN clients c ON c.id=q.client_id LEFT JOIN installations i ON i.id=q.installation_id
        WHERE q.id=?""", (quote_id,))
    if not q:
        return None
    q["items"] = get_items(quote_id)
    q["totals"] = compute_totals(q["items"], q["tax_rate"])
    return q


def save_quote(data: Dict, items: Optional[List[LineItem]] = None, quote_id: Optional[int] = None) -> int:
    d = clean(data)
    require(d, ["client_id", "title"], {"client_id": "Cliente", "title": "Título o asunto"})
    check_date(d.get("issue_date", ""), "issue_date")
    check_date(d.get("valid_until", ""), "valid_until")
    if d["valid_until"] < d["issue_date"]:
        raise ServiceError("La fecha de vencimiento no puede ser anterior a la emisión.", "valid_until")
    tax = float(d.get("tax_rate", setting("tax_rate", "18")) or 0)
    if not 0 <= tax <= 100:
        raise ServiceError("El impuesto debe estar entre 0 y 100 %.", "tax_rate")
    if d.get("order_id"):
        o = db().query_one("SELECT client_id FROM orders WHERE id=?", (d["order_id"],))
        if not o or o["client_id"] != int(d["client_id"]):
            raise ServiceError("La orden vinculada no pertenece al cliente.", "order_id")
    inst = d.get("installation_id") or None
    fields = {"client_id": d["client_id"], "installation_id": inst, "order_id": d.get("order_id") or None,
              "title": d["title"], "issue_date": d["issue_date"], "valid_until": d["valid_until"],
              "tax_rate": tax, "notes": d.get("notes", "")}
    if quote_id:
        cur = db().query_one("SELECT status FROM quotes WHERE id=?", (quote_id,))
        if cur["status"] in ("aprobada",):
            raise ServiceError("Una cotización aprobada no se puede modificar.")
        db().execute(f"UPDATE quotes SET {', '.join(k + '=?' for k in fields)} WHERE id=?",
                     list(fields.values()) + [quote_id])
        if cur["status"] == "vencida" and d["valid_until"] >= today():
            db().execute("UPDATE quotes SET status='borrador' WHERE id=?", (quote_id,))
    else:
        number = next_number("quote", "quotes")
        quote_id = db().execute(
            f"INSERT INTO quotes(number, status, created_at, {', '.join(fields)}) VALUES(?,?,?, {', '.join('?' * len(fields))})",
            [number, "borrador", now_iso()] + list(fields.values()))
        log_activity("cotizacion", quote_id, f"Nueva cotización {number}")
    if items is not None:
        set_items(quote_id, items)
    return quote_id


def set_items(quote_id: int, items: List[LineItem]):
    st = db().scalar("SELECT status FROM quotes WHERE id=?", (quote_id,), "")
    if st == "aprobada":
        raise ServiceError("Una cotización aprobada no se puede modificar.")
    for it in items:
        if not it.description.strip():
            raise ServiceError("Cada ítem debe tener una descripción.")
        if it.quantity <= 0:
            raise ServiceError(f"La cantidad de «{it.description}» debe ser mayor que cero.")
        if it.unit_price < 0 or not 0 <= it.discount <= 100:
            raise ServiceError(f"Revise el precio o el descuento de «{it.description}».")
    with db().transaction() as conn:
        conn.execute("DELETE FROM quote_items WHERE quote_id=?", (quote_id,))
        conn.executemany("""INSERT INTO quote_items(quote_id, catalog_id, kind, description, unit, quantity, unit_price, discount)
                            VALUES(?,?,?,?,?,?,?,?)""",
                         [(quote_id, it.catalog_id, it.kind, it.description.strip(), it.unit, it.quantity,
                           it.unit_price, it.discount) for it in items])


def set_status(quote_id: int, status: str):
    q = get_quote(quote_id)
    if not q:
        raise ServiceError("La cotización no existe.")
    if status not in QUOTE_FLOW.get(q["status"], []):
        raise ServiceError(f"No se puede pasar de «{QUOTE_STATUSES[q['status']][0]}» a «{QUOTE_STATUSES[status][0]}».")
    if status in ("enviada", "aprobada") and not q["items"]:
        raise ServiceError("Agregue al menos un ítem a la cotización.")
    if status == "borrador" and q["valid_until"] < today():
        # Al reabrir una vencida se renueva la validez
        days = int(setting("quote_validity_days", "15") or 15)
        db().execute("UPDATE quotes SET valid_until=? WHERE id=?",
                     ((date.today() + timedelta(days=days)).isoformat(), quote_id))
    db().execute("UPDATE quotes SET status=? WHERE id=?", (status, quote_id))
    log_activity("cotizacion", quote_id, f"{q['number']}: {QUOTE_STATUSES[status][0]}")


def convert_to_order(quote_id: int, order_type: str, scheduled_date: str = "", priority: str = "normal") -> int:
    q = get_quote(quote_id)
    if not q:
        raise ServiceError("La cotización no existe.")
    if q["status"] != "aprobada":
        raise ServiceError("Solo se pueden convertir cotizaciones aprobadas.")
    if q["converted_order_id"]:
        raise ServiceError(f"La cotización ya generó la orden {q['converted_number']}.")
    if q["order_id"]:
        raise ServiceError(f"La cotización ya está vinculada a la orden {q['order_number']}.")
    order_id = order_service.save_order({
        "client_id": q["client_id"], "installation_id": q["installation_id"], "type": order_type,
        "description": q["title"] + (f"\n{q['notes']}" if q["notes"] else ""), "priority": priority,
        "scheduled_date": scheduled_date, "quote_id": quote_id,
        "notes": f"Generada desde la cotización {q['number']}"})
    order_service.set_materials(order_id, [LineItem(description=i.description, quantity=i.quantity,
                                                    unit_price=i.unit_price, discount=i.discount, unit=i.unit,
                                                    kind=i.kind, catalog_id=i.catalog_id) for i in q["items"]])
    db().execute("UPDATE quotes SET converted_order_id=? WHERE id=?", (order_id, quote_id))
    log_activity("cotizacion", quote_id, f"{q['number']} convertida en orden")
    return order_id


def delete_quote(quote_id: int):
    q = db().query_one("SELECT * FROM quotes WHERE id=?", (quote_id,))
    if not q:
        return
    if q["converted_order_id"]:
        raise ServiceError("No se puede eliminar: la cotización ya generó una orden de servicio.")
    db().execute("DELETE FROM quotes WHERE id=?", (quote_id,))
    log_activity("cotizacion", quote_id, f"Cotización eliminada {q['number']}")


def summary() -> Dict:
    rows = list_quotes()
    s = {k: 0 for k in QUOTE_STATUSES}
    amounts = {k: 0.0 for k in QUOTE_STATUSES}
    for r in rows:
        s[r["status"]] += 1
        amounts[r["status"]] += r["total"] or 0
    decided = s["aprobada"] + s["rechazada"]
    names = ["Ene", "Feb", "Mar", "Abr", "May", "Jun", "Jul", "Ago", "Sep", "Oct", "Nov", "Dic"]
    t = date.today()
    monthly = []
    for back in range(5, -1, -1):
        y, m = t.year, t.month - back
        while m <= 0:
            m += 12
            y -= 1
        key = f"{y}-{m:02d}"
        monthly.append((names[m - 1], sum(r["total"] or 0 for r in rows
                                          if r["status"] == "aprobada" and (r["issue_date"] or "")[:7] == key)))
    return {"count": s, "amount": amounts, "rate": (s["aprobada"] / decided * 100) if decided else 0.0,
            "monthly": monthly, "total": len(rows)}
