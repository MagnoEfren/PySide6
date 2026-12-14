"""Catálogo de materiales, repuestos y servicios con precios configurables."""
from __future__ import annotations

import sqlite3
from typing import Dict, List, Optional

from models.entities import CATALOG_KINDS
from services.base import ServiceError, clean, db, integrity_message, require


def list_items(text: str = "", only_active: bool = False, kind: str = "") -> List[Dict]:
    sql = "SELECT * FROM catalog_items WHERE 1=1"
    params: list = []
    if text:
        sql += " AND (code LIKE ? OR name LIKE ?)"
        params += [f"%{text}%"] * 2
    if only_active:
        sql += " AND active=1"
    if kind:
        sql += " AND kind=?"
        params.append(kind)
    return db().query(sql + " ORDER BY kind, name COLLATE NOCASE", params)


def save_item(data: Dict, item_id: Optional[int] = None) -> int:
    d = clean(data)
    require(d, ["code", "name"], {"code": "Código", "name": "Nombre"})
    if d.get("kind") not in CATALOG_KINDS:
        raise ServiceError("Tipo de ítem no válido.", "kind")
    try:
        price = float(d.get("price", 0) or 0)
    except (TypeError, ValueError):
        raise ServiceError("El precio debe ser un número.", "price")
    if price < 0:
        raise ServiceError("El precio no puede ser negativo.", "price")
    values = (d["code"].upper(), d["name"], d["kind"], d.get("unit", "und"), price, 1 if d.get("active", True) else 0)
    try:
        if item_id:
            db().execute("UPDATE catalog_items SET code=?, name=?, kind=?, unit=?, price=?, active=? WHERE id=?",
                         values + (item_id,))
            return item_id
        return db().execute("INSERT INTO catalog_items(code, name, kind, unit, price, active) VALUES(?,?,?,?,?,?)", values)
    except sqlite3.IntegrityError as e:
        raise ServiceError(integrity_message(e, "Ya existe un ítem con ese código."), "code")


def delete_item(item_id: int):
    # Los ítems usados se desactivan para no perder el historial
    used = db().scalar("SELECT COUNT(*) FROM quote_items WHERE catalog_id=?", (item_id,)) + \
        db().scalar("SELECT COUNT(*) FROM order_materials WHERE catalog_id=?", (item_id,))
    if used:
        db().execute("UPDATE catalog_items SET active=0 WHERE id=?", (item_id,))
        return False
    db().execute("DELETE FROM catalog_items WHERE id=?", (item_id,))
    return True
