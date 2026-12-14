"""Generación de PDF de cotizaciones e informes con la identidad de la empresa."""
from __future__ import annotations

import html
import re
from pathlib import Path
from typing import Dict, List, Optional

from PySide6.QtCore import QMarginsF, QUrl
from PySide6.QtGui import QPageLayout, QPageSize, QPdfWriter, QTextDocument

from database.db import data_dir
from models.entities import QUOTE_STATUSES
from services import quote_service, report_service, settings_service
from services.base import ServiceError, fmt_date


def _e(text) -> str:
    return html.escape(str(text or "")).replace("\n", "<br>")


def _money(v: float, s: Dict) -> str:
    return f"{s['currency_symbol']} {v:,.2f}"


def _header(s: Dict, title: str, number: str, extra: str = "") -> str:
    color = s.get("pdf_color") or "#5B4CE6"
    logo = s.get("company_logo")
    logo_html = f'<img src="{QUrl.fromLocalFile(logo).toString()}" height="64">' if logo and Path(logo).exists() else \
        f'<span style="font-size:22px; font-weight:700; color:{color};">{_e(s["company_name"])}</span>'
    name_html = (f'<span style="font-size:13px; font-weight:700;">{_e(s["company_name"])}</span><br>'
                 if logo and Path(logo).exists() else "")
    contact = " · ".join(x for x in (s.get("company_phone"), s.get("company_email"), s.get("company_web")) if x)
    return f"""
    <table width="100%" cellspacing="0" cellpadding="0"><tr>
      <td width="60%" valign="top">{logo_html}<br>{name_html}
        <span style="font-size:10px; color:#55546A;">{('RUC ' + _e(s['company_ruc']) + '<br>') if s.get('company_ruc') else ''}
        {_e(s.get('company_address'))}<br>{_e(contact)}</span></td>
      <td width="40%" valign="top" align="right">
        <table cellspacing="0" cellpadding="10" style="background-color:{color};"><tr><td align="right">
          <span style="color:#FFFFFF; font-size:11px;">{_e(title)}</span><br>
          <span style="color:#FFFFFF; font-size:18px; font-weight:700;">{_e(number)}</span><br>
          <span style="color:#FFFFFF; font-size:10px;">{extra}</span></td></tr></table>
      </td></tr></table><br>"""


def _section(title: str, body: str, color: str) -> str:
    if not body:
        body = '<span style="color:#9897AC;">—</span>'
    return f"""<p style="margin-top:10px; margin-bottom:4px; font-size:12px; font-weight:700; color:{color};">{_e(title)}</p>
               <p style="margin-top:0; font-size:11px;">{body}</p>"""


def _info_table(rows: List[tuple]) -> str:
    cells = "".join(f'<tr><td width="28%" style="color:#55546A; font-size:10px;">{_e(k)}</td>'
                    f'<td style="font-size:11px;">{_e(v)}</td></tr>' for k, v in rows)
    return f'<table width="100%" cellspacing="0" cellpadding="3" style="background-color:#F7F6FC;">{cells}</table>'


def _items_table(lines, s: Dict, color: str) -> str:
    head = "".join(f'<th align="{a}" style="color:#FFFFFF; font-size:10px;">{h}</th>' for h, a in
                   (("Descripción", "left"), ("Und", "center"), ("Cant.", "right"), ("P. unit.", "right"),
                    ("Dsct.", "right"), ("Subtotal", "right")))
    body = ""
    for i, it in enumerate(lines):
        bg = "#FFFFFF" if i % 2 == 0 else "#F7F6FC"
        body += (f'<tr style="background-color:{bg};"><td style="font-size:10px;">{_e(it.description)}'
                 f'<br><span style="color:#9897AC; font-size:9px;">{_e(it.kind)}</span></td>'
                 f'<td align="center" style="font-size:10px;">{_e(it.unit)}</td>'
                 f'<td align="right" style="font-size:10px;">{it.quantity:g}</td>'
                 f'<td align="right" style="font-size:10px;">{_money(it.unit_price, s)}</td>'
                 f'<td align="right" style="font-size:10px;">{it.discount:g}%</td>'
                 f'<td align="right" style="font-size:10px;">{_money(it.subtotal, s)}</td></tr>')
    if not lines:
        body = '<tr><td colspan="6" style="color:#9897AC; font-size:10px;">Sin ítems registrados.</td></tr>'
    return (f'<table width="100%" cellspacing="0" cellpadding="5"><tr style="background-color:{color};">{head}</tr>'
            f'{body}</table>')


def _photos(title: str, photos: List[Dict], color: str) -> str:
    if not photos:
        return ""
    cells, rows = [], ""
    for p in photos[:6]:
        url = QUrl.fromLocalFile(p["file_path"]).toString()
        cells.append(f'<td width="50%" align="center"><img src="{url}" width="300"><br>'
                     f'<span style="font-size:9px; color:#55546A;">{_e(p["caption"])}</span></td>')
    for i in range(0, len(cells), 2):
        rows += "<tr>" + "".join(cells[i:i + 2]) + ("<td></td>" if len(cells[i:i + 2]) == 1 else "") + "</tr>"
    return (f'<p style="margin-top:10px; font-size:12px; font-weight:700; color:{color};">{_e(title)}</p>'
            f'<table width="100%" cellspacing="4" cellpadding="4">{rows}</table>')


def _render(html_body: str, target: Path) -> Path:
    target.parent.mkdir(parents=True, exist_ok=True)
    writer = QPdfWriter(str(target))
    writer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
    writer.setPageMargins(QMarginsF(14, 14, 14, 14), QPageLayout.Unit.Millimeter)
    writer.setResolution(96)
    writer.setTitle(target.stem)
    writer.setCreator("FiledPy")
    doc = QTextDocument()
    doc.setDocumentMargin(0)
    doc.setDefaultStyleSheet("body { font-family: 'Poppins', 'Segoe UI', sans-serif; color:#17162A; }")
    # Tamaños en puntos para evitar avisos de QFont al imprimir
    html_pt = re.sub(r"font-size:(\d+(?:\.\d+)?)px", lambda m: f"font-size:{float(m.group(1)) * 0.75:g}pt", html_body)
    doc.setHtml(f"<html><body>{html_pt}</body></html>")
    doc.print_(writer)
    del writer
    if not target.exists() or target.stat().st_size == 0:
        raise ServiceError("No se pudo generar el PDF.")
    return target


def export_quote(quote_id: int, path: Optional[str] = None) -> Path:
    q = quote_service.get_quote(quote_id)
    if not q:
        raise ServiceError("La cotización no existe.")
    s = settings_service.get_all()
    color = s.get("pdf_color") or "#5B4CE6"
    t = q["totals"]
    body = _header(s, "COTIZACIÓN", q["number"], f"Estado: {QUOTE_STATUSES[q['status']][0]}")
    body += _info_table([
        ("Cliente", q["client"]), (q["doc_type"], q["doc_number"]), ("Dirección", q["client_address"]),
        ("Instalación", q["installation"] or "—"), ("Asunto", q["title"]),
        ("Fecha de emisión", fmt_date(q["issue_date"])), ("Válida hasta", fmt_date(q["valid_until"])),
    ])
    body += "<br>" + _items_table(t.lines, s, color)
    body += f"""<br><table width="100%" cellspacing="0" cellpadding="4"><tr><td width="55%"></td><td width="45%">
        <table width="100%" cellspacing="0" cellpadding="4">
        <tr><td style="font-size:11px;">Descuentos</td><td align="right" style="font-size:11px;">- {_money(t.discount, s)}</td></tr>
        <tr><td style="font-size:11px;">Subtotal</td><td align="right" style="font-size:11px;">{_money(t.subtotal, s)}</td></tr>
        <tr><td style="font-size:11px;">{_e(s['tax_name'])} ({q['tax_rate']:g}%)</td><td align="right" style="font-size:11px;">{_money(t.tax, s)}</td></tr>
        <tr style="background-color:{color};"><td style="color:#FFFFFF; font-size:13px; font-weight:700;">TOTAL</td>
        <td align="right" style="color:#FFFFFF; font-size:13px; font-weight:700;">{_money(t.total, s)}</td></tr>
        </table></td></tr></table>"""
    if q["notes"]:
        body += _section("Condiciones y observaciones", _e(q["notes"]), color)
    body += f'<br><p align="center" style="font-size:9px; color:#9897AC;">{_e(s.get("report_footer"))}</p>'
    target = Path(path) if path else data_dir() / "pdf" / f"{q['number']}.pdf"
    return _render(body, target)


def export_report(report_id: int, path: Optional[str] = None) -> Path:
    r = report_service.get_report(report_id)
    if not r:
        raise ServiceError("El informe no existe.")
    s = settings_service.get_all()
    color = s.get("pdf_color") or "#5B4CE6"
    o = r["order"]
    state = "Finalizado" if r["status"] == "finalizado" else "Borrador"
    body = _header(s, "INFORME TÉCNICO", r["number"], f"Orden {o['number']} · {state}")
    body += _info_table([
        ("Cliente", r["client"]), ("Instalación", r["installation"] or "—"), ("Dirección", o["address"]),
        ("Tipo de servicio", o["type"]), ("Técnicos responsables", r["technicians"] or r["tech_name"]),
        ("Fecha de ejecución", fmt_date(r["execution_date"])), ("Fecha de cierre", fmt_date(r["closing_date"])),
    ])
    body += _section("Trabajo solicitado", _e(o["description"]), color)
    body += _section("Diagnóstico", _e(r["diagnosis"]), color)
    body += _section("Descripción del trabajo ejecutado", _e(r["work_done"]), color)
    body += _section("Actividades realizadas", _e(r["activities"]), color)
    body += _section("Resultados", _e(r["results"]), color)
    body += f'<p style="margin-top:10px; font-size:12px; font-weight:700; color:{color};">Materiales y repuestos utilizados</p>'
    from models.entities import LineItem
    lines = [LineItem(description=m["description"], quantity=m["quantity"], unit_price=m["unit_price"],
                      discount=m["discount"], unit=m["unit"], kind=m["kind"]) for m in r["materials"]]
    body += _items_table(lines, s, color)
    body += _section("Observaciones", _e(r["observations"]), color)
    body += _section("Recomendaciones", _e(r["recommendations"]), color)
    body += _photos("Fotografías — Antes del servicio", r["photos_before"], color)
    body += _photos("Fotografías — Después del servicio", r["photos_after"], color)

    def sig(path_value: str, name: str, role: str) -> str:
        img = (f'<img src="{QUrl.fromLocalFile(path_value).toString()}" height="70"><br>'
               if path_value and Path(path_value).exists() else "<br><br><br>")
        return (f'<td width="50%" align="center">{img}<span style="font-size:10px;">________________________</span><br>'
                f'<span style="font-size:11px; font-weight:700;">{_e(name)}</span><br>'
                f'<span style="font-size:9px; color:#55546A;">{role}</span></td>')
    conformity = "El cliente declara su conformidad con el servicio." if r["client_conformity"] else \
        "Conformidad del cliente pendiente."
    body += f"""<br><table width="100%" cellspacing="0" cellpadding="6"><tr>
        {sig(r['tech_signature'], r['tech_name'] or '—', 'Técnico responsable')}
        {sig(r['client_signature'], r['client_name'] or '—', 'Conformidad del cliente')}</tr></table>
        <p align="center" style="font-size:10px; color:#55546A;">{conformity}</p>
        <p align="center" style="font-size:9px; color:#9897AC;">{_e(s.get('report_footer'))}</p>"""
    target = Path(path) if path else data_dir() / "pdf" / f"{r['number']}.pdf"
    out = _render(body, target)
    if not path:
        report_service.set_pdf_path(report_id, str(out))
    return out
