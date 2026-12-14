"""Módulo de técnicos y personal."""
from __future__ import annotations

from datetime import date
from typing import Dict, List, Optional

from PySide6.QtWidgets import QDialog

from components.dialogs import FormDialog, TableDialog, confirm
from models.entities import OPEN_ORDER_STATUSES, TECH_STATUSES, Filters, ListRow, avatar_color, initials
from services import order_service, technician_service
from services.base import fmt_date
from theme import Palette
from views import editors
from views.base_view import ModuleView


class TechniciansView(ModuleView):
    route = "technicians"
    watch = ("technicians", "orders", "visits")
    page_title = "Técnicos y personal"
    subtitle = "Especialidades, disponibilidad y servicios realizados por cada técnico."
    primary_text = "Nuevo técnico"
    list_title = "Técnicos"
    tabs_spec = (("all", "Todos"), ("disponible", "Disponibles"), ("asignado", "Asignados"), ("inactivo", "Inactivos"))
    stat_specs = (("Equipo técnico", "technicians", Palette.PRIMARY, ""),
                  ("Disponibles", "check", Palette.SUCCESS, ""),
                  ("Carga de trabajo", "orders", Palette.INFO, "bar"),
                  ("Distribución", "dashboard", Palette.ORANGE, "segment"))
    filters_spec = ()
    search_hint = "Nombre, especialidad o documento"
    empty_list = "Aún no hay técnicos. Registra el primero con «Nuevo técnico»."

    def update_stats(self):
        s = technician_service.summary()
        a, b, c, d = self.stat_cards
        a.set_value(str(s["total"]), f"{s['total'] - s['inactivo']} activos")
        b.set_value(str(s["disponible"]), "listos para asignar", Palette.SUCCESS if s["disponible"] else "")
        load = sorted(s["workload"], key=lambda x: -x[1])[:6]
        c.set_value(str(s["asignado"]), "con órdenes activas")
        c.set_chart([(initials(n), v) for n, v in load] or [("—", 0)])
        d.set_value(f"{s['asignado']}/{s['total'] or 0}", "")
        d.set_chart([("Disp.", s["disponible"], Palette.SUCCESS), ("Asig.", s["asignado"], Palette.PRIMARY),
                     ("Inac.", s["inactivo"], Palette.GRAY)])

    def load_rows(self, f: Filters) -> List[ListRow]:
        rows = []
        for t in technician_service.list_technicians(f):
            label, color = TECH_STATUSES[t["status"]]
            rows.append(ListRow(id=t["id"], title=t["name"], subtitle=t["specialties"] or "Sin especialidad",
                                badge=label, badge_color=color if t["status"] != "asignado" else Palette.PRIMARY_LIGHT,
                                value=f"{t['open_orders']} act.", initials=initials(t["name"]),
                                avatar_color=avatar_color(t["name"])))
        return rows

    def tab_counts(self) -> Dict[str, int]:
        return {key: len(technician_service.list_technicians(Filters(text=self.filters.text, tab=key)))
                for key, _ in self.tabs_spec}

    def detail_spec(self, record_id: int) -> Optional[Dict]:
        t = technician_service.get_technician(record_id)
        if not t:
            return None
        hist = technician_service.technician_history(record_id)
        open_ = [h for h in hist if h["status"] in OPEN_ORDER_STATUSES]
        done = [h for h in hist if h["status"] == "completado"]
        upcoming = technician_service.upcoming_visits(record_id, date.today().isoformat())
        label, color = TECH_STATUSES[t["status"]]
        last = max((h["completed_at"] for h in done), default="")
        active = bool(t["active"])
        return {
            "caption": "Detalle del técnico",
            "title": t["name"],
            "badge": (label, color),
            "subtitle": f"Documento {t['doc_number']} · Registrado el {fmt_date(t['created_at'])}",
            "col2": ("Contacto", t["phone"] or "—", t["email"] or "Sin correo"),
            "col3": ("Especialidades", t["specialties"] or "Sin especialidad", t["skills"] or "—",
                     initials(t["name"]), avatar_color(t["name"])),
            "tiles": [
                {"value": str(len(open_)), "label": "Órdenes activas", "icon": "orders",
                 "action": lambda: self._history(t, True)},
                {"value": str(len(done)), "label": "Servicios completados", "icon": "check",
                 "action": lambda: self._history(t, False)},
                {"value": str(upcoming), "label": "Próximas visitas", "icon": "calendar",
                 "action": lambda: self._agenda(record_id)},
            ],
            "add": ("Asignar a una orden", (lambda: self._assign(t)) if active else None, "plus"),
            "footer": [("Total de servicios", str(len(hist))), ("Último cierre", fmt_date(last)),
                       ("Estado", "Activo" if active else "Inactivo")],
            "icons": [("edit", "Editar técnico", lambda: editors.edit_technician(self, record_id)),
                      ("history", "Historial completo", lambda: self._history(t, None)),
                      ("trash", "Eliminar técnico", lambda: self._delete(t), self.app_state.can("delete"))],
            "primary": ("Desactivar" if active else "Activar",
                        lambda: self.run(technician_service.set_active, record_id, not active,
                                         success="Técnico actualizado.", entity="technicians"),
                        "lock" if active else "check"),
        }

    def _history(self, t, only_open):
        rows = technician_service.technician_history(t["id"])
        if only_open is True:
            rows = [r for r in rows if r["status"] in OPEN_ORDER_STATUSES]
        elif only_open is False:
            rows = [r for r in rows if r["status"] == "completado"]
        st = order_service.status_map()
        TableDialog(self, f"Servicios de {t['name']}", ["Orden", "Cliente", "Tipo", "Estado", "Programada", "Completada"],
                    [[r["number"], r["client"], r["type"], st[r["status"]][0], fmt_date(r["scheduled_date"]),
                      fmt_date(r["completed_at"])] for r in rows], "Doble clic para abrir la orden.",
                    on_open=lambda oid: self.app_state.navigate("orders", oid), ids=[r["id"] for r in rows]).exec()

    def _agenda(self, tech_id):
        self.app_state.view_state["agenda"] = {"technician_id": tech_id, "tab": "week"}
        self.app_state.navigate("agenda")

    def _assign(self, t):
        orders = [o for o in order_service.order_options(OPEN_ORDER_STATUSES)]
        fields = [{"key": "order_id", "label": "Orden de servicio", "type": "combo", "required": True,
                   "options": [(f"{o['number']} · {o['client']}", o["id"]) for o in orders], "span": 2}]

        def save(v):
            o = order_service.get_order(v["order_id"])
            order_service.set_technicians(o["id"], o["technician_ids"] + [t["id"]])
            order_service.auto_schedule(o["id"])
            return o["id"]

        dlg = FormDialog(self, f"Asignar a {t['name']}", fields, {}, save, "Se agregará como técnico responsable.",
                         "technicians", "Asignar", 520)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self.app_state.notify("orders")
            self.app_state.toast("Técnico asignado a la orden.")

    def _delete(self, t):
        if not self.allowed("delete", "eliminar técnicos"):
            return
        if confirm(self, "Eliminar técnico", f"¿Eliminar a «{t['name']}»? Si tiene historial, solo podrá desactivarlo."):
            self.run(technician_service.delete_technician, t["id"], success="Técnico eliminado.", entity="technicians")

    def on_create(self):
        editors.edit_technician(self)
