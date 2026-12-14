"""Búsqueda global y actividad reciente."""
from __future__ import annotations

from typing import Dict, List

from services.base import db


def global_search(text: str, limit: int = 6) -> List[Dict]:
    """Devuelve resultados con ruta e id para navegar al registro."""
    text = text.strip()
    if len(text) < 2:
        return []
    like = f"%{text}%"
    q = db()
    out: List[Dict] = []
    for r in q.query("SELECT id, name, doc_number FROM clients WHERE name LIKE ? OR doc_number LIKE ? LIMIT ?",
                     (like, like, limit)):
        out.append({"route": "clients", "id": r["id"], "group": "Clientes", "title": r["name"], "sub": r["doc_number"]})
    for r in q.query("""SELECT o.id, o.number, c.name FROM orders o JOIN clients c ON c.id=o.client_id
                        WHERE o.number LIKE ? OR o.description LIKE ? OR c.name LIKE ? ORDER BY o.id DESC LIMIT ?""",
                     (like, like, like, limit)):
        out.append({"route": "orders", "id": r["id"], "group": "Órdenes", "title": r["number"], "sub": r["name"]})
    for r in q.query("""SELECT q.id, q.number, q.title FROM quotes q JOIN clients c ON c.id=q.client_id
                        WHERE q.number LIKE ? OR q.title LIKE ? OR c.name LIKE ? ORDER BY q.id DESC LIMIT ?""",
                     (like, like, like, limit)):
        out.append({"route": "quotes", "id": r["id"], "group": "Cotizaciones", "title": r["number"], "sub": r["title"]})
    for r in q.query("SELECT id, name, specialties FROM technicians WHERE name LIKE ? OR specialties LIKE ? LIMIT ?",
                     (like, like, limit)):
        out.append({"route": "technicians", "id": r["id"], "group": "Técnicos", "title": r["name"], "sub": r["specialties"]})
    for r in q.query("""SELECT r.id, r.number, o.number AS onum FROM reports r JOIN orders o ON o.id=r.order_id
                        WHERE r.number LIKE ? OR o.number LIKE ? ORDER BY r.id DESC LIMIT ?""", (like, like, limit)):
        out.append({"route": "reports", "id": r["id"], "group": "Informes", "title": r["number"], "sub": f"Orden {r['onum']}"})
    return out


def recent_activity(limit: int = 40) -> List[Dict]:
    return db().query("SELECT * FROM activity_log ORDER BY id DESC LIMIT ?", (limit,))
