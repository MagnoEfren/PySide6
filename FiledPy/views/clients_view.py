"""Módulo de clientes, instalaciones y equipos."""
from __future__ import annotations

from typing import Dict, List, Optional

from components.dialogs import TableDialog, confirm
from models.entities import Filters, ListRow, avatar_color, initials
from services import client_service, order_service
from services.base import fmt_date, money
from theme import Palette
from views import editors, managers
from views.base_view import ModuleView


class ClientsView(ModuleView):
    route = "clients"
    watch = ("clients", "orders", "quotes")
    page_title = "Clientes e instalaciones"
    subtitle = "Gestiona clientes, sus instalaciones, equipos e historial de servicios."
    primary_text = "Nuevo cliente"
    list_title = "Clientes"
    tabs_spec = (("all", "Todos"), ("active", "Con servicio activo"), ("empresa", "Empresas"))
    stat_specs = (("Clientes registrados", "clients", Palette.PRIMARY, ""),
                  ("Instalaciones y equipos", "building", Palette.INFO, "tiles"),
                  ("Con servicio activo", "tools", Palette.SUCCESS, ""),
                  ("Nuevas órdenes", "orders", Palette.ORANGE, "bar"))
    filters_spec = ("dates",)
    search_hint = "Nombre, RUC/DNI, correo o teléfono"
    empty_list = "Aún no hay clientes. Registra el primero con «Nuevo cliente»."

    def update_stats(self):
        s = client_service.summary()
        a, b, c, d = self.stat_cards
        a.set_value(str(s["clients"]), f"{s['companies']} empresas · {s['clients'] - s['companies']} personas")
        b.set_value(str(s["installations"]), "instalaciones")
        b.set_chart([(str(s["installations"]), "Instal."), (str(s["equipment"]), "Equipos"),
                     (str(s["with_open"]), "Activas")])
        pct = (s["with_open"] / s["clients"] * 100) if s["clients"] else 0
        c.set_value(str(s["with_open"]), f"{pct:.0f}% de la cartera", Palette.SUCCESS if pct else "")
        monthly = order_service.monthly("created")
        d.set_value(str(monthly[-1][1]), "órdenes creadas este mes")
        d.set_chart(monthly)

    def load_rows(self, f: Filters) -> List[ListRow]:
        rows = []
        for c in client_service.list_clients(f):
            badge, color = (f"{c['open_orders']} activa{'s' if c['open_orders'] > 1 else ''}", Palette.PRIMARY_LIGHT) if c["open_orders"] else \
                ("Sin pendientes", Palette.GRAY)
            rows.append(ListRow(id=c["id"], title=c["name"], subtitle=f"{c['doc_type']} {c['doc_number']} · "
                                f"{c['installations']} instalación(es)", badge=badge, badge_color=color,
                                value=f"{c['orders']} serv.", initials=initials(c["name"]),
                                avatar_color=avatar_color(c["name"])))
        return rows

    def tab_counts(self) -> Dict[str, int]:
        out = {}
        for key, _ in self.tabs_spec:
            f = Filters(text=self.filters.text, date_from=self.filters.date_from, date_to=self.filters.date_to, tab=key)
            out[key] = len(client_service.list_clients(f))
        return out

    def detail_spec(self, record_id: int) -> Optional[Dict]:
        c = client_service.get_client(record_id)
        if not c:
            return None
        st = client_service.client_stats(record_id)
        insts = client_service.list_installations(record_id)
        main = insts[0] if insts else None
        return {
            "caption": "Detalle del cliente",
            "title": c["name"],
            "badge": (c["doc_type"], "#FFFFFF"),
            "subtitle": f"{c['doc_type']} {c['doc_number']} · Cliente desde {fmt_date(c['created_at'])}",
            "col2": ("Contacto", c["phone"] or "Sin teléfono", c["email"] or "Sin correo"),
            "col3": ("Instalación principal", main["name"] if main else "Sin instalaciones",
                     main["location"] if main else (c["address"] or "—"),
                     initials(main["name"]) if main else "—", avatar_color(main["name"]) if main else Palette.GRAY),
            "tiles": [
                {"value": str(st["installations"]), "label": "Instalaciones", "icon": "building",
                 "action": lambda: managers.InstallationsDialog(self, record_id).exec()},
                {"value": str(st["equipment"]), "label": "Equipos asociados", "icon": "tools",
                 "action": lambda: managers.InstallationsDialog(self, record_id).exec()},
                {"value": str(st["orders"]), "label": "Historial de servicios", "icon": "history",
                 "action": lambda: self._history(c)},
            ],
            "add": ("Nueva instalación", lambda: managers.InstallationsDialog(self, record_id, "new").exec(), "plus"),
            "footer": [("Órdenes activas", str(st["open"])), ("Completadas", str(st["completed"])),
                       ("Cotizado aprobado", money(st["approved_amount"]))],
            "icons": [("edit", "Editar cliente", lambda: editors.edit_client(self, record_id)),
                      ("quotes", "Nueva cotización", lambda: editors.edit_quote(self, client_id=record_id)),
                      ("trash", "Eliminar cliente", lambda: self._delete(c), self.app_state.can("delete"))],
            "primary": ("Nueva orden", lambda: editors.edit_order(self, client_id=record_id), "plus"),
        }

    def _history(self, c):
        rows = client_service.client_history(c["id"])
        st = order_service.status_map()
        TableDialog(self, f"Servicios de {c['name']}", ["Orden", "Instalación", "Tipo", "Estado", "Creada", "Completada"],
                    [[r["number"], r["installation"], r["type"], st[r["status"]][0], fmt_date(r["created_at"]),
                      fmt_date(r["completed_at"])] for r in rows], "Doble clic para abrir la orden.",
                    on_open=lambda oid: self.app_state.navigate("orders", oid), ids=[r["id"] for r in rows]).exec()

    def _delete(self, c):
        if not self.allowed("delete", "eliminar clientes"):
            return
        if confirm(self, "Eliminar cliente", f"Se eliminará «{c['name']}» junto con sus instalaciones y equipos. "
                                            "¿Desea continuar?"):
            self.run(client_service.delete_client, c["id"], success="Cliente eliminado.", entity="clients")

    def on_create(self):
        editors.edit_client(self)
