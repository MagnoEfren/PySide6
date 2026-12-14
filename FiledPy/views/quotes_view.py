"""Módulo de cotizaciones y materiales."""
from __future__ import annotations

from typing import Dict, List, Optional

from components.controls import PillButton
from components.dialogs import confirm
from models.entities import QUOTE_STATUSES, Filters, ListRow, avatar_color, initials
from services import pdf_service, quote_service
from services.base import fmt_date, money, relative_days, setting
from theme import Palette
from views import editors, managers
from views.base_view import ModuleView


class QuotesView(ModuleView):
    route = "quotes"
    watch = ("quotes", "clients", "orders", "catalog", "settings")
    page_title = "Cotizaciones"
    subtitle = "Presupuestos de mano de obra, materiales y repuestos con cálculo automático."
    primary_text = "Nueva cotización"
    list_title = "Cotizaciones"
    tabs_spec = (("all", "Todas"), ("pending", "Pendientes"), ("approved", "Aprobadas"))
    stat_specs = (("Por aprobar", "clock", Palette.WARNING, ""),
                  ("Aprobado por mes", "check", Palette.SUCCESS, "bar"),
                  ("Tasa de aprobación", "arrow_up_right", Palette.PRIMARY, ""),
                  ("Estado de cartera", "quotes", Palette.INFO, "tiles"))
    filters_spec = ("client", "status", "dates")
    status_options = [(v[0], k) for k, v in QUOTE_STATUSES.items()]
    search_hint = "N.º, cliente o asunto"
    empty_list = "No hay cotizaciones. Crea una con «Nueva cotización»."

    def header_buttons(self):
        b = PillButton("Catálogo", "box", "secondary", 42)
        b.clicked.connect(lambda: managers.CatalogDialog(self).exec())
        return [b]

    def update_stats(self):
        s = quote_service.summary()
        a, b, c, d = self.stat_cards
        a.set_value(money(s["amount"]["enviada"]), f"{s['count']['enviada']} enviadas esperando respuesta")
        b.set_value(money(s["monthly"][-1][1]), "aprobado este mes", Palette.SUCCESS if s["monthly"][-1][1] else "")
        b.set_chart(s["monthly"])
        c.set_value(f"{s['rate']:.0f}%", f"{s['count']['aprobada']} aprobadas · {s['count']['rechazada']} rechazadas")
        d.set_value(str(s["total"]), "cotizaciones")
        d.set_chart([(str(s["count"]["borrador"]), "Borrador"), (str(s["count"]["enviada"]), "Enviadas"),
                     (str(s["count"]["vencida"]), "Vencidas")])

    def load_rows(self, f: Filters) -> List[ListRow]:
        rows = []
        for q in quote_service.list_quotes(f):
            label, color = QUOTE_STATUSES[q["status"]]
            due = relative_days(q["valid_until"]).lower() if q["status"] in ("borrador", "enviada") else fmt_date(q["issue_date"])
            rows.append(ListRow(id=q["id"], title=f"# {q['number']}", subtitle=f"{q['client']} · {due}", badge=label,
                                badge_color=color, value=money(q["total"] or 0), initials=initials(q["client"]),
                                avatar_color=avatar_color(q["client"])))
        return rows

    def tab_counts(self) -> Dict[str, int]:
        out = {}
        for key, _ in self.tabs_spec:
            f = Filters(text=self.filters.text, status=self.filters.status, client_id=self.filters.client_id,
                        date_from=self.filters.date_from, date_to=self.filters.date_to, tab=key)
            out[key] = len(quote_service.list_quotes(f))
        return out

    def detail_spec(self, record_id: int) -> Optional[Dict]:
        q = quote_service.get_quote(record_id)
        if not q:
            return None
        t = q["totals"]
        label, color = QUOTE_STATUSES[q["status"]]
        locked = q["status"] == "aprobada"
        tiles = []
        for it in sorted(q["items"], key=lambda x: -x.subtotal)[:3]:
            tiles.append({"value": money(it.subtotal), "label": it.description, "icon": "arrow_up_right",
                          "action": lambda: editors.edit_quote_items(self, record_id),
                          "tooltip": f"{it.description}\n{it.quantity:g} {it.unit} × {money(it.unit_price)}"})
        linked = q["converted_number"] or q["order_number"]
        return {
            "caption": "Detalle de la cotización",
            "title": f"# {q['number']}",
            "badge": (label, color),
            "subtitle": q["title"],
            "col2": ("Cliente", q["client"], q["installation"] or f"{q['doc_type']} {q['doc_number']}"),
            "col3": ("Validez", fmt_date(q["valid_until"]),
                     f"Orden {linked}" if linked else f"{len(q['items'])} ítems · emitida {fmt_date(q['issue_date'])}",
                     initials(q["client"]), avatar_color(q["client"])),
            "tiles": tiles,
            "add": ("Agregar ítem" if not locked else "Ver ítems", lambda: editors.edit_quote_items(self, record_id),
                    "plus" if not locked else "eye"),
            "footer": [("Subtotal", money(t.subtotal)),
                       (f"{setting('tax_name', 'IGV')} ({q['tax_rate']:g}%)", money(t.tax)),
                       ("Total", money(t.total))],
            "icons": [("eye", "Ver PDF", lambda: managers.open_pdf(self, lambda: pdf_service.export_quote(record_id), "Cotización")),
                      ("download", "Guardar PDF como…",
                       lambda: managers.save_pdf_as(self, lambda p: pdf_service.export_quote(record_id, p), f"{q['number']}.pdf")),
                      ("more", "Más acciones", [
                          ("Editar datos", (lambda: editors.edit_quote(self, record_id)) if not locked else None),
                          ("Compartir PDF", lambda: self._share(record_id)),
                          ("Ver orden vinculada", (lambda: self.app_state.navigate("orders", q["converted_order_id"] or q["order_id"]))
                           if linked else None),
                          None,
                          ("Eliminar cotización", lambda: self._delete(q), self.app_state.can("delete"))])],
            "primary": self._primary(q),
        }

    def _status(self, qid, status, msg):
        if status in ("aprobada", "rechazada") and not self.allowed("approve", "aprobar o rechazar cotizaciones"):
            return
        self.run(quote_service.set_status, qid, status, success=msg, entity="quotes")

    def _primary(self, q):
        qid = q["id"]
        st = q["status"]
        if st == "borrador":
            return ("Marcar como enviada", lambda: self._status(qid, "enviada", "Cotización marcada como enviada."), "share")
        if st == "enviada":
            return ("Registrar respuesta", [
                ("Aprobar cotización", lambda: self._status(qid, "aprobada", "Cotización aprobada.")),
                ("Rechazar cotización", lambda: self._status(qid, "rechazada", "Cotización rechazada.")),
                ("Volver a borrador", lambda: self._status(qid, "borrador", "Cotización en borrador."))], "check")
        if st == "aprobada":
            if q["converted_order_id"] or q["order_id"]:
                oid = q["converted_order_id"] or q["order_id"]
                return ("Ver orden", lambda: self.app_state.navigate("orders", oid), "orders")
            return ("Convertir en orden", lambda: editors.convert_quote(self, qid), "convert")
        return ("Reabrir como borrador", lambda: self._status(qid, "borrador", "Cotización reabierta."), "refresh")

    def _share(self, qid):
        try:
            path = pdf_service.export_quote(qid)
        except Exception as e:  # el PDF puede fallar por permisos de escritura
            from components.dialogs import show_error
            show_error(self, str(e))
            return
        managers.share_file(self, path)

    def _delete(self, q):
        if not self.allowed("delete", "eliminar cotizaciones"):
            return
        if confirm(self, "Eliminar cotización", f"¿Eliminar la cotización {q['number']} y sus ítems?"):
            self.run(quote_service.delete_quote, q["id"], success="Cotización eliminada.", entity="quotes")

    def on_create(self):
        editors.edit_quote(self)
