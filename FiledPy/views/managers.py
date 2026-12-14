"""Diálogos de gestión: instalaciones/equipos, evidencias, actividades, visitas, informes, firmas y PDF."""
from __future__ import annotations

import shutil
from datetime import datetime
from pathlib import Path
from typing import List, Optional

from PySide6.QtCore import QMimeData, QPointF, QSize, Qt, QTime, QTimer, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QIcon, QImage, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QCheckBox, QDialog, QFileDialog, QGridLayout,
                               QHBoxLayout, QHeaderView, QLineEdit, QListWidget, QListWidgetItem, QPlainTextEdit,
                               QTableWidget, QTableWidgetItem, QTabWidget, QTimeEdit, QVBoxLayout, QWidget)

from components.controls import ComboField, DateField, FieldLabel, IconButton, PillButton
from components.dialogs import BaseDialog, FormDialog, TableDialog, confirm, show_error
from database.db import data_dir
from models.app_state import AppState
from models.entities import ATTACHMENT_KINDS, OPEN_ORDER_STATUSES, TECH_STATUSES
from services import (catalog_service, client_service, order_service, pdf_service, report_service,
                      technician_service, visit_service)
from services.base import ServiceError, fmt_date, setting
from theme import Palette, font, sp, spf
from views import editors


def _state() -> AppState:
    return AppState.get()


def _small_btn(text: str, icon_name: str, slot, variant: str = "secondary") -> PillButton:
    b = PillButton(text, icon_name, variant, 34)
    b.clicked.connect(slot)
    return b


# --- Instalaciones y equipos ---
class InstallationsDialog(BaseDialog):
    def __init__(self, parent, client_id: int, focus: str = "installations"):
        c = client_service.get_client(client_id)
        super().__init__(parent, f"Instalaciones de {c['name']}", "Gestione las instalaciones y sus equipos asociados.",
                         980, "building")
        self.client_id = client_id
        grid = QHBoxLayout()
        grid.setSpacing(sp(16))
        left = QVBoxLayout()
        left.addWidget(FieldLabel("Instalaciones", 13, "semibold", Palette.TEXT))
        self.inst_list = QListWidget()
        self.inst_list.setMinimumWidth(sp(300))
        self.inst_list.currentRowChanged.connect(self._load_equipment)
        left.addWidget(self.inst_list, 1)
        lb = QHBoxLayout()
        lb.addWidget(_small_btn("Nueva", "plus", self._new_inst, "soft"))
        lb.addWidget(_small_btn("Editar", "edit", self._edit_inst))
        lb.addWidget(_small_btn("Historial", "history", self._history))
        self.del_inst_btn = IconButton("trash", "Eliminar instalación", "light", 34)
        self.del_inst_btn.clicked.connect(self._del_inst)
        lb.addWidget(self.del_inst_btn)
        left.addLayout(lb)
        grid.addLayout(left, 4)
        right = QVBoxLayout()
        self.inst_info = FieldLabel("", 12, "regular", Palette.TEXT_2)
        self.inst_info.setWordWrap(True)
        right.addWidget(FieldLabel("Equipos de la instalación", 13, "semibold", Palette.TEXT))
        right.addWidget(self.inst_info)
        self.eq_table = QTableWidget(0, 5)
        self.eq_table.setHorizontalHeaderLabels(["Equipo", "Marca", "Modelo", "Serie", "Características"])
        self.eq_table.verticalHeader().hide()
        self.eq_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.eq_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.eq_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.eq_table.horizontalHeader().setStretchLastSection(True)
        self.eq_table.doubleClicked.connect(self._edit_eq)
        self.eq_table.setMinimumHeight(sp(300))
        right.addWidget(self.eq_table, 1)
        rb = QHBoxLayout()
        rb.addWidget(_small_btn("Nuevo equipo", "plus", self._new_eq, "soft"))
        rb.addWidget(_small_btn("Editar", "edit", self._edit_eq))
        rb.addStretch(1)
        self.del_eq_btn = IconButton("trash", "Eliminar equipo", "light", 34)
        self.del_eq_btn.clicked.connect(self._del_eq)
        rb.addWidget(self.del_eq_btn)
        right.addLayout(rb)
        grid.addLayout(right, 6)
        self.body.addLayout(grid)
        self.add_button("Cerrar", "primary", slot=self.accept)
        self._installs: List[dict] = []
        self._equipment: List[dict] = []
        self._reload()
        if focus == "new":
            QTimer.singleShot(0, self._new_inst)

    def _reload(self, select_id: Optional[int] = None):
        cur = select_id or self._current_inst_id()
        self._installs = client_service.list_installations(self.client_id)
        self.inst_list.clear()
        for i in self._installs:
            it = QListWidgetItem(f"{i['name']}\n{i['location']} · {i['equipment_count']} equipos")
            it.setData(Qt.ItemDataRole.UserRole, i["id"])
            self.inst_list.addItem(it)
        idx = next((k for k, i in enumerate(self._installs) if i["id"] == cur), 0)
        if self._installs:
            self.inst_list.setCurrentRow(idx)
        else:
            self._load_equipment(-1)

    def _current_inst_id(self) -> Optional[int]:
        it = self.inst_list.currentItem()
        return it.data(Qt.ItemDataRole.UserRole) if it else None

    def _load_equipment(self, row: int):
        inst = self._installs[row] if 0 <= row < len(self._installs) else None
        self._equipment = client_service.list_equipment(inst["id"]) if inst else []
        if inst:
            self.inst_info.setText(f"Contacto: {inst['contact_name'] or '—'} · {inst['contact_phone'] or '—'}\n"
                                   f"{inst['description'] or ''}".strip())
        else:
            self.inst_info.setText("Registre la primera instalación del cliente.")
        self.eq_table.setRowCount(len(self._equipment))
        for r, e in enumerate(self._equipment):
            for c, k in enumerate(("name", "brand", "model", "serial", "specs")):
                self.eq_table.setItem(r, c, QTableWidgetItem(e[k] or ""))

    def _new_inst(self):
        nid = editors.edit_installation(self, self.client_id)
        if nid:
            self._reload(nid)

    def _edit_inst(self):
        iid = self._current_inst_id()
        if iid and editors.edit_installation(self, self.client_id, iid):
            self._reload(iid)

    def _del_inst(self):
        iid = self._current_inst_id()
        if not iid or not _state().can("delete"):
            show_error(self, "Seleccione una instalación (requiere permiso para eliminar).")
            return
        if confirm(self, "Eliminar instalación", "Se eliminará la instalación y todos sus equipos. ¿Desea continuar?"):
            try:
                client_service.delete_installation(iid)
            except ServiceError as e:
                show_error(self, str(e))
                return
            _state().notify("clients")
            self._reload()

    def _history(self):
        iid = self._current_inst_id()
        if not iid:
            return
        rows = client_service.client_history(self.client_id, iid)
        st = order_service.status_map()
        TableDialog(self, "Historial de servicios de la instalación",
                    ["Orden", "Tipo", "Estado", "Creada", "Programada", "Descripción"],
                    [[r["number"], r["type"], st[r["status"]][0], fmt_date(r["created_at"]),
                      fmt_date(r["scheduled_date"]), r["description"]] for r in rows]).exec()

    def _current_eq(self) -> Optional[dict]:
        r = self.eq_table.currentRow()
        return self._equipment[r] if 0 <= r < len(self._equipment) else None

    def _new_eq(self):
        iid = self._current_inst_id()
        if not iid:
            show_error(self, "Primero cree o seleccione una instalación.")
            return
        if editors.edit_equipment(self, iid):
            self._reload(iid)

    def _edit_eq(self, *_):
        eq, iid = self._current_eq(), self._current_inst_id()
        if eq and editors.edit_equipment(self, iid, eq):
            self._reload(iid)

    def _del_eq(self):
        eq = self._current_eq()
        if eq and confirm(self, "Eliminar equipo", f"¿Eliminar el equipo «{eq['name']}»?"):
            client_service.delete_equipment(eq["id"])
            _state().notify("clients")
            self._reload(self._current_inst_id())


# --- Evidencias y adjuntos ---
class AttachmentsDialog(BaseDialog):
    def __init__(self, parent, order_id: int):
        o = order_service.get_order(order_id)
        super().__init__(parent, f"Evidencias de {o['number']}",
                         "Fotografías del antes y después, evidencias y documentos de la orden.", 900, "camera")
        self.order_id = order_id
        bar = QHBoxLayout()
        self.kind_filter = ComboField("Todas las categorías")
        self.kind_filter.set_options([(v, k) for k, v in ATTACHMENT_KINDS.items()], keep=False)
        self.kind_filter.currentIndexChanged.connect(self._reload)
        bar.addWidget(self.kind_filter, 1)
        self.add_kind = ComboField()
        self.add_kind.set_options([(f"Agregar como: {v}", k) for k, v in ATTACHMENT_KINDS.items()], keep=False)
        bar.addWidget(self.add_kind, 1)
        bar.addWidget(_small_btn("Agregar archivos", "upload", self._add, "soft"))
        self.body.addLayout(bar)
        self.grid = QListWidget()
        self.grid.setViewMode(QListWidget.ViewMode.IconMode)
        self.grid.setIconSize(QSize(sp(150), sp(110)))
        self.grid.setGridSize(QSize(sp(176), sp(160)))
        self.grid.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.grid.setMovement(QListWidget.Movement.Static)
        self.grid.setWordWrap(True)
        self.grid.setMinimumHeight(sp(360))
        self.grid.itemDoubleClicked.connect(lambda _it: self._open())
        self.body.addWidget(self.grid)
        actions = QHBoxLayout()
        actions.addWidget(_small_btn("Abrir", "eye", self._open))
        actions.addWidget(_small_btn("Editar datos", "edit", self._edit))
        actions.addWidget(_small_btn("Eliminar", "trash", self._delete, "danger"))
        actions.addStretch(1)
        self.count_label = FieldLabel("", 12, "regular", Palette.MUTED)
        actions.addWidget(self.count_label)
        self.body.addLayout(actions)
        self.add_button("Cerrar", "primary", slot=self.accept)
        self._rows: List[dict] = []
        self._reload()

    def _reload(self, *_):
        self._rows = order_service.list_attachments(self.order_id, self.kind_filter.value() or "")
        self.grid.clear()
        for a in self._rows:
            if a["is_image"] and a["exists"]:
                pm = QPixmap(a["file_path"]).scaled(sp(150), sp(110), Qt.AspectRatioMode.KeepAspectRatio,
                                                    Qt.TransformationMode.SmoothTransformation)
                icon = QIcon(pm)
            else:
                from components.icons import make_icon
                icon = make_icon("reports" if a["exists"] else "alert", Palette.PRIMARY, 64)
            it = QListWidgetItem(icon, f"{ATTACHMENT_KINDS.get(a['kind'], a['kind'])}\n{a['caption']}")
            it.setData(Qt.ItemDataRole.UserRole, a["id"])
            it.setToolTip(a["file_path"])
            self.grid.addItem(it)
        self.count_label.setText(f"{len(self._rows)} archivo(s)")

    def _current(self) -> Optional[dict]:
        it = self.grid.currentItem()
        if not it:
            return None
        aid = it.data(Qt.ItemDataRole.UserRole)
        return next((a for a in self._rows if a["id"] == aid), None)

    def _add(self):
        files, _ = QFileDialog.getOpenFileNames(self, "Seleccionar archivos", str(Path.home()),
                                                "Imágenes y documentos (*.png *.jpg *.jpeg *.bmp *.webp *.pdf *.docx *.xlsx *.txt);;Todos (*.*)")
        if not files:
            return
        errors = []
        for f in files:
            try:
                order_service.add_attachment(self.order_id, f, self.add_kind.value() or "evidencia")
            except ServiceError as e:
                errors.append(str(e))
        _state().notify("orders")
        self._reload()
        if errors:
            show_error(self, "\n".join(errors))
        else:
            _state().toast(f"{len(files)} archivo(s) agregado(s).")

    def _open(self):
        a = self._current()
        if a:
            QDesktopServices.openUrl(QUrl.fromLocalFile(a["file_path"]))

    def _edit(self):
        a = self._current()
        if not a:
            return
        fields = [{"key": "kind", "label": "Categoría", "type": "combo",
                   "options": [(v, k) for k, v in ATTACHMENT_KINDS.items()]},
                  {"key": "caption", "label": "Descripción"}]
        dlg = FormDialog(self, "Datos del adjunto", fields, a,
                         lambda v: order_service.update_attachment(a["id"], v["kind"], v["caption"]), width=460)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            _state().notify("orders")
            self._reload()

    def _delete(self):
        a = self._current()
        if a and confirm(self, "Eliminar adjunto", f"¿Eliminar «{a['caption']}»? El archivo se borrará de FiledPy."):
            order_service.delete_attachment(a["id"])
            _state().notify("orders")
            self._reload()


# --- Actividades ---
class ActivitiesDialog(BaseDialog):
    def __init__(self, parent, order_id: int):
        o = order_service.get_order(order_id)
        super().__init__(parent, f"Actividades de {o['number']}", "Marque las actividades a medida que se completan.",
                         560, "list_check")
        self.order_id = order_id
        row = QHBoxLayout()
        self.input = QLineEdit()
        self.input.setPlaceholderText("Nueva actividad (Enter para agregar)")
        self.input.returnPressed.connect(self._add)
        row.addWidget(self.input, 1)
        row.addWidget(_small_btn("Agregar", "plus", self._add, "soft"))
        self.body.addLayout(row)
        self.list = QListWidget()
        self.list.setMinimumHeight(sp(280))
        self.list.itemChanged.connect(self._toggle)
        self.body.addWidget(self.list)
        del_btn = _small_btn("Quitar seleccionada", "trash", self._delete, "danger")
        self.footer.insertWidget(0, del_btn)
        self.add_button("Cerrar", "primary", slot=self.accept)
        self._reload()

    def _reload(self):
        self.list.blockSignals(True)
        self.list.clear()
        for a in order_service.list_activities(self.order_id):
            it = QListWidgetItem(a["description"])
            it.setData(Qt.ItemDataRole.UserRole, a["id"])
            it.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsSelectable)
            it.setCheckState(Qt.CheckState.Checked if a["done"] else Qt.CheckState.Unchecked)
            self.list.addItem(it)
        self.list.blockSignals(False)

    def _add(self):
        try:
            order_service.add_activity(self.order_id, self.input.text())
        except ServiceError as e:
            self.show_error(str(e))
            return
        self.clear_error()
        self.input.clear()
        _state().notify("orders")
        self._reload()

    def _toggle(self, it: QListWidgetItem):
        # Guardado automático al marcar
        order_service.set_activity_done(it.data(Qt.ItemDataRole.UserRole), it.checkState() == Qt.CheckState.Checked)
        _state().notify("orders")

    def _delete(self):
        it = self.list.currentItem()
        if it:
            order_service.delete_activity(it.data(Qt.ItemDataRole.UserRole))
            _state().notify("orders")
            self._reload()


# --- Visitas ---
class VisitDialog(BaseDialog):
    def __init__(self, parent, visit_id: Optional[int] = None, order_id: Optional[int] = None, day: str = ""):
        super().__init__(parent, "Editar visita" if visit_id else "Programar visita técnica",
                         "Asigne técnicos, fecha y horario. Se validan los cruces de horario.", 720, "calendar")
        self.visit_id = visit_id
        self.result_value = None
        v = visit_service.get_visit(visit_id) if visit_id else None
        orders = order_service.order_options(OPEN_ORDER_STATUSES)
        if v and v["order_id"] not in [o["id"] for o in orders]:
            orders.insert(0, {"id": v["order_id"], "number": v["order_number"], "client": v["client"]})
        grid = QGridLayout()
        grid.setHorizontalSpacing(sp(14))
        grid.setVerticalSpacing(sp(6))
        self.order_combo = ComboField("Seleccione una orden…")
        self.order_combo.set_options([(f"{o['number']} · {o['client']}", o["id"]) for o in orders], keep=False)
        self.order_combo.currentIndexChanged.connect(self._order_changed)
        self.date_field = DateField(allow_empty=False)
        self.start_edit = QTimeEdit(QTime(9, 0))
        self.end_edit = QTimeEdit(QTime(11, 0))
        for t in (self.start_edit, self.end_edit):
            t.setDisplayFormat("HH:mm")
            t.timeChanged.connect(self._check)
        self.date_field.dateChanged.connect(self._check)
        self.notes = QPlainTextEdit()
        self.notes.setFixedHeight(sp(56))
        self.info = FieldLabel("", 12, "regular", Palette.TEXT_2)
        self.info.setWordWrap(True)
        grid.addWidget(FieldLabel("Orden de servicio *"), 0, 0, 1, 3)
        grid.addWidget(self.order_combo, 1, 0, 1, 3)
        grid.addWidget(self.info, 2, 0, 1, 3)
        grid.addWidget(FieldLabel("Fecha *"), 3, 0)
        grid.addWidget(FieldLabel("Inicio *"), 3, 1)
        grid.addWidget(FieldLabel("Fin *"), 3, 2)
        grid.addWidget(self.date_field, 4, 0)
        grid.addWidget(self.start_edit, 4, 1)
        grid.addWidget(self.end_edit, 4, 2)
        grid.addWidget(FieldLabel("Observaciones"), 5, 0, 1, 3)
        grid.addWidget(self.notes, 6, 0, 1, 3)
        self.body.addLayout(grid)
        self.body.addWidget(FieldLabel("Técnicos asignados *", 12, "medium"))
        self.techs = QListWidget()
        self.techs.setFixedHeight(sp(132))
        self.techs.itemChanged.connect(self._check)
        self.body.addWidget(self.techs)
        self.conflict = FieldLabel("", 12, "medium", Palette.SUCCESS)
        self.conflict.setWordWrap(True)
        self.body.addWidget(self.conflict)
        self.add_button("Cancelar", "secondary", slot=self.reject)
        self.add_button("Guardar visita", "primary", "check", self._save)
        selected = v["technician_ids"] if v else []
        for t in technician_service.technician_options(only_active=True):
            it = QListWidgetItem(f"{t['name']} — {t['specialties'] or 'Sin especialidad'} ({TECH_STATUSES[t['status']][0]})")
            it.setData(Qt.ItemDataRole.UserRole, t["id"])
            it.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable)
            it.setCheckState(Qt.CheckState.Checked if t["id"] in selected else Qt.CheckState.Unchecked)
            self.techs.addItem(it)
        if v:
            self.order_combo.set_value(v["order_id"])
            self.date_field.set_value(v["date"])
            self.start_edit.setTime(QTime.fromString(v["start_time"], "HH:mm"))
            self.end_edit.setTime(QTime.fromString(v["end_time"], "HH:mm"))
            self.notes.setPlainText(v["notes"] or "")
        else:
            if order_id:
                self.order_combo.set_value(order_id)
            if day:
                self.date_field.set_value(day)
        self._order_changed()

    def _tech_ids(self) -> List[int]:
        return [self.techs.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.techs.count())
                if self.techs.item(i).checkState() == Qt.CheckState.Checked]

    def _order_changed(self, *_):
        oid = self.order_combo.value()
        if not oid:
            self.info.setText("")
            return
        o = order_service.get_order(oid)
        self.info.setText(f"{o['client']} · {o['installation'] or 'Sin instalación'}\n"
                          f"Dirección: {o['address'] or '—'} · Contacto: {o['contact_name'] or '—'} "
                          f"{o['contact_phone'] or o['client_phone'] or ''}")
        if not self.visit_id and not self._tech_ids():
            self.techs.blockSignals(True)
            for i in range(self.techs.count()):
                if self.techs.item(i).data(Qt.ItemDataRole.UserRole) in o["technician_ids"]:
                    self.techs.item(i).setCheckState(Qt.CheckState.Checked)
            self.techs.blockSignals(False)
        self._check()

    def _check(self, *_):
        start, end = self.start_edit.time().toString("HH:mm"), self.end_edit.time().toString("HH:mm")
        if end <= start:
            self.conflict.setStyleSheet(f"color: {Palette.DANGER};")
            self.conflict.setText("La hora de fin debe ser posterior a la de inicio.")
            return
        conflicts = visit_service.find_conflicts(self._tech_ids(), self.date_field.value(), start, end, self.visit_id or 0)
        if conflicts:
            self.conflict.setStyleSheet(f"color: {Palette.DANGER};")
            self.conflict.setText("Conflicto de horario: " + "; ".join(conflicts))
        elif self._tech_ids():
            self.conflict.setStyleSheet(f"color: {Palette.SUCCESS};")
            self.conflict.setText("Técnicos disponibles en el horario seleccionado.")
        else:
            self.conflict.setText("")

    def _save(self):
        data = {"order_id": self.order_combo.value(), "date": self.date_field.value(),
                "start_time": self.start_edit.time().toString("HH:mm"), "end_time": self.end_edit.time().toString("HH:mm"),
                "notes": self.notes.toPlainText()}
        try:
            self.result_value = visit_service.save_visit(data, self._tech_ids(), self.visit_id)
        except ServiceError as e:
            self.show_error(str(e))
            return
        self.accept()


def reschedule_visit(parent, visit_id: int) -> Optional[int]:
    v = visit_service.get_visit(visit_id)
    fields = [{"key": "date", "label": "Nueva fecha", "type": "date", "required": True, "span": 2},
              {"key": "start_time", "label": "Inicio", "type": "time"},
              {"key": "end_time", "label": "Fin", "type": "time"},
              {"key": "reason", "label": "Motivo de la reprogramación", "type": "multiline", "span": 2, "height": 56}]
    dlg = FormDialog(parent, "Reprogramar visita", fields,
                     {"date": v["date"], "start_time": v["start_time"], "end_time": v["end_time"]},
                     lambda d: visit_service.reschedule(visit_id, d["date"], d["start_time"], d["end_time"], d["reason"]),
                     "La visita actual quedará registrada como reprogramada.", "calendar", "Reprogramar", 520)
    if dlg.exec() == QDialog.DialogCode.Accepted:
        _state().select("agenda", dlg.result_value)
        _state().notify("visits")
        _state().notify("orders")
        _state().toast("Visita reprogramada.")
        return dlg.result_value
    return None


# --- Firma ---
class SignaturePad(QWidget):
    """Área para firmar con el mouse o lápiz."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(sp(130))
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.strokes: List[List[QPointF]] = []
        self.background: Optional[QImage] = None
        self.dirty = False

    def load(self, path: str):
        self.strokes = []
        self.background = QImage(path) if path and Path(path).exists() else None
        self.dirty = False
        self.update()

    def clear_pad(self):
        self.strokes = []
        self.background = None
        self.dirty = True
        self.update()

    def is_empty(self) -> bool:
        return not self.strokes and self.background is None

    def mousePressEvent(self, e):
        self.strokes.append([e.position()])
        self.dirty = True

    def mouseMoveEvent(self, e):
        if self.strokes:
            self.strokes[-1].append(e.position())
            self.update()

    def to_image(self) -> QImage:
        img = QImage(self.size() * 2, QImage.Format.Format_ARGB32)
        img.fill(Qt.GlobalColor.transparent)
        p = QPainter(img)
        p.scale(2, 2)
        self._draw(p, transparent=True)
        p.end()
        return img

    def _draw(self, p: QPainter, transparent: bool = False):
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self.background is not None:
            p.drawImage(self.rect(), self.background)
        p.setPen(QPen(QColor("#1B1A3A"), spf(2.2), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        for s in self.strokes:
            if len(s) == 1:
                p.drawPoint(s[0])
            path = QPainterPath(s[0])
            for pt in s[1:]:
                path.lineTo(pt)
            p.drawPath(path)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor(Palette.BORDER), 1, Qt.PenStyle.DashLine))
        p.setBrush(QColor(Palette.SURFACE_2))
        p.drawRoundedRect(self.rect().adjusted(1, 1, -1, -1), spf(10), spf(10))
        if self.is_empty():
            p.setPen(QColor(Palette.MUTED))
            p.setFont(font(12))
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "Firme aquí")
        self._draw(p)


# --- Editor de informe técnico ---
class ReportEditorDialog(BaseDialog):
    FIELDS = ("diagnosis", "work_done", "activities", "results", "observations", "recommendations")

    def __init__(self, parent, report_id: int):
        r = report_service.get_report(report_id)
        super().__init__(parent, f"Informe técnico {r['number']}",
                         f"Orden {r['order_number']} · {r['client']} · Los cambios se guardan automáticamente.",
                         880, "reports")
        self.report_id = report_id
        self.locked = r["status"] == "finalizado"
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(700)
        self._timer.timeout.connect(self.save_now)
        tabs = QTabWidget()
        self.edits = {}
        labels = {"diagnosis": "Diagnóstico *", "work_done": "Descripción del trabajo ejecutado *",
                  "activities": "Actividades realizadas", "results": "Resultados *",
                  "observations": "Observaciones", "recommendations": "Recomendaciones"}
        for title, keys in (("Trabajo", ("diagnosis", "work_done", "activities", "results")),
                            ("Observaciones", ("observations", "recommendations"))):
            page = QWidget()
            pl = QGridLayout(page)
            pl.setHorizontalSpacing(sp(14))
            pl.setVerticalSpacing(sp(4))
            for i, k in enumerate(keys):
                ed = QPlainTextEdit(r[k] or "")
                ed.setMinimumHeight(sp(96))
                ed.textChanged.connect(self._schedule)
                ed.setEnabled(not self.locked)
                self.edits[k] = ed
                pl.addWidget(FieldLabel(labels[k]), (i // 2) * 2, i % 2)
                pl.addWidget(ed, (i // 2) * 2 + 1, i % 2)
            if title == "Observaciones":
                pl.addWidget(FieldLabel("Fecha de ejecución *"), 2, 0)
                pl.addWidget(FieldLabel("Fecha de cierre *"), 2, 1)
                self.exec_date = DateField()
                self.close_date = DateField()
                self.exec_date.set_value(r["execution_date"])
                self.close_date.set_value(r["closing_date"])
                for d in (self.exec_date, self.close_date):
                    d.dateChanged.connect(self._schedule)
                    d.setEnabled(not self.locked)
                pl.addWidget(self.exec_date, 3, 0)
                pl.addWidget(self.close_date, 3, 1)
                mats = r["materials"]
                info = (f"Materiales registrados en la orden: {len(mats)} ítems · "
                        f"{setting('currency_symbol', 'S/')} {r['materials_total']:,.2f}\n"
                        f"Fotografías: {len(r['photos_before'])} antes · {len(r['photos_after'])} después")
                lbl = FieldLabel(info, 12, "regular", Palette.TEXT_2)
                pl.addWidget(lbl, 4, 0, 1, 2)
                brow = QHBoxLayout()
                brow.addWidget(_small_btn("Gestionar materiales", "box", lambda: editors.edit_materials(self, r["order_id"])))
                brow.addWidget(_small_btn("Gestionar fotografías", "camera", lambda: AttachmentsDialog(self, r["order_id"]).exec()))
                brow.addStretch(1)
                pl.addLayout(brow, 5, 0, 1, 2)
            tabs.addTab(page, title)
        # Firmas
        page = QWidget()
        sl = QGridLayout(page)
        sl.setHorizontalSpacing(sp(16))
        self.tech_name = QLineEdit(r["tech_name"] or "")
        self.client_name = QLineEdit(r["client_name"] or "")
        for w in (self.tech_name, self.client_name):
            w.textChanged.connect(self._schedule)
            w.setEnabled(not self.locked)
        self.tech_pad = SignaturePad()
        self.client_pad = SignaturePad()
        self.tech_pad.load(r["tech_signature"])
        self.client_pad.load(r["client_signature"])
        self.tech_pad.setEnabled(not self.locked)
        self.client_pad.setEnabled(not self.locked)
        self.conformity = QCheckBox("El cliente declara su conformidad con el servicio realizado")
        self.conformity.setChecked(bool(r["client_conformity"]))
        self.conformity.toggled.connect(self._schedule)
        self.conformity.setEnabled(not self.locked)
        sl.addWidget(FieldLabel("Nombre del técnico *"), 0, 0)
        sl.addWidget(FieldLabel("Nombre de quien da conformidad *"), 0, 1)
        sl.addWidget(self.tech_name, 1, 0)
        sl.addWidget(self.client_name, 1, 1)
        sl.addWidget(FieldLabel("Firma del técnico *"), 2, 0)
        sl.addWidget(FieldLabel("Firma del cliente"), 2, 1)
        sl.addWidget(self.tech_pad, 3, 0)
        sl.addWidget(self.client_pad, 3, 1)
        crow = QHBoxLayout()
        b1 = _small_btn("Borrar firma", "close", self.tech_pad.clear_pad)
        b2 = _small_btn("Borrar firma", "close", self.client_pad.clear_pad)
        b1.setEnabled(not self.locked)
        b2.setEnabled(not self.locked)
        sl.addWidget(b1, 4, 0, Qt.AlignmentFlag.AlignLeft)
        sl.addWidget(b2, 4, 1, Qt.AlignmentFlag.AlignLeft)
        sl.addWidget(self.conformity, 5, 0, 1, 2)
        sl.addLayout(crow, 6, 0)
        tabs.addTab(page, "Firmas y conformidad")
        self.body.addWidget(tabs)
        self.saved_label = FieldLabel("Informe finalizado (solo lectura)." if self.locked else "", 11, "regular", Palette.MUTED)
        self.footer.insertWidget(0, self.saved_label)
        self.add_button("Vista previa PDF", "secondary", "eye", self._preview)
        if not self.locked:
            self.add_button("Finalizar informe", "soft", "check", self._finalize)
        self.add_button("Cerrar", "primary", slot=self.accept)

    def _schedule(self, *_):
        if not self.locked:
            self._timer.start()

    def _signature(self, pad: SignaturePad, who: str, current: str) -> str:
        if not pad.dirty:
            return current
        if pad.is_empty():
            return ""
        path = data_dir() / "signatures" / f"report{self.report_id}_{who}_{datetime.now():%H%M%S}.png"
        if not pad.to_image().save(str(path)):
            raise ServiceError("No se pudo guardar la firma.")
        pad.dirty = False
        pad.load(str(path))
        return str(path)

    def save_now(self) -> bool:
        if self.locked:
            return True
        r = report_service.get_report(self.report_id)
        data = {k: self.edits[k].toPlainText() for k in self.FIELDS}
        data.update({"execution_date": self.exec_date.value(), "closing_date": self.close_date.value(),
                     "tech_name": self.tech_name.text(), "client_name": self.client_name.text(),
                     "client_conformity": 1 if self.conformity.isChecked() else 0})
        try:
            data["tech_signature"] = self._signature(self.tech_pad, "tech", r["tech_signature"])
            data["client_signature"] = self._signature(self.client_pad, "client", r["client_signature"])
            report_service.save_report(self.report_id, data)
        except ServiceError as e:
            self.show_error(str(e))
            return False
        self.saved_label.setText(f"Guardado automáticamente {datetime.now():%H:%M:%S}")
        _state().notify("reports")
        return True

    def _preview(self):
        if self.save_now():
            open_pdf(self, lambda: pdf_service.export_report(self.report_id), "Informe técnico")

    def _finalize(self):
        if not self.save_now():
            return
        try:
            report_service.finalize(self.report_id)
        except ServiceError as e:
            self.show_error(str(e))
            return
        _state().notify("all")
        _state().toast("Informe finalizado. Ya puede generar el PDF.")
        self.accept()

    def done(self, result):
        # Asegura el guardado de cambios pendientes al cerrar
        if self._timer.isActive():
            self._timer.stop()
            self.save_now()
        elif not self.locked and (self.tech_pad.dirty or self.client_pad.dirty):
            self.save_now()
        super().done(result)


# --- Visor de PDF ---
class PdfViewerDialog(BaseDialog):
    def __init__(self, parent, path: Path, title: str = "Documento"):
        super().__init__(parent, f"{title} · {path.name}", str(path.parent), 900, "pdf")
        self.path = path
        self.doc = None
        try:
            from PySide6.QtPdf import QPdfDocument
            from PySide6.QtPdfWidgets import QPdfView
            self.doc = QPdfDocument(self)
            self.doc.load(str(path))
            view = QPdfView(self)
            view.setDocument(self.doc)
            view.setPageMode(QPdfView.PageMode.MultiPage)
            view.setZoomMode(QPdfView.ZoomMode.FitToWidth)
            view.setMinimumHeight(sp(480))
            self.body.addWidget(view)
        except ImportError:
            self.body.addWidget(FieldLabel("El visor integrado no está disponible; use «Abrir externo».", 13))
        self.add_button("Abrir externo", "secondary", "eye", lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(path))))
        self.add_button("Guardar como…", "secondary", "download", self._save_as)
        self.add_button("Compartir", "soft", "share", lambda: share_file(self, path))
        self.add_button("Cerrar", "primary", slot=self.accept)

    def _save_as(self):
        target, _ = QFileDialog.getSaveFileName(self, "Guardar PDF", str(Path.home() / self.path.name), "PDF (*.pdf)")
        if target:
            shutil.copy2(self.path, target)
            _state().toast(f"PDF guardado en {target}")


def open_pdf(parent, generator, title: str):
    try:
        path = generator()
    except ServiceError as e:
        show_error(parent, str(e))
        return None
    PdfViewerDialog(parent, Path(path), title).exec()
    return path


def save_pdf_as(parent, generator, default_name: str):
    target, _ = QFileDialog.getSaveFileName(parent, "Guardar PDF", str(Path.home() / default_name), "PDF (*.pdf)")
    if not target:
        return None
    try:
        path = generator(target)
    except ServiceError as e:
        show_error(parent, str(e))
        return None
    _state().toast(f"PDF guardado en {path}")
    return path


def share_file(parent, path: Path):
    """Copia el archivo al portapapeles, abre su carpeta y un correo nuevo para adjuntarlo."""
    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(str(path))])
    mime.setText(str(path))
    QApplication.clipboard().setMimeData(mime)
    QDesktopServices.openUrl(QUrl.fromLocalFile(str(path.parent)))
    company = setting("company_name", "")
    subject = QUrl.toPercentEncoding(f"{path.stem} - {company}").data().decode()
    body = QUrl.toPercentEncoding(f"Adjunto el documento {path.name}.\n\nSaludos,\n{company}").data().decode()
    QDesktopServices.openUrl(QUrl(f"mailto:?subject={subject}&body={body}"))
    _state().toast("Archivo copiado. Se abrió la carpeta y un correo nuevo para adjuntarlo.", "info")


# --- Catálogo ---
class CatalogDialog(BaseDialog):
    def __init__(self, parent):
        super().__init__(parent, "Catálogo de materiales y servicios", "Precios configurables usados en cotizaciones y órdenes.",
                         860, "box")
        bar = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Buscar por código o nombre…")
        self.search.textChanged.connect(self._reload)
        bar.addWidget(self.search, 1)
        bar.addWidget(_small_btn("Nuevo ítem", "plus", self._new, "soft"))
        bar.addWidget(_small_btn("Editar", "edit", self._edit))
        bar.addWidget(_small_btn("Eliminar", "trash", self._delete, "danger"))
        self.body.addLayout(bar)
        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["Código", "Nombre", "Tipo", "Unidad", "Precio", "Estado"])
        self.table.verticalHeader().hide()
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.table.doubleClicked.connect(self._edit)
        self.table.setMinimumHeight(sp(360))
        self.body.addWidget(self.table)
        self.add_button("Cerrar", "primary", slot=self.accept)
        self._rows: List[dict] = []
        self._reload()

    def _reload(self, *_):
        self._rows = catalog_service.list_items(self.search.text().strip())
        cur = setting("currency_symbol", "S/")
        self.table.setRowCount(len(self._rows))
        for r, it in enumerate(self._rows):
            for c, v in enumerate((it["code"], it["name"], it["kind"], it["unit"], f"{cur} {it['price']:,.2f}",
                                   "Activo" if it["active"] else "Inactivo")):
                self.table.setItem(r, c, QTableWidgetItem(v))

    def _current(self):
        r = self.table.currentRow()
        return self._rows[r] if 0 <= r < len(self._rows) else None

    def _new(self):
        if editors.edit_catalog_item(self):
            self._reload()

    def _edit(self, *_):
        it = self._current()
        if it and editors.edit_catalog_item(self, it):
            self._reload()

    def _delete(self):
        it = self._current()
        if not it:
            return
        if confirm(self, "Eliminar ítem", f"¿Eliminar «{it['name']}» del catálogo?"):
            removed = catalog_service.delete_item(it["id"])
            if not removed:
                _state().toast("El ítem está en uso: se desactivó en lugar de eliminarse.", "info")
            _state().notify("catalog")
            self._reload()
