"""Alertas operativas para el panel principal y las notificaciones."""
from __future__ import annotations

from datetime import date, timedelta
from typing import Dict, List

from services.base import db, fmt_date


def alerts() -> List[Dict]:
    """Situaciones que requieren atención, de mayor a menor urgencia."""
    q = db()
    t = date.today().isoformat()
    out: List[Dict] = []
    for r in q.query("""SELECT v.id, v.date, v.start_time, o.number, c.name FROM visits v JOIN orders o ON o.id=v.order_id
                        JOIN clients c ON c.id=o.client_id WHERE v.status='programada' AND v.date<? ORDER BY v.date""", (t,)):
        out.append({"title": f"Visita sin registrar · {r['number']}", "detail": f"{r['name']} · {fmt_date(r['date'])} {r['start_time']}",
                    "level": "Alta", "color": "#E5484D", "route": "agenda", "record_id": r["id"],
                    "hint": "Registre si la visita se realizó, no fue atendida o debe reprogramarse."})
    for r in q.query("""SELECT o.id, o.number, c.name, o.priority FROM orders o JOIN clients c ON c.id=o.client_id
                        WHERE o.status NOT IN ('completado','cancelado') AND o.priority IN ('alta','urgente')
                        AND NOT EXISTS(SELECT 1 FROM order_technicians ot WHERE ot.order_id=o.id)"""):
        out.append({"title": f"Orden {r['priority']} sin técnico · {r['number']}", "detail": r["name"],
                    "level": "Alta", "color": "#E5484D", "route": "orders", "record_id": r["id"],
                    "hint": "Asigne uno o más técnicos para poder programarla."})
    for r in q.query("""SELECT o.id, o.number, c.name, o.scheduled_date FROM orders o JOIN clients c ON c.id=o.client_id
                        WHERE o.status IN ('pendiente','programado') AND o.scheduled_date<>'' AND o.scheduled_date<?""", (t,)):
        out.append({"title": f"Orden atrasada · {r['number']}", "detail": f"{r['name']} · programada {fmt_date(r['scheduled_date'])}",
                    "level": "Media", "color": "#F2711C", "route": "orders", "record_id": r["id"],
                    "hint": "Actualice el estado o reprograme la fecha del servicio."})
    soon = (date.today() + timedelta(days=3)).isoformat()
    for r in q.query("""SELECT q.id, q.number, c.name, q.valid_until FROM quotes q JOIN clients c ON c.id=q.client_id
                        WHERE q.status='enviada' AND q.valid_until BETWEEN ? AND ?""", (t, soon)):
        out.append({"title": f"Cotización por vencer · {r['number']}", "detail": f"{r['name']} · vence {fmt_date(r['valid_until'])}",
                    "level": "Media", "color": "#E8930C", "route": "quotes", "record_id": r["id"],
                    "hint": "Haga seguimiento con el cliente antes de que venza."})
    for r in q.query("""SELECT o.id, o.number, c.name FROM orders o JOIN clients c ON c.id=o.client_id
                        WHERE o.status='completado' AND NOT EXISTS(SELECT 1 FROM reports r WHERE r.order_id=o.id)"""):
        out.append({"title": f"Servicio sin informe · {r['number']}", "detail": r["name"], "level": "Baja",
                    "color": "#3B82F6", "route": "orders", "record_id": r["id"],
                    "hint": "Genere el informe técnico para entregarlo al cliente."})
    for i, a in enumerate(out, 1):
        a["id"] = i
    return out
