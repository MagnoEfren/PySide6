"""Agenda y visitas técnicas: calendario por día, semana y mes."""
from __future__ import annotations

import calendar
from datetime import date, timedelta
from typing import Dict, List, Tuple

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPen
from PySide6.QtWidgets import QDialog, QHBoxLayout, QSizePolicy, QVBoxLayout, QWidget

from components.cards import DetailCard
from components.controls import Badge, ElidedLabel, IconButton, PillButton
from components.dialogs import confirm
from models.entities import VISIT_STATUSES, Filters, ListRow, avatar_color, initials
from services import visit_service
from theme import Palette, font, qcolor, sp, spf
from views import managers
from views.base_view import ModuleView

MONTHS = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
          "noviembre", "diciembre"]
DAYS = ["Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom"]
DAYS_LONG = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"]


def period(mode: str, anchor: date) -> Tuple[date, date]:
    if mode == "day":
        return anchor, anchor
    if mode == "week":
        start = anchor - timedelta(days=anchor.weekday())
        return start, start + timedelta(days=6)
    last = calendar.monthrange(anchor.year, anchor.month)[1]
    return anchor.replace(day=1), anchor.replace(day=last)


def period_label(mode: str, anchor: date) -> str:
    a, b = period(mode, anchor)
    if mode == "day":
        return f"{DAYS_LONG[a.weekday()]} {a.day} de {MONTHS[a.month - 1]}"
    if mode == "week":
        return f"{a.day} {MONTHS[a.month - 1][:3]} – {b.day} {MONTHS[b.month - 1][:3]} {b.year}"
    return f"{MONTHS[a.month - 1].capitalize()} {a.year}"


class CalendarGrid(QWidget):
    """Calendario pintado: mes (cuadrícula), semana (columnas) y día (línea de tiempo)."""

    day_clicked = Signal(str)
    visit_clicked = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.mode = "month"
        self.anchor = date.today()
        self.visits: List[Dict] = []
        self.selected_visit = 0
        self._hits: List[Tuple[QRectF, str, object]] = []
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(sp(150))

    def set_data(self, mode: str, anchor: date, visits: List[Dict], selected: int):
        self.mode, self.anchor, self.visits, self.selected_visit = mode, anchor, visits, selected
        self.update()

    def mousePressEvent(self, e):
        for rect, kind, value in reversed(self._hits):
            if rect.contains(e.position()):
                if kind == "visit":
                    self.visit_clicked.emit(value)
                else:
                    self.day_clicked.emit(value)
                return

    def _chip(self, p: QPainter, r: QRectF, v: Dict, text: str):
        color = QColor(VISIT_STATUSES[v["status"]][1])
        sel = v["id"] == self.selected_visit
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#FFFFFF") if sel else qcolor("#FFFFFF", 0.18))
        p.drawRoundedRect(r, spf(6), spf(6))
        p.setBrush(color)
        p.drawRoundedRect(QRectF(r.x() + spf(3), r.y() + spf(3), spf(3), r.height() - spf(6)), spf(1.5), spf(1.5))
        p.setPen(QColor(Palette.TEXT) if sel else QColor("#FFFFFF"))
        p.setFont(font(10, "medium"))
        fm = QFontMetricsF(p.font())
        p.drawText(r.adjusted(spf(9), 0, -spf(3), 0), Qt.AlignmentFlag.AlignVCenter,
                   fm.elidedText(text, Qt.TextElideMode.ElideRight, r.width() - spf(12)))
        self._hits.append((r, "visit", v["id"]))

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        self._hits = []
        r = QRectF(self.rect())
        if self.mode == "month":
            self._paint_month(p, r)
        elif self.mode == "week":
            self._paint_week(p, r)
        else:
            self._paint_day(p, r)

    def _by_day(self) -> Dict[str, List[Dict]]:
        out: Dict[str, List[Dict]] = {}
        for v in self.visits:
            out.setdefault(v["date"], []).append(v)
        return out

    def _paint_month(self, p: QPainter, r: QRectF):
        head = spf(18)
        first, last = period("month", self.anchor)
        start = first - timedelta(days=first.weekday())
        weeks = ((last - start).days // 7) + 1
        cw, ch = r.width() / 7, (r.height() - head) / weeks
        p.setFont(font(10, "medium"))
        p.setPen(qcolor("#FFFFFF", 0.7))
        for i, d in enumerate(DAYS):
            p.drawText(QRectF(r.x() + i * cw, r.y(), cw, head), Qt.AlignmentFlag.AlignCenter, d)
        by_day = self._by_day()
        today = date.today()
        for k in range(weeks * 7):
            d = start + timedelta(days=k)
            cell = QRectF(r.x() + (k % 7) * cw, r.y() + head + (k // 7) * ch, cw, ch).adjusted(spf(2), spf(2), -spf(2), -spf(2))
            iso = d.isoformat()
            inside = d.month == self.anchor.month
            items = by_day.get(iso, [])
            if d == self.anchor:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(qcolor("#FFFFFF", 0.22))
                p.drawRoundedRect(cell, spf(8), spf(8))
            if d == today:
                p.setPen(QPen(QColor("#FFFFFF"), spf(1.4)))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawRoundedRect(cell, spf(8), spf(8))
            p.setFont(font(11, "semibold" if items else "regular"))
            p.setPen(QColor("#FFFFFF") if inside else qcolor("#FFFFFF", 0.35))
            p.drawText(cell.adjusted(spf(6), spf(2), 0, 0), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop, str(d.day))
            for j, v in enumerate(items[:4]):
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(VISIT_STATUSES[v["status"]][1]).lighter(130))
                p.drawEllipse(QPointF(cell.right() - spf(7) - j * spf(8), cell.bottom() - spf(7)), spf(3), spf(3))
            if items:
                p.setPen(QColor("#FFFFFF"))
                p.setFont(font(9.5, "medium"))
                p.drawText(cell.adjusted(spf(6), 0, 0, -spf(2)), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignBottom,
                           f"{len(items)}")
            self._hits.append((cell, "day", iso))

    def _paint_week(self, p: QPainter, r: QRectF):
        head = spf(34)
        start, _ = period("week", self.anchor)
        cw = r.width() / 7
        by_day = self._by_day()
        chip_h = spf(22)
        for i in range(7):
            d = start + timedelta(days=i)
            col = QRectF(r.x() + i * cw, r.y(), cw, r.height()).adjusted(spf(2), 0, -spf(2), 0)
            if d == date.today():
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(qcolor("#FFFFFF", 0.12))
                p.drawRoundedRect(col, spf(10), spf(10))
            p.setPen(qcolor("#FFFFFF", 0.7))
            p.setFont(font(10, "medium"))
            p.drawText(QRectF(col.x(), col.y() + spf(2), col.width(), spf(14)), Qt.AlignmentFlag.AlignCenter, DAYS[i])
            p.setPen(QColor("#FFFFFF"))
            p.setFont(font(13, "semibold"))
            p.drawText(QRectF(col.x(), col.y() + spf(15), col.width(), spf(18)), Qt.AlignmentFlag.AlignCenter, str(d.day))
            self._hits.append((QRectF(col.x(), col.y(), col.width(), head), "day", d.isoformat()))
            items = by_day.get(d.isoformat(), [])
            room = int((col.height() - head - spf(4)) // (chip_h + spf(4)))
            show = items if len(items) <= room else items[:max(0, room - 1)]
            y = col.y() + head + spf(4)
            for v in show:
                self._chip(p, QRectF(col.x() + spf(2), y, col.width() - spf(4), chip_h), v,
                           f"{v['start_time']} {v['client']}")
                y += chip_h + spf(4)
            if len(show) < len(items):
                p.setPen(QColor("#FFFFFF"))
                p.setFont(font(10, "medium"))
                more = QRectF(col.x(), y, col.width(), chip_h)
                p.drawText(more, Qt.AlignmentFlag.AlignCenter, f"+{len(items) - len(show)} más")
                self._hits.append((more, "day", d.isoformat()))

    def _paint_day(self, p: QPainter, r: QRectF):
        items = self._by_day().get(self.anchor.isoformat(), [])
        h0, h1 = 7, 20
        for v in items:
            h0 = min(h0, int(v["start_time"][:2]))
            h1 = max(h1, int(v["end_time"][:2]) + 1)
        gutter = spf(42)
        hours = h1 - h0
        ph = r.height() / hours
        p.setFont(font(9.5))
        for k in range(hours + 1):
            y = r.y() + k * ph
            p.setPen(QPen(qcolor("#FFFFFF", 0.15), 1))
            p.drawLine(QPointF(r.x() + gutter, y), QPointF(r.right(), y))
            if k < hours and (hours <= 14 or k % 2 == 0):
                p.setPen(qcolor("#FFFFFF", 0.7))
                p.drawText(QRectF(r.x(), y - spf(7), gutter - spf(6), spf(14)), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                           f"{h0 + k:02d}:00")
        lanes: List[List[Dict]] = []
        for v in sorted(items, key=lambda x: x["start_time"]):
            for lane in lanes:
                if lane[-1]["end_time"] <= v["start_time"]:
                    lane.append(v)
                    break
            else:
                lanes.append([v])
        lw = (r.width() - gutter - spf(4)) / max(1, len(lanes))

        def ypos(t: str) -> float:
            return r.y() + (int(t[:2]) - h0 + int(t[3:5]) / 60) * ph

        for li, lane in enumerate(lanes):
            for v in lane:
                rr = QRectF(r.x() + gutter + spf(4) + li * lw, ypos(v["start_time"]) + 1, lw - spf(4),
                            max(spf(18), ypos(v["end_time"]) - ypos(v["start_time"]) - 2))
                self._chip(p, rr, v, f"{v['start_time']}–{v['end_time']} · {v['order_number']} · {v['client']}")
        if not items:
            p.setPen(qcolor("#FFFFFF", 0.85))
            p.setFont(font(12, "medium"))
            p.drawText(r.adjusted(gutter, 0, 0, 0), Qt.AlignmentFlag.AlignCenter, "Sin visitas programadas este día")


class CalendarCard(DetailCard):
    """Tarjeta violeta: navegación de periodo, calendario y franja de la visita seleccionada."""

    def __init__(self, view: "AgendaView"):
        super().__init__()
        self.owner = view
        lay = QVBoxLayout(self)
        lay.setContentsMargins(sp(16), sp(12), sp(16), sp(12))
        lay.setSpacing(sp(8))
        head = QHBoxLayout()
        head.setSpacing(sp(8))
        self.period_label = ElidedLabel("", 16, "semibold")
        head.addWidget(self.period_label, 1)
        for icon_name, tip, delta in (("chevron_left", "Periodo anterior", -1), ("chevron_right", "Periodo siguiente", 1)):
            b = IconButton(icon_name, tip, "glass", 32)
            b.clicked.connect(lambda _=False, d=delta: view.shift(d))
            head.addWidget(b)
        today = PillButton("Hoy", "", "white", 32)
        today.clicked.connect(view.go_today)
        head.addWidget(today)
        lay.addLayout(head)
        self.grid = CalendarGrid()
        self.grid.day_clicked.connect(view.on_day)
        self.grid.visit_clicked.connect(view.select_visit)
        lay.addWidget(self.grid, 1)
        strip = QHBoxLayout()
        strip.setSpacing(sp(8))
        info = QVBoxLayout()
        info.setSpacing(0)
        self.strip_title = ElidedLabel("", 13, "semibold")
        self.strip_sub = ElidedLabel("", 11, "regular", "rgba")
        info.addWidget(self.strip_title)
        info.addWidget(self.strip_sub)
        strip.addLayout(info, 1)
        self.badge = Badge("", "#FFFFFF", "glass")
        strip.addWidget(self.badge)
        self.buttons: Dict[str, IconButton] = {}
        for key, icon_name, tip in (("edit", "edit", "Editar visita"), ("done", "check", "Marcar como realizada"),
                                    ("missed", "close", "Marcar como no atendida"),
                                    ("resched", "calendar", "Reprogramar"), ("delete", "trash", "Eliminar visita")):
            b = IconButton(icon_name, tip, "glass", 34)
            b.clicked.connect(lambda _=False, k=key: view.visit_action(k))
            self.buttons[key] = b
            strip.addWidget(b)
        self.primary = PillButton("Ver orden", "orders", "white", 36)
        self.primary.clicked.connect(lambda: view.visit_action("primary"))
        strip.addWidget(self.primary)
        lay.addLayout(strip)


class AgendaView(ModuleView):
    route = "agenda"
    watch = ("visits", "orders", "technicians", "clients")
    page_title = "Agenda y visitas técnicas"
    subtitle = "Organiza las visitas del personal y controla los conflictos de horario."
    primary_text = "Programar visita"
    list_title = "Visitas del periodo"
    tabs_spec = (("day", "Día"), ("week", "Semana"), ("month", "Mes"))
    stat_specs = (("Visitas de hoy", "clock", Palette.PRIMARY, ""),
                  ("Próximos 14 días", "calendar", Palette.INFO, "line"),
                  ("Resultado de visitas", "check", Palette.SUCCESS, "tiles"),
                  ("Sin registrar", "alert", Palette.DANGER, ""))
    filters_spec = ("client", "technician", "status")
    status_options = [(v[0], k) for k, v in VISIT_STATUSES.items()]
    search_hint = "Orden, cliente o instalación"
    empty_list = "No hay visitas en este periodo."

    def build(self):
        st = self.app_state.view_state.get(self.route, {})
        if st.get("tab") not in ("day", "week", "month"):
            self.app_state.view_state.setdefault(self.route, {})["tab"] = "week"
        self.anchor = date.fromisoformat(self.app_state.view_state.get("agenda_anchor", date.today().isoformat()))
        self._visits: List[Dict] = []
        super().build()

    def make_detail(self) -> QWidget:
        self.card = CalendarCard(self)
        return self.card

    def update_stats(self):
        s = visit_service.summary()
        a, b, c, d = self.stat_cards
        a.set_value(str(s["today"]), f"{s['week']} en los próximos 7 días")
        b.set_value(str(s["scheduled"]), "visitas programadas")
        b.set_chart(s["per_day"])
        c.set_value(str(s["done"]), "realizadas")
        c.set_chart([(str(s["done"]), "Realiz."), (str(s["rescheduled"]), "Reprog."), (str(s["missed"]), "No atend.")])
        d.set_value(str(s["overdue"]), "visitas pasadas sin resultado", Palette.DANGER if s["overdue"] else "")

    def load_rows(self, f: Filters) -> List[ListRow]:
        a, b = period(f.tab, self.anchor)
        self._visits = visit_service.list_visits(a.isoformat(), b.isoformat(), f)
        rows = []
        for v in self._visits:
            label, color = VISIT_STATUSES[v["status"]]
            d = date.fromisoformat(v["date"])
            rows.append(ListRow(id=v["id"], title=f"{v['start_time']} · # {v['order_number']}",
                                subtitle=f"{v['client']} · {v['technicians'] or 'Sin técnico'}", badge=label,
                                badge_color=color, value=f"{DAYS[d.weekday()]} {d.day:02d}",
                                initials=initials(v["client"]), avatar_color=avatar_color(v["client"])))
        return rows

    def tab_counts(self) -> Dict[str, int]:
        out = {}
        for key, _ in self.tabs_spec:
            a, b = period(key, self.anchor)
            out[key] = len(visit_service.list_visits(a.isoformat(), b.isoformat(), self.filters))
        return out

    def refresh(self):
        super().refresh()
        self.card.period_label.setText(period_label(self.filters.tab, self.anchor))
        self._paint_calendar()

    def _paint_calendar(self):
        self.card.grid.set_data(self.filters.tab, self.anchor, self._visits, self.list.current_id() or 0)

    # --- Navegación de periodo ---
    def shift(self, delta: int):
        mode = self.filters.tab
        if mode == "day":
            self.anchor += timedelta(days=delta)
        elif mode == "week":
            self.anchor += timedelta(days=7 * delta)
        else:
            m = self.anchor.month - 1 + delta
            y = self.anchor.year + m // 12
            m = m % 12 + 1
            self.anchor = self.anchor.replace(year=y, month=m, day=min(self.anchor.day, calendar.monthrange(y, m)[1]))
        self.app_state.view_state["agenda_anchor"] = self.anchor.isoformat()
        self.refresh()

    def go_today(self):
        self.anchor = date.today()
        self.app_state.view_state["agenda_anchor"] = self.anchor.isoformat()
        self.refresh()

    def on_day(self, iso: str):
        self.anchor = date.fromisoformat(iso)
        self.app_state.view_state["agenda_anchor"] = iso
        if self.filters.tab == "month":
            self.refresh()
        else:
            self.tabs.set_current("day")
            self._on_tab("day")

    def select_visit(self, visit_id: int):
        self.list.select_id(visit_id)

    def select_record(self, record_id: int):
        v = visit_service.get_visit(record_id)
        if v:
            self.anchor = date.fromisoformat(v["date"])
            self.app_state.view_state["agenda_anchor"] = v["date"]
        self.app_state.select(self.route, record_id)
        self.refresh()
        super().select_record(record_id)

    # --- Detalle ---
    def show_detail(self, record_id: int):
        v = visit_service.get_visit(record_id) if record_id else None
        self._current = v
        c = self.card
        if v:
            label, color = VISIT_STATUSES[v["status"]]
            d = date.fromisoformat(v["date"])
            c.strip_title.setText(f"{v['start_time']}–{v['end_time']} · # {v['order_number']} · {v['client']}")
            c.strip_sub.setText(f"{DAYS_LONG[d.weekday()]} {d.day}/{d.month:02d} · {v['address'] or 'Sin dirección'} · "
                                f"{v['contact_name'] or 'Contacto'} {v['contact_phone'] or ''} · {v['technicians'] or ''}")
            c.badge.set(label, color)
            c.badge.show()
            open_ = v["status"] == "programada"
            c.buttons["edit"].setEnabled(open_)
            c.buttons["done"].setEnabled(open_)
            c.buttons["missed"].setEnabled(open_)
            c.buttons["resched"].setEnabled(v["status"] in ("programada", "no_atendida"))
            c.buttons["delete"].setEnabled(self.app_state.can("delete"))
            c.primary.setText("Ver orden")
        else:
            c.strip_title.setText("Ninguna visita seleccionada")
            c.strip_sub.setText("Selecciona una visita del listado o del calendario.")
            c.badge.hide()
            for b in c.buttons.values():
                b.setEnabled(False)
            c.primary.setText("Programar visita")
        c.primary.setFixedSize(c.primary.sizeHint())
        self._paint_calendar()

    def visit_action(self, key: str):
        v = getattr(self, "_current", None)
        if key == "primary":
            if v:
                self.app_state.navigate("orders", v["order_id"])
            else:
                self.on_create()
            return
        if not v:
            return
        if key == "edit":
            dlg = managers.VisitDialog(self, v["id"])
            if dlg.exec() == QDialog.DialogCode.Accepted:
                self.app_state.notify("visits")
                self.app_state.notify("orders")
                self.app_state.toast("Visita actualizada.")
        elif key == "done":
            self.run(visit_service.set_status, v["id"], "realizada", success="Visita registrada como realizada.", entity="visits")
        elif key == "missed":
            self.run(visit_service.set_status, v["id"], "no_atendida", success="Visita registrada como no atendida.",
                     entity="visits")
        elif key == "resched":
            managers.reschedule_visit(self, v["id"])
        elif key == "delete":
            if self.allowed("delete", "eliminar visitas") and confirm(
                    self, "Eliminar visita", f"¿Eliminar la visita del {v['date']} ({v['order_number']})?"):
                self.run(visit_service.delete_visit, v["id"], success="Visita eliminada.", entity="visits")

    def on_create(self):
        day = self.anchor.isoformat() if self.anchor >= date.today() else date.today().isoformat()
        dlg = managers.VisitDialog(self, day=day)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self.app_state.select(self.route, dlg.result_value)
            self.app_state.notify("visits")
            self.app_state.notify("orders")
            self.app_state.toast("Visita programada.")
