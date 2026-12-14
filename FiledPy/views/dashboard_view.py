"""Panel principal: indicadores, accesos rápidos, próximos servicios, actividad y alertas."""
from __future__ import annotations

from datetime import date
from typing import Dict, List, Optional

from PySide6.QtWidgets import QDialog, QHBoxLayout

from components.controls import FieldLabel, PillButton
from models.entities import Filters, ListRow, avatar_color, initials
from services import (dashboard_service, order_service, quote_service, search_service, technician_service,
                      visit_service)
from services.base import fmt_date, setting
from theme import Palette, sp
from views import editors, managers
from views.base_view import ModuleView
from views.orders_view import order_detail_spec, order_row

ENTITY_ROUTES = {"cliente": ("clients", "Clientes"), "orden": ("orders", "Órdenes"), "visita": ("agenda", "Agenda"),
                 "cotizacion": ("quotes", "Cotizaciones"), "informe": ("reports", "Informes"),
                 "tecnico": ("technicians", "Técnicos"), "instalacion": ("clients", "Clientes")}


class DashboardView(ModuleView):
    route = "dashboard"
    watch = ("orders", "clients", "technicians", "visits", "quotes", "reports", "settings")
    page_title = "Panel principal"
    primary_text = "Nueva orden"
    list_title = "Operaciones"
    tabs_spec = (("upcoming", "Próximos servicios"), ("activity", "Actividad"), ("alerts", "Alertas"))
    stat_specs = (("Órdenes de servicio", "orders", Palette.PRIMARY, "tiles"),
                  ("Servicios completados", "check", Palette.SUCCESS, "bar"),
                  ("Visitas programadas", "calendar", Palette.INFO, "line"),
                  ("Técnicos disponibles", "technicians", Palette.ORANGE, "segment"))

    @property
    def subtitle(self):
        today = date.today()
        return f"{setting('company_name', '')} · Resumen al {fmt_date(today.isoformat())}"

    def header_buttons(self):
        b = PillButton("Programar visita", "calendar", "secondary", 42)
        b.clicked.connect(self._new_visit)
        return [b]

    def _build_filters(self) -> QHBoxLayout:
        # En el panel, la barra de filtros se usa como accesos rápidos
        row = QHBoxLayout()
        row.setSpacing(sp(10))
        row.addWidget(FieldLabel("Accesos rápidos", 12.5, "medium", Palette.TEXT))
        for text, icon_name, slot in (("Nuevo cliente", "clients", lambda: editors.edit_client(self)),
                                      ("Nuevo técnico", "technicians", lambda: editors.edit_technician(self)),
                                      ("Nueva cotización", "quotes", lambda: editors.edit_quote(self)),
                                      ("Nuevo informe", "reports", lambda: self.app_state.navigate("reports")),
                                      ("Catálogo", "box", lambda: managers.CatalogDialog(self).exec())):
            b = PillButton(text, icon_name, "soft", 36)
            b.clicked.connect(slot)
            row.addWidget(b)
        row.addStretch(1)
        self.search = None
        return row

    def reset_filters(self):
        self.refresh()

    def refresh(self):
        self.update_stats()
        rows = self.load_rows(self.filters)
        self.tabs.set_counts(self.tab_counts())
        self.panel._place()
        self.count_label.setText(f"{len(rows)} elemento{'s' if len(rows) != 1 else ''}")
        self.list.set_rows(rows, self.app_state.selection.get(f"{self.route}:{self.filters.tab}"))

    def _on_select(self, record_id: int):
        self.app_state.selection[f"{self.route}:{self.filters.tab}"] = record_id
        self.show_detail(record_id)

    def update_stats(self):
        c = order_service.counts_by_status()
        a, b, v, t = self.stat_cards
        open_ = c["pendiente"] + c["programado"] + c["en_ejecucion"] + c["en_espera"]
        a.set_value(str(open_), "abiertas")
        a.set_chart([(str(c["pendiente"]), "Pend."), (str(c["en_ejecucion"]), "Ejec."),
                     (str(c["completado"]), "Compl.")])
        monthly = order_service.monthly("completed")
        b.set_value(str(c["completado"]), f"{monthly[-1][1]} este mes", Palette.SUCCESS if monthly[-1][1] else "",
                    "up" if monthly[-1][1] else "")
        b.set_chart(monthly)
        vs = visit_service.summary()
        v.set_value(str(vs["scheduled"]), f"{vs['today']} hoy · {vs['week']} esta semana")
        v.set_chart(vs["per_day"])
        ts = technician_service.summary()
        qs = quote_service.summary()
        t.set_value(f"{ts['disponible']}/{ts['total'] - ts['inactivo']}",
                    f"{qs['count']['enviada']} cotiz. por aprobar")
        t.set_chart([("Disp.", ts["disponible"], Palette.SUCCESS), ("Asig.", ts["asignado"], Palette.PRIMARY),
                     ("Inac.", ts["inactivo"], Palette.GRAY)])

    def load_rows(self, f: Filters) -> List[ListRow]:
        if f.tab == "activity":
            rows = []
            for a in search_service.recent_activity():
                route, label = ENTITY_ROUTES.get(a["entity"], ("dashboard", a["entity"].capitalize()))
                rows.append(ListRow(id=a["id"], title=a["action"], subtitle=f"{a['user_name']} · {a['created_at'][:16]}",
                                    badge=label, badge_color=Palette.PRIMARY_LIGHT, value="",
                                    initials=initials(a["user_name"]), avatar_color=avatar_color(a["user_name"])))
            return rows
        if f.tab == "alerts":
            self._alerts = dashboard_service.alerts()
            return [ListRow(id=a["id"], title=a["title"], subtitle=a["detail"], badge=a["level"], badge_color=a["color"],
                            initials="!", avatar_color=a["color"]) for a in self._alerts]
        st = order_service.status_map()
        return [order_row(o, st) for o in order_service.upcoming()]

    def tab_counts(self) -> Dict[str, int]:
        return {"upcoming": len(order_service.upcoming()), "alerts": len(dashboard_service.alerts())}

    def detail_spec(self, record_id: int) -> Optional[Dict]:
        tab = self.filters.tab
        if tab == "upcoming":
            return order_detail_spec(self, record_id)
        if tab == "alerts":
            a = next((x for x in getattr(self, "_alerts", []) if x["id"] == record_id), None)
            if not a:
                return None
            return {"caption": "Alerta operativa", "title": a["title"].split(" · ")[0], "badge": (a["level"], a["color"]),
                    "subtitle": a["hint"], "col2": ("Referencia", a["title"].split(" · ")[-1], a["detail"]),
                    "col3": ("Módulo", ENTITY_ROUTES.get({"agenda": "visita", "orders": "orden", "quotes": "cotizacion"}
                                                         .get(a["route"], "orden"))[1], "Abrir para resolver", "!", a["color"]),
                    "tiles": [], "add": None, "footer": [("Prioridad", a["level"]), ("Alertas activas", str(len(self._alerts))),
                                                        ("Fecha", fmt_date(date.today().isoformat()))],
                    "icons": [], "primary": ("Resolver", lambda: self.app_state.navigate(a["route"], a["record_id"]), "arrow_up_right")}
        log = next((x for x in search_service.recent_activity(200) if x["id"] == record_id), None)
        if not log:
            return None
        route, label = ENTITY_ROUTES.get(log["entity"], ("dashboard", log["entity"]))
        target_id = log["entity_id"] if log["entity"] != "instalacion" else 0
        return {"caption": "Actividad reciente", "title": label, "badge": ("Registro", "#FFFFFF"),
                "subtitle": log["action"], "col2": ("Usuario", log["user_name"], "Responsable del cambio"),
                "col3": ("Fecha y hora", log["created_at"][:10], log["created_at"][11:16], initials(log["user_name"]),
                         avatar_color(log["user_name"])),
                "tiles": [], "add": None,
                "footer": [("Módulo", label), ("Registro", f"#{log['entity_id']}"), ("Fecha", fmt_date(log["created_at"]))],
                "icons": [], "primary": (f"Abrir en {label}", lambda: self.app_state.navigate(route, target_id), "arrow_up_right")}

    def empty_detail(self):
        texts = {"upcoming": "No hay servicios abiertos. Crea una orden para empezar.",
                 "activity": "Aún no hay actividad registrada.",
                 "alerts": "Todo en orden: no hay alertas pendientes."}
        return texts.get(self.filters.tab, ""), (("Nueva orden", self.on_create) if self.filters.tab == "upcoming" else None)

    def _new_visit(self):
        dlg = managers.VisitDialog(self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self.app_state.select("agenda", dlg.result_value)
            self.app_state.notify("visits")
            self.app_state.notify("orders")
            self.app_state.toast("Visita programada.")

    def on_create(self):
        editors.edit_order(self)
