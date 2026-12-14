"""Formularios de alta y edición de cada entidad."""
from __future__ import annotations

from datetime import date, timedelta
from typing import Optional

from PySide6.QtWidgets import QDialog

from components.dialogs import ChecklistDialog, FormDialog, LineItemsDialog, show_error
from models.app_state import AppState
from models.entities import PRIORITIES, TECH_STATUSES, Filters
from services import (catalog_service, client_service, order_service, quote_service, technician_service)
from services.base import ServiceError, setting


def _state() -> AppState:
    return AppState.get()


def edit_client(parent, client_id: Optional[int] = None) -> Optional[int]:
    values = client_service.get_client(client_id) if client_id else {"doc_type": "RUC"}
    fields = [
        {"key": "name", "label": "Nombre o razón social", "required": True, "span": 2},
        {"key": "doc_type", "label": "Tipo de documento", "type": "combo",
         "options": [("RUC", "RUC"), ("DNI", "DNI"), ("Carné de extranjería", "CE")]},
        {"key": "doc_number", "label": "Número de documento", "required": True, "max_length": 12,
         "placeholder": "11 dígitos (RUC) u 8 (DNI)"},
        {"key": "phone", "label": "Teléfono", "placeholder": "Ej. 987 654 321"},
        {"key": "email", "label": "Correo electrónico", "placeholder": "contacto@empresa.com"},
        {"key": "address", "label": "Dirección", "span": 2},
        {"key": "notes", "label": "Observaciones", "type": "multiline", "span": 2, "height": 60},
    ]
    dlg = FormDialog(parent, "Editar cliente" if client_id else "Nuevo cliente", fields, values,
                     lambda v: client_service.save_client(v, client_id), "Datos generales del cliente.", "clients")
    if dlg.exec() == QDialog.DialogCode.Accepted:
        _state().select("clients", dlg.result_value)
        _state().notify("clients")
        _state().toast("Cliente guardado correctamente.")
        return dlg.result_value
    return None


def edit_installation(parent, client_id: int, inst_id: Optional[int] = None) -> Optional[int]:
    values = client_service.get_installation(inst_id) if inst_id else {}
    fields = [
        {"key": "name", "label": "Nombre de la instalación", "required": True, "placeholder": "Ej. Planta Norte"},
        {"key": "location", "label": "Ubicación / dirección", "required": True},
        {"key": "contact_name", "label": "Contacto responsable"},
        {"key": "contact_phone", "label": "Teléfono del contacto"},
        {"key": "description", "label": "Descripción", "type": "multiline", "span": 2, "height": 56},
        {"key": "notes", "label": "Observaciones", "type": "multiline", "span": 2, "height": 56},
    ]
    dlg = FormDialog(parent, "Editar instalación" if inst_id else "Nueva instalación", fields, values,
                     lambda v: client_service.save_installation(client_id, v, inst_id), icon_name="building")
    if dlg.exec() == QDialog.DialogCode.Accepted:
        _state().notify("clients")
        return dlg.result_value
    return None


def edit_equipment(parent, installation_id: int, eq: Optional[dict] = None) -> Optional[int]:
    fields = [
        {"key": "name", "label": "Equipo", "required": True, "placeholder": "Ej. Chiller 1"},
        {"key": "brand", "label": "Marca"},
        {"key": "model", "label": "Modelo"},
        {"key": "serial", "label": "N.º de serie"},
        {"key": "specs", "label": "Características", "type": "multiline", "span": 2, "height": 60},
    ]
    eq_id = eq["id"] if eq else None
    dlg = FormDialog(parent, "Editar equipo" if eq else "Nuevo equipo", fields, eq or {},
                     lambda v: client_service.save_equipment(installation_id, v, eq_id), icon_name="tools")
    if dlg.exec() == QDialog.DialogCode.Accepted:
        _state().notify("clients")
        return dlg.result_value
    return None


def edit_technician(parent, tech_id: Optional[int] = None) -> Optional[int]:
    values = technician_service.get_technician(tech_id) if tech_id else {}
    fields = [
        {"key": "name", "label": "Nombre completo", "required": True, "span": 2},
        {"key": "doc_number", "label": "DNI / documento", "required": True, "max_length": 12},
        {"key": "phone", "label": "Teléfono", "required": True},
        {"key": "email", "label": "Correo electrónico", "span": 2},
        {"key": "specialties", "label": "Especialidades", "span": 2,
         "placeholder": "Ej. Electricidad, Automatización, Climatización"},
        {"key": "skills", "label": "Competencias y certificaciones", "type": "multiline", "span": 2, "height": 64},
    ]
    dlg = FormDialog(parent, "Editar técnico" if tech_id else "Nuevo técnico", fields, values,
                     lambda v: technician_service.save_technician(v, tech_id), icon_name="technicians")
    if dlg.exec() == QDialog.DialogCode.Accepted:
        _state().select("technicians", dlg.result_value)
        _state().notify("technicians")
        _state().toast("Técnico guardado correctamente.")
        return dlg.result_value
    return None


def _installation_options(client_id):
    if not client_id:
        return []
    return [(i["name"], i["id"]) for i in client_service.list_installations(client_id)]


def _reload_installations(dlg: FormDialog):
    combo = dlg.widgets["installation_id"]
    combo.set_options(_installation_options(dlg.widgets["client_id"].value()), keep=False)


def edit_order(parent, order_id: Optional[int] = None, client_id: Optional[int] = None) -> Optional[int]:
    clients = client_service.client_options()
    if not clients:
        show_error(parent, "Primero registre un cliente para poder crear órdenes de servicio.", "Sin clientes")
        return None
    values = order_service.get_order(order_id) if order_id else {"client_id": client_id, "priority": "normal"}
    cid = values.get("client_id") or clients[0]["id"]
    fields = [
        {"key": "client_id", "label": "Cliente", "type": "combo", "required": True,
         "options": [(c["name"], c["id"]) for c in clients], "on_change": _reload_installations},
        {"key": "installation_id", "label": "Instalación", "type": "combo", "placeholder": "Sin instalación",
         "options": _installation_options(cid)},
        {"key": "type", "label": "Tipo de servicio", "type": "combo", "required": True,
         "options": [(t["name"], t["name"]) for t in order_service.order_types()]},
        {"key": "priority", "label": "Prioridad", "type": "combo",
         "options": [(v[0], k) for k, v in PRIORITIES.items()]},
        {"key": "scheduled_date", "label": "Fecha programada", "type": "date"},
        {"key": "created_info", "label": "Fecha de creación", "readonly": True},
        {"key": "description", "label": "Descripción del problema o trabajo solicitado", "type": "multiline",
         "required": True, "span": 2, "height": 80},
        {"key": "notes", "label": "Observaciones", "type": "multiline", "span": 2, "height": 56},
    ]
    values = dict(values)
    values["client_id"] = cid
    values["created_info"] = (values.get("created_at") or date.today().isoformat())[:16]
    dlg = FormDialog(parent, "Editar orden" if order_id else "Nueva orden de servicio", fields, values,
                     lambda v: order_service.save_order(v, order_id), "Los técnicos se asignan a continuación.",
                     "orders", width=660)
    if dlg.exec() != QDialog.DialogCode.Accepted:
        return None
    new_id = dlg.result_value
    if not order_id:
        assign_technicians(parent, new_id, quiet=True)
    _state().select("orders", new_id)
    _state().notify("orders")
    _state().toast("Orden guardada correctamente.")
    return new_id


def assign_technicians(parent, order_id: int, quiet: bool = False) -> bool:
    o = order_service.get_order(order_id)
    items = []
    for t in technician_service.technician_options(only_active=True):
        items.append((t["id"], t["name"], f"{t['specialties'] or 'Sin especialidad'} · {TECH_STATUSES[t['status']][0]}",
                      t["id"] in o["technician_ids"]))
    if not items:
        if not quiet:
            show_error(parent, "No hay técnicos activos registrados.", "Sin técnicos")
        return False
    dlg = ChecklistDialog(parent, f"Técnicos de {o['number']}", items, "Seleccione uno o varios técnicos responsables.")
    if dlg.exec() != QDialog.DialogCode.Accepted:
        return False
    try:
        order_service.set_technicians(order_id, dlg.selected())
        order_service.auto_schedule(order_id)
    except ServiceError as e:
        show_error(parent, str(e))
        return False
    _state().notify("orders")
    _state().toast("Técnicos asignados.")
    return True


def edit_materials(parent, order_id: int) -> bool:
    o = order_service.get_order(order_id)
    from models.entities import LineItem
    items = [LineItem(m["description"], m["quantity"], m["unit_price"], m["discount"], m["unit"], m["kind"],
                      m["catalog_id"], m["id"]) for m in o["materials"]]
    dlg = LineItemsDialog(parent, f"Materiales y repuestos · {o['number']}", items,
                          catalog_service.list_items(), setting("currency_symbol", "S/"),
                          on_save=lambda its: order_service.set_materials(order_id, its),
                          readonly=o["status"] == "cancelado")
    if dlg.exec() == QDialog.DialogCode.Accepted:
        _state().notify("orders")
        _state().toast("Materiales actualizados.")
        return True
    return False


def edit_quote(parent, quote_id: Optional[int] = None, client_id: Optional[int] = None,
               order_id: Optional[int] = None) -> Optional[int]:
    clients = client_service.client_options()
    if not clients:
        show_error(parent, "Primero registre un cliente para poder cotizar.", "Sin clientes")
        return None
    days = int(setting("quote_validity_days", "15") or 15)
    if quote_id:
        values = quote_service.get_quote(quote_id)
    else:
        values = {"client_id": client_id, "order_id": order_id, "issue_date": date.today().isoformat(),
                  "valid_until": (date.today() + timedelta(days=days)).isoformat(),
                  "tax_rate": float(setting("tax_rate", "18") or 18)}
        if order_id:
            o = order_service.get_order(order_id)
            values.update({"client_id": o["client_id"], "installation_id": o["installation_id"],
                           "title": f"{o['type']} — {o['number']}"})
    cid = values.get("client_id") or clients[0]["id"]
    values = dict(values)
    values["client_id"] = cid

    def orders_for(c):
        if not c:
            return []
        return [(f"{o['number']} · {o['type']}", o["id"]) for o in order_service.list_orders(Filters(client_id=c))]

    def on_client(dlg):
        c = dlg.widgets["client_id"].value()
        dlg.widgets["installation_id"].set_options(_installation_options(c), keep=False)
        dlg.widgets["order_id"].set_options(orders_for(c), keep=False)

    fields = [
        {"key": "client_id", "label": "Cliente", "type": "combo", "required": True,
         "options": [(c["name"], c["id"]) for c in clients], "on_change": on_client},
        {"key": "installation_id", "label": "Instalación", "type": "combo", "placeholder": "Sin instalación",
         "options": _installation_options(cid)},
        {"key": "title", "label": "Título o asunto", "required": True, "span": 2},
        {"key": "order_id", "label": "Orden de servicio vinculada", "type": "combo", "placeholder": "Sin orden",
         "options": orders_for(cid)},
        {"key": "tax_rate", "label": f"{setting('tax_name', 'IGV')} (%)", "type": "number", "decimals": 2, "max": 100},
        {"key": "issue_date", "label": "Fecha de emisión", "type": "date", "required": True},
        {"key": "valid_until", "label": "Válida hasta", "type": "date", "required": True},
        {"key": "notes", "label": "Condiciones y observaciones", "type": "multiline", "span": 2, "height": 64,
         "placeholder": "Forma de pago, plazos de entrega, garantía…"},
    ]
    dlg = FormDialog(parent, "Editar cotización" if quote_id else "Nueva cotización", fields, values,
                     lambda v: quote_service.save_quote(v, None, quote_id), icon_name="quotes", width=660)
    if dlg.exec() != QDialog.DialogCode.Accepted:
        return None
    new_id = dlg.result_value
    _state().select("quotes", new_id)
    _state().notify("quotes")
    if not quote_id:
        edit_quote_items(parent, new_id)
    _state().toast("Cotización guardada.")
    return new_id


def edit_quote_items(parent, quote_id: int) -> bool:
    q = quote_service.get_quote(quote_id)
    dlg = LineItemsDialog(parent, f"Ítems de {q['number']}", q["items"], catalog_service.list_items(),
                          setting("currency_symbol", "S/"), q["tax_rate"], setting("tax_name", "IGV"),
                          on_save=lambda its: quote_service.set_items(quote_id, its),
                          readonly=q["status"] == "aprobada")
    if dlg.exec() == QDialog.DialogCode.Accepted:
        _state().notify("quotes")
        return True
    return False


def convert_quote(parent, quote_id: int) -> Optional[int]:
    fields = [
        {"key": "type", "label": "Tipo de servicio", "type": "combo", "required": True,
         "options": [(t["name"], t["name"]) for t in order_service.order_types()]},
        {"key": "priority", "label": "Prioridad", "type": "combo", "options": [(v[0], k) for k, v in PRIORITIES.items()]},
        {"key": "scheduled_date", "label": "Fecha programada", "type": "date", "span": 2},
    ]
    dlg = FormDialog(parent, "Convertir en orden de servicio", fields, {"priority": "normal"},
                     lambda v: quote_service.convert_to_order(quote_id, v["type"], v["scheduled_date"], v["priority"]),
                     "Se copiarán los ítems de la cotización como materiales de la orden.", "convert",
                     "Crear orden", 520)
    if dlg.exec() != QDialog.DialogCode.Accepted:
        return None
    oid = dlg.result_value
    assign_technicians(parent, oid, quiet=True)
    _state().select("orders", oid)
    _state().notify("all")
    _state().toast("Orden de servicio creada desde la cotización.")
    return oid


def edit_catalog_item(parent, item: Optional[dict] = None) -> Optional[int]:
    from models.entities import CATALOG_KINDS, UNITS
    fields = [
        {"key": "code", "label": "Código", "required": True, "max_length": 20},
        {"key": "kind", "label": "Tipo", "type": "combo", "options": [(k, k) for k in CATALOG_KINDS]},
        {"key": "name", "label": "Nombre", "required": True, "span": 2},
        {"key": "unit", "label": "Unidad", "type": "combo", "options": [(u, u) for u in UNITS]},
        {"key": "price", "label": f"Precio ({setting('currency_symbol', 'S/')})", "type": "money"},
        {"key": "active", "label": "Activo en el catálogo", "type": "check", "default": True},
    ]
    item_id = item["id"] if item else None
    dlg = FormDialog(parent, "Editar ítem" if item else "Nuevo ítem del catálogo", fields, item or {"active": 1},
                     lambda v: catalog_service.save_item(v, item_id), icon_name="box", width=520)
    if dlg.exec() == QDialog.DialogCode.Accepted:
        _state().notify("catalog")
        return dlg.result_value
    return None
