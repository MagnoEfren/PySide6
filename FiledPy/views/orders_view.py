"""Módulo de órdenes de servicio."""
from __future__ import annotations

from typing import Dict, List, Optional

from PySide6.QtWidgets import QDialog

from components.dialogs import TableDialog, confirm, show_error
from models.entities import (ORDER_FLOW, PRIORITIES, Filters, ListRow, avatar_color, initials)
from services import order_service, report_service, visit_service
from services.base import fmt_date, money, relative_days
from theme import Palette
from views import editors, managers
from views.base_view import BaseView, ModuleView


def order_row(o: Dict, statuses: Dict) -> ListRow:
    label, color = statuses.get(o["status"], (o["status"], Palette.GRAY))
    when = relative_days(o["scheduled_date"]) if o["scheduled_date"] else "Sin programar"
    return ListRow(id=o["id"], title=f"# {o['number']}", subtitle=f"{o['client']} · {when}", badge=label,
                   badge_color=color, value=PRIORITIES.get(o["priority"], ("", ""))[0],
                   initials=initials(o["client"]), avatar_color=avatar_color(o["client"]))


def order_detail_spec(view: BaseView, order_id: int) -> Optional[Dict]:
    """Especificación del panel de detalle de una orden (se reutiliza en el panel principal)."""
    o = order_service.get_order(order_id)
    if not o:
        return None
    statuses = order_service.status_map()
    label, color = statuses[o["status"]]
    techs = [t for t in (o["technicians"] or "").split(", ") if t]
    acts = o["activities"]
    done = sum(1 for a in acts if a["done"])
    visits = visit_service.list_visits(f=Filters())
    n_visits = sum(1 for v in visits if v["order_id"] == order_id)
    report_id = o["report_id"]
    closed = o["status"] in ("completado", "cancelado")

    def change(st):
        return lambda: view.run(order_service.change_status, order_id, st,
                                success=f"Estado actualizado a «{statuses[st][0]}».", entity="orders")

    status_menu = [(f"Pasar a «{statuses[s][0]}»", change(s)) for s in ORDER_FLOW.get(o["status"], [])]
    more = [("Editar orden", lambda: editors.edit_order(view, order_id)),
            ("Ver informe técnico" if report_id else "Crear informe técnico", lambda: _report(view, o)),
            ("Nueva cotización vinculada", lambda: editors.edit_quote(view, order_id=order_id)),
            None,
            ("Eliminar orden", lambda: _delete(view, o), view.app_state.can("delete"))]
    return {
        "caption": "Detalle de la orden",
        "title": f"# {o['number']}",
        "badge": (label, color),
        "subtitle": f"{o['type']} · Prioridad {PRIORITIES[o['priority']][0].lower()}",
        "col2": ("Cliente", o["client"], o["installation"] or o["address"] or "Sin instalación"),
        "col3": ("Técnicos", techs[0] if techs else "Sin asignar",
                 f"+{len(techs) - 1} más" if len(techs) > 1 else (o["contact_name"] and f"Contacto: {o['contact_name']}") or "—",
                 initials(techs[0]) if techs else "?", avatar_color(techs[0]) if techs else Palette.GRAY),
        "tiles": [
            {"value": money(o["materials_total"]), "label": f"Materiales ({len(o['materials'])})", "icon": "box",
             "action": lambda: editors.edit_materials(view, order_id), "tooltip": "Registrar materiales y repuestos"},
            {"value": f"{done}/{len(acts)}", "label": "Actividades completadas", "icon": "list_check",
             "action": lambda: (managers.ActivitiesDialog(view, order_id).exec(), view.refresh())},
            {"value": f"{len(o['attachments'])}", "label": "Evidencias y fotografías", "icon": "camera",
             "action": lambda: (managers.AttachmentsDialog(view, order_id).exec(), view.refresh())},
        ],
        "add": ("Asignar técnicos", (lambda: editors.assign_technicians(view, order_id)) if not closed else None, "technicians"),
        "footer": [("Creada", fmt_date(o["created_at"])),
                   ("Programada", fmt_date(o["scheduled_date"])),
                   ("Visitas", str(n_visits))],
        "icons": [("history", "Historial de cambios", lambda: _history(view, o)),
                  ("calendar", "Programar visita", lambda: _visit(view, order_id), not closed),
                  ("more", "Más acciones", more)],
        "primary": ("Cambiar estado", status_menu if status_menu else None, "refresh"),
    }


def _history(view, o):
    rows = order_service.history(o["id"])
    TableDialog(view, f"Historial de {o['number']}", ["Fecha", "Usuario", "Acción"],
                [[r["created_at"], r["user_name"], r["action"]] for r in rows], "Seguimiento de la orden.").exec()


def _visit(view, order_id):
    dlg = managers.VisitDialog(view, order_id=order_id)
    if dlg.exec() == QDialog.DialogCode.Accepted:
        view.app_state.select("agenda", dlg.result_value)
        view.app_state.notify("visits")
        view.app_state.notify("orders")
        view.app_state.toast("Visita programada.")


def _report(view, o):
    rid = o["report_id"]
    if not rid:
        if o["status"] not in ("en_ejecucion", "completado"):
            show_error(view, "El informe técnico se crea cuando la orden está en ejecución o completada.")
            return
        rid = view.run(report_service.create_report, o["id"], entity="reports")
        if not rid:
            return
    managers.ReportEditorDialog(view, rid).exec()
    view.app_state.select("reports", rid)
    view.app_state.notify("reports")


def _delete(view, o):
    if not view.allowed("delete", "eliminar órdenes"):
        return
    if confirm(view, "Eliminar orden", f"Se eliminará la orden {o['number']} con sus materiales, actividades, "
                                      "visitas y evidencias. Esta acción no se puede deshacer."):
        view.run(order_service.delete_order, o["id"], success="Orden eliminada.", entity="all")


class OrdersView(ModuleView):
    route = "orders"
    watch = ("orders", "clients", "technicians", "visits", "reports", "settings")
    page_title = "Órdenes de servicio"
    subtitle = "Crea, asigna y da seguimiento a cada servicio técnico."
    primary_text = "Nueva orden"
    list_title = "Órdenes"
    tabs_spec = (("all", "Todas"), ("open", "Abiertas"), ("urgent", "Prioritarias"), ("closed", "Cerradas"))
    stat_specs = (("Pendientes", "flag", Palette.WARNING, ""),
                  ("En curso", "play", Palette.PRIMARY, "tiles"),
                  ("Completadas", "check", Palette.SUCCESS, "bar"),
                  ("Prioridad alta", "alert", Palette.DANGER, "line"))
    filters_spec = ("client", "technician", "status", "dates")
    search_hint = "N.º de orden, cliente o descripción"
    empty_list = "No hay órdenes que coincidan. Crea una nueva orden de servicio."

    @property
    def status_options(self):
        return [(v[0], k) for k, v in order_service.status_map().items()]

    def update_stats(self):
        c = order_service.counts_by_status()
        s0, s1, s2, s3 = self.stat_cards
        s0.set_value(str(c["pendiente"]), f"{c['programado']} programadas · {c['en_espera']} en espera")
        s1.set_value(str(c["programado"] + c["en_ejecucion"] + c["en_espera"]), "órdenes activas")
        s1.set_chart([(str(c["programado"]), "Prog."), (str(c["en_ejecucion"]), "Ejec."),
                      (str(c["en_espera"]), "Espera")])
        monthly = order_service.monthly("completed")
        s2.set_value(str(c["completado"]), f"{monthly[-1][1]} este mes", Palette.SUCCESS, "up" if monthly[-1][1] else "")
        s2.set_chart(monthly)
        urgent = len(order_service.list_orders(Filters(tab="urgent")))
        s3.set_value(str(urgent), "alta o urgente sin cerrar", Palette.DANGER if urgent else "")
        s3.set_chart(order_service.monthly("created"))

    def load_rows(self, f: Filters) -> List[ListRow]:
        st = order_service.status_map()
        return [order_row(o, st) for o in order_service.list_orders(f)]

    def tab_counts(self) -> Dict[str, int]:
        base = Filters(**{k: getattr(self.filters, k) for k in ("text", "status", "client_id", "technician_id",
                                                                 "date_from", "date_to")})
        out = {}
        for key, _ in self.tabs_spec:
            base.tab = key
            out[key] = len(order_service.list_orders(base))
        return out

    def detail_spec(self, record_id: int) -> Optional[Dict]:
        return order_detail_spec(self, record_id)

    def on_create(self):
        editors.edit_order(self)
