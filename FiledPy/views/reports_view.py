"""Módulo de informes técnicos y evidencias."""
from __future__ import annotations

from typing import Dict, List, Optional

from PySide6.QtWidgets import QDialog

from components.dialogs import FormDialog, confirm, show_error
from models.entities import REPORT_STATUSES, Filters, ListRow, avatar_color, initials
from services import pdf_service, report_service
from services.base import fmt_date, money
from theme import Palette
from views import editors, managers
from views.base_view import ModuleView


class ReportsView(ModuleView):
    route = "reports"
    watch = ("reports", "orders", "settings")
    page_title = "Informes técnicos"
    subtitle = "Documenta el trabajo ejecutado y genera informes PDF con tu identidad."
    primary_text = "Nuevo informe"
    list_title = "Informes"
    tabs_spec = (("all", "Todos"), ("borrador", "Borradores"), ("finalizado", "Finalizados"))
    stat_specs = (("Informes emitidos", "reports", Palette.PRIMARY, ""),
                  ("Borradores", "edit", Palette.WARNING, ""),
                  ("Órdenes sin informe", "alert", Palette.DANGER, ""),
                  ("Evidencias", "camera", Palette.INFO, "tiles"))
    filters_spec = ("client", "technician", "dates")
    search_hint = "N.º de informe, orden o cliente"
    empty_list = "No hay informes. Crea uno desde una orden en ejecución o completada."

    def update_stats(self):
        s = report_service.summary()
        a, b, c, d = self.stat_cards
        a.set_value(str(s["final"]), f"{s['month']} cerrados este mes", Palette.SUCCESS if s["month"] else "")
        b.set_value(str(s["draft"]), "pendientes de firma o cierre")
        c.set_value(str(s["pending"]), "en ejecución o completadas", Palette.DANGER if s["pending"] else "")
        d.set_value(str(s["photos"]), "fotografías antes/después")
        d.set_chart([(str(s["total"]), "Informes"), (str(s["photos"]), "Fotos"), (str(s["final"]), "Firmados")])

    def load_rows(self, f: Filters) -> List[ListRow]:
        rows = []
        for r in report_service.list_reports(f):
            label, color = REPORT_STATUSES[r["status"]]
            rows.append(ListRow(id=r["id"], title=f"# {r['number']}", subtitle=f"{r['client']} · {r['order_number']}",
                                badge=label, badge_color=color, value=fmt_date(r["execution_date"])[:5],
                                initials=initials(r["client"]), avatar_color=avatar_color(r["client"])))
        return rows

    def tab_counts(self) -> Dict[str, int]:
        out = {}
        for key, _ in self.tabs_spec:
            f = Filters(text=self.filters.text, client_id=self.filters.client_id, technician_id=self.filters.technician_id,
                        date_from=self.filters.date_from, date_to=self.filters.date_to, tab=key)
            out[key] = len(report_service.list_reports(f))
        return out

    def detail_spec(self, record_id: int) -> Optional[Dict]:
        r = report_service.get_report(record_id)
        if not r:
            return None
        label, color = REPORT_STATUSES[r["status"]]
        final = r["status"] == "finalizado"
        sigs = (f"Firma técnico: {'sí' if r['tech_signature'] else 'no'} · "
                f"Conformidad: {'sí' if r['client_conformity'] else 'no'}")
        techs = r["tech_name"] or r["technicians"] or "Sin técnico"
        return {
            "caption": "Informe técnico",
            "title": f"# {r['number']}",
            "badge": (label, color),
            "subtitle": f"Orden {r['order_number']} · {r['order_type']}",
            "col2": ("Cliente", r["client"], r["installation"] or "Sin instalación"),
            "col3": ("Técnico responsable", techs, r["technicians"] or "—", initials(techs), avatar_color(techs)),
            "tiles": [
                {"value": money(r["materials_total"]), "label": f"Materiales ({len(r['materials'])})", "icon": "box",
                 "action": (lambda: editors.edit_materials(self, r["order_id"])) if not final else None},
                {"value": f"{len(r['photos_before'])} / {len(r['photos_after'])}", "label": "Fotos antes / después",
                 "icon": "camera", "action": lambda: (managers.AttachmentsDialog(self, r["order_id"]).exec(), self.refresh())},
                {"value": "Firmado" if r["tech_signature"] else "Sin firma", "label": sigs, "icon": "signature",
                 "action": lambda: self._edit(record_id)},
            ],
            "add": ("Ver informe" if final else "Editar informe", lambda: self._edit(record_id), "eye" if final else "edit"),
            "footer": [("Ejecución", fmt_date(r["execution_date"])), ("Cierre", fmt_date(r["closing_date"])),
                       ("Actualizado", fmt_date(r["updated_at"]))],
            "icons": [("eye", "Ver PDF", lambda: managers.open_pdf(self, lambda: pdf_service.export_report(record_id), "Informe técnico")),
                      ("download", "Guardar PDF como…",
                       lambda: managers.save_pdf_as(self, lambda p: pdf_service.export_report(record_id, p), f"{r['number']}.pdf")),
                      ("share", "Compartir PDF", lambda: self._share(record_id)),
                      ("more", "Más acciones", [
                          ("Ver orden de servicio", lambda: self.app_state.navigate("orders", r["order_id"])),
                          ("Reabrir informe", (lambda: self._reopen(record_id)) if final else None),
                          None,
                          ("Eliminar informe", (lambda: self._delete(r)) if not final else None, self.app_state.can("delete"))])],
            "primary": ("Generar PDF", lambda: managers.open_pdf(self, lambda: pdf_service.export_report(record_id),
                                                                 "Informe técnico"), "pdf") if final else
                       ("Finalizar informe", lambda: self._finalize(record_id), "check"),
        }

    def _edit(self, rid):
        managers.ReportEditorDialog(self, rid).exec()
        self.app_state.notify("reports")

    def _finalize(self, rid):
        if self.run(report_service.finalize, rid, success="Informe finalizado.", entity="all") is None:
            self._edit(rid)

    def _reopen(self, rid):
        if self.allowed("approve", "reabrir informes finalizados"):
            self.run(report_service.reopen, rid, success="Informe reabierto para edición.", entity="reports")

    def _share(self, rid):
        try:
            path = pdf_service.export_report(rid)
        except Exception as e:  # p. ej. sin permisos de escritura
            show_error(self, str(e))
            return
        managers.share_file(self, path)

    def _delete(self, r):
        if not self.allowed("delete", "eliminar informes"):
            return
        if confirm(self, "Eliminar informe", f"¿Eliminar el borrador {r['number']}?"):
            self.run(report_service.delete_report, r["id"], success="Informe eliminado.", entity="reports")

    def on_create(self):
        orders = report_service.orders_without_report()
        if not orders:
            show_error(self, "No hay órdenes en ejecución o completadas sin informe.", "Sin órdenes disponibles")
            return
        fields = [{"key": "order_id", "label": "Orden de servicio", "type": "combo", "required": True, "span": 2,
                   "options": [(f"{o['number']} · {o['client']}", o["id"]) for o in orders]}]
        dlg = FormDialog(self, "Nuevo informe técnico", fields, {}, lambda v: report_service.create_report(v["order_id"]),
                         "Se precargan la descripción, actividades y técnicos de la orden.", "reports", "Crear informe", 520)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self.app_state.select("reports", dlg.result_value)
            self.app_state.notify("reports")
            self._edit(dlg.result_value)
