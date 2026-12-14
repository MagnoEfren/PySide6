"""Diálogos reutilizables: base, formulario, confirmación, selección, tablas e ítems."""
from __future__ import annotations

from typing import Callable, Dict, List, Optional, Sequence

from PySide6.QtCore import QRectF, QTime, Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QDialog, QDoubleSpinBox, QGridLayout, QHBoxLayout,
                               QHeaderView, QLabel, QLineEdit, QListWidget, QListWidgetItem, QPlainTextEdit,
                               QTableWidget, QTableWidgetItem, QTimeEdit, QVBoxLayout, QWidget)

from components.controls import ComboField, DateField, FieldLabel, IconButton, PillButton, mark_invalid
from components.icons import paint_icon
from models.entities import CATALOG_KINDS, UNITS, LineItem
from services.base import ServiceError
from theme import Palette, font, qcolor, sp, spf


class BaseDialog(QDialog):
    """Diálogo con cabecera, cuerpo y pie de botones."""

    def __init__(self, parent, title: str, subtitle: str = "", width: int = 560, icon_name: str = ""):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setModal(True)
        self.setMinimumWidth(sp(width))
        root = QVBoxLayout(self)
        root.setContentsMargins(sp(24), sp(20), sp(24), sp(20))
        root.setSpacing(sp(14))
        head = QHBoxLayout()
        head.setSpacing(sp(12))
        if icon_name:
            head.addWidget(_IconBadge(icon_name))
        tv = QVBoxLayout()
        tv.setSpacing(0)
        t = QLabel(title)
        t.setFont(font(18, "semibold"))
        tv.addWidget(t)
        if subtitle:
            s = FieldLabel(subtitle, 12, "regular", Palette.MUTED)
            s.setWordWrap(True)
            tv.addWidget(s)
        head.addLayout(tv, 1)
        root.addLayout(head)
        self.body = QVBoxLayout()
        self.body.setSpacing(sp(10))
        root.addLayout(self.body, 1)
        self.error_label = QLabel("")
        self.error_label.setWordWrap(True)
        self.error_label.setStyleSheet(f"color: {Palette.DANGER}; background: #FFF1F1; border-radius: {sp(8)}px; padding: {sp(8)}px;")
        self.error_label.hide()
        root.addWidget(self.error_label)
        self.footer = QHBoxLayout()
        self.footer.setSpacing(sp(10))
        self.footer.addStretch(1)
        root.addLayout(self.footer)
        self.default_btn: Optional[PillButton] = None

    def keyPressEvent(self, e):
        # Enter activa el botón principal (salvo en textos multilínea)
        if e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and self.default_btn is not None \
                and not isinstance(self.focusWidget(), (QPlainTextEdit,)):
            self.default_btn.click()
            return
        super().keyPressEvent(e)

    def add_button(self, text: str, variant: str = "secondary", icon_name: str = "", slot: Optional[Callable] = None) -> PillButton:
        b = PillButton(text, icon_name, variant)
        if slot:
            b.clicked.connect(slot)
        self.footer.addWidget(b)
        return b

    def show_error(self, message: str):
        self.error_label.setText(message)
        self.error_label.show()

    def clear_error(self):
        self.error_label.hide()

    def paintEvent(self, _):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(Palette.SURFACE))


class _IconBadge(QWidget):
    def __init__(self, icon_name: str, color: str = Palette.PRIMARY):
        super().__init__()
        self.icon_name, self.color = icon_name, color
        self.setFixedSize(sp(44), sp(44))

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(qcolor(self.color, 0.12))
        p.drawRoundedRect(self.rect(), spf(12), spf(12))
        s = spf(22)
        paint_icon(p, self.icon_name, QRectF((self.width() - s) / 2, (self.height() - s) / 2, s, s), self.color, 1.9)


class FormDialog(BaseDialog):
    """Formulario declarativo en dos columnas.

    fields: dicts con key, label, type (text, multiline, combo, date, time, number, money, check),
    options [(texto, dato)], required, placeholder, span (1|2).
    on_save(values) puede lanzar ServiceError(field) para marcar el campo.
    """

    def __init__(self, parent, title: str, fields: List[Dict], values: Optional[Dict] = None,
                 on_save: Optional[Callable[[Dict], object]] = None, subtitle: str = "", icon_name: str = "",
                 save_text: str = "Guardar", width: int = 620):
        super().__init__(parent, title, subtitle, width, icon_name)
        self.fields = fields
        self.on_save = on_save
        self.result_value = None
        self.widgets: Dict[str, QWidget] = {}
        grid = QGridLayout()
        grid.setHorizontalSpacing(sp(14))
        grid.setVerticalSpacing(sp(6))
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        row, col = 0, 0
        values = values or {}
        for f in fields:
            span = f.get("span", 1)
            if span == 2 and col == 1:
                row += 2
                col = 0
            w = self._make(f, values.get(f["key"]))
            self.widgets[f["key"]] = w
            label = f["label"] + (" *" if f.get("required") else "")
            if f.get("type") == "check":
                grid.addWidget(w, row + 1, col, 1, span)
            else:
                grid.addWidget(FieldLabel(label), row, col, 1, span)
                grid.addWidget(w, row + 1, col, 1, span)
            col += span
            if col >= 2:
                col = 0
                row += 2
        self.body.addLayout(grid)
        self.body.addStretch(1)
        self.add_button("Cancelar", "secondary", slot=self.reject)
        self.save_btn = self.add_button(save_text, "primary", "check", self._save)
        self.default_btn = self.save_btn

    def _make(self, f: Dict, value) -> QWidget:
        t = f.get("type", "text")
        if t == "multiline":
            w = QPlainTextEdit()
            w.setPlainText(str(value or ""))
            w.setPlaceholderText(f.get("placeholder", ""))
            w.setFixedHeight(sp(f.get("height", 72)))
        elif t == "combo":
            w = ComboField(f.get("placeholder", ""))
            w.set_options(f.get("options", []), keep=False)
            if value is not None:
                w.set_value(value)
            if f.get("on_change"):
                w.currentIndexChanged.connect(lambda _=0, cb=f["on_change"]: cb(self))
        elif t == "date":
            w = DateField(f.get("placeholder", "Sin fecha"), allow_empty=not f.get("required"))
            if value:
                w.set_value(value)
        elif t == "time":
            w = QTimeEdit()
            w.setDisplayFormat("HH:mm")
            w.setTime(QTime.fromString(value or f.get("default", "09:00"), "HH:mm"))
        elif t in ("number", "money"):
            w = QDoubleSpinBox()
            w.setRange(f.get("min", 0), f.get("max", 10_000_000))
            w.setDecimals(2 if t == "money" else f.get("decimals", 0))
            w.setValue(float(value or f.get("default", 0)))
            w.setButtonSymbols(QDoubleSpinBox.ButtonSymbols.NoButtons)
        elif t == "check":
            w = QCheckBox(f["label"])
            w.setChecked(bool(int(value)) if value not in (None, "") else bool(f.get("default", False)))
        else:
            w = QLineEdit(str(value or ""))
            w.setPlaceholderText(f.get("placeholder", ""))
            if f.get("max_length"):
                w.setMaxLength(f["max_length"])
            if f.get("password"):
                w.setEchoMode(QLineEdit.EchoMode.Password)
        w.setAccessibleName(f["label"])
        if f.get("readonly"):
            w.setEnabled(False)
        return w

    def values(self) -> Dict:
        out = {}
        for f in self.fields:
            w = self.widgets[f["key"]]
            t = f.get("type", "text")
            if t == "multiline":
                out[f["key"]] = w.toPlainText()
            elif t == "combo":
                out[f["key"]] = w.value()
            elif t == "date":
                out[f["key"]] = w.value()
            elif t == "time":
                out[f["key"]] = w.time().toString("HH:mm")
            elif t in ("number", "money"):
                out[f["key"]] = w.value()
            elif t == "check":
                out[f["key"]] = 1 if w.isChecked() else 0
            else:
                out[f["key"]] = w.text()
        return out

    def _save(self):
        for w in self.widgets.values():
            mark_invalid(w, False)
        vals = self.values()
        for f in self.fields:
            v = vals[f["key"]]
            if f.get("required") and (v is None or (isinstance(v, str) and not v.strip())):
                mark_invalid(self.widgets[f["key"]], True)
                self.widgets[f["key"]].setFocus()
                self.show_error(f"El campo «{f['label']}» es obligatorio.")
                return
        try:
            self.result_value = self.on_save(vals) if self.on_save else vals
        except ServiceError as e:
            if e.field in self.widgets:
                mark_invalid(self.widgets[e.field], True)
                self.widgets[e.field].setFocus()
            self.show_error(str(e))
            return
        self.accept()


class ConfirmDialog(BaseDialog):
    def __init__(self, parent, title: str, text: str, confirm_text: str = "Eliminar", danger: bool = True):
        super().__init__(parent, title, "", 440, "alert" if danger else "check")
        lbl = QLabel(text)
        lbl.setWordWrap(True)
        lbl.setFont(font(13))
        lbl.setStyleSheet(f"color: {Palette.TEXT_2};")
        self.body.addWidget(lbl)
        self.add_button("Cancelar", "secondary", slot=self.reject)
        b = self.add_button(confirm_text, "danger" if danger else "primary", "trash" if danger else "check", self.accept)
        self.default_btn = b


def confirm(parent, title: str, text: str, confirm_text: str = "Eliminar", danger: bool = True) -> bool:
    return ConfirmDialog(parent, title, text, confirm_text, danger).exec() == QDialog.DialogCode.Accepted


class MessageDialog(BaseDialog):
    def __init__(self, parent, title: str, text: str, kind: str = "info"):
        super().__init__(parent, title, "", 440, {"error": "alert", "info": "check"}.get(kind, "check"))
        lbl = QLabel(text)
        lbl.setWordWrap(True)
        lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        lbl.setStyleSheet(f"color: {Palette.TEXT_2};")
        self.body.addWidget(lbl)
        self.add_button("Entendido", "primary", slot=self.accept)


def show_error(parent, text: str, title: str = "No se pudo completar"):
    MessageDialog(parent, title, text, "error").exec()


class ChecklistDialog(BaseDialog):
    """Selección múltiple: items (id, texto, subtítulo, marcado, habilitado)."""

    def __init__(self, parent, title: str, items: Sequence[tuple], subtitle: str = "", min_one: bool = False):
        super().__init__(parent, title, subtitle, 480, "list_check")
        self.min_one = min_one
        self.list = QListWidget()
        self.list.setMinimumHeight(sp(240))
        for it in items:
            iid, text, sub, checked = it[0], it[1], it[2], it[3]
            enabled = it[4] if len(it) > 4 else True
            li = QListWidgetItem(f"{text}\n{sub}" if sub else text)
            li.setData(Qt.ItemDataRole.UserRole, iid)
            flags = Qt.ItemFlag.ItemIsUserCheckable | (Qt.ItemFlag.ItemIsEnabled if enabled else Qt.ItemFlag.NoItemFlags)
            li.setFlags(flags)
            li.setCheckState(Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked)
            self.list.addItem(li)
        if not items:
            self.list.addItem(QListWidgetItem("No hay opciones disponibles."))
        self.body.addWidget(self.list)
        self.add_button("Cancelar", "secondary", slot=self.reject)
        self.add_button("Aplicar", "primary", "check", self._ok)

    def selected(self) -> List:
        out = []
        for i in range(self.list.count()):
            it = self.list.item(i)
            if it.data(Qt.ItemDataRole.UserRole) is not None and it.checkState() == Qt.CheckState.Checked:
                out.append(it.data(Qt.ItemDataRole.UserRole))
        return out

    def _ok(self):
        if self.min_one and not self.selected():
            self.show_error("Seleccione al menos una opción.")
            return
        self.accept()


class TableDialog(BaseDialog):
    """Tabla de solo lectura (historiales); doble clic opcional."""

    def __init__(self, parent, title: str, headers: List[str], rows: List[List[str]], subtitle: str = "",
                 on_open: Optional[Callable[[int], None]] = None, ids: Optional[List[int]] = None, width: int = 760):
        super().__init__(parent, title, subtitle, width, "history")
        table = QTableWidget(len(rows), len(headers))
        table.setHorizontalHeaderLabels(headers)
        table.verticalHeader().hide()
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        table.horizontalHeader().setStretchLastSection(True)
        for r, row in enumerate(rows):
            for c, val in enumerate(row):
                table.setItem(r, c, QTableWidgetItem(str(val)))
        table.setMinimumHeight(sp(300))
        if on_open and ids:
            table.cellDoubleClicked.connect(lambda r, _c: (self.accept(), on_open(ids[r])))
        self.body.addWidget(table)
        if not rows:
            self.body.addWidget(FieldLabel("Sin registros todavía.", 12, "regular", Palette.MUTED))
        self.add_button("Cerrar", "primary", slot=self.accept)


class LineItemsDialog(BaseDialog):
    """Edición de ítems (cotización o materiales) con cálculo automático de totales."""

    COLS = ["Tipo", "Descripción", "Und", "Cant.", "P. unit.", "Dsct. %", "Subtotal", ""]

    def __init__(self, parent, title: str, items: List[LineItem], catalog: List[Dict], currency: str,
                 tax_rate: Optional[float] = None, tax_name: str = "IGV",
                 on_save: Optional[Callable[[List[LineItem]], None]] = None, readonly: bool = False):
        super().__init__(parent, title, "Agregue ítems desde el catálogo o como líneas libres.", 900, "box")
        self.catalog = {c["id"]: c for c in catalog}
        self.currency = currency
        self.tax_rate = tax_rate
        self.tax_name = tax_name
        self.on_save = on_save
        self.readonly = readonly
        bar = QHBoxLayout()
        bar.setSpacing(sp(8))
        self.cat_combo = ComboField("Seleccionar del catálogo…")
        self.cat_combo.set_options([(f"{c['code']} · {c['name']} — {currency} {c['price']:,.2f}", c["id"]) for c in catalog
                                    if c["active"]])
        bar.addWidget(self.cat_combo, 1)
        add_cat = PillButton("Agregar", "plus", "soft")
        add_cat.clicked.connect(self._add_catalog)
        add_free = PillButton("Línea libre", "edit", "secondary")
        add_free.clicked.connect(lambda: self._add_row(LineItem("", 1, 0)))
        bar.addWidget(add_cat)
        bar.addWidget(add_free)
        if not readonly:
            self.body.addLayout(bar)
        self.table = QTableWidget(0, len(self.COLS))
        self.table.setHorizontalHeaderLabels(self.COLS)
        self.table.verticalHeader().hide()
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        hh.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.table.setMinimumHeight(sp(280))
        self.table.verticalHeader().setDefaultSectionSize(sp(40))
        self.body.addWidget(self.table)
        self.totals_label = QLabel("")
        self.totals_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.totals_label.setFont(font(13, "medium"))
        self.body.addWidget(self.totals_label)
        for it in items:
            self._add_row(it)
        self._recalc()
        self.add_button("Cancelar" if not readonly else "Cerrar", "secondary", slot=self.reject)
        if not readonly:
            self.add_button("Guardar ítems", "primary", "check", self._save)

    def _add_catalog(self):
        cid = self.cat_combo.value()
        if cid is None:
            self.show_error("Seleccione un ítem del catálogo.")
            return
        c = self.catalog[cid]
        self._add_row(LineItem(c["name"], 1, c["price"], 0, c["unit"], c["kind"], cid))
        self.clear_error()

    def _add_row(self, it: LineItem):
        r = self.table.rowCount()
        self.table.insertRow(r)
        kind = ComboField()
        kind.set_options([(k, k) for k in CATALOG_KINDS], keep=False)
        kind.set_value(it.kind)
        desc = QLineEdit(it.description)
        desc.setPlaceholderText("Descripción del ítem")
        desc.setProperty("catalog_id", it.catalog_id)
        unit = ComboField()
        unit.setEditable(True)
        unit.set_options([(u, u) for u in UNITS], keep=False)
        unit.setCurrentText(it.unit)
        qty = QDoubleSpinBox()
        qty.setRange(0, 1_000_000)
        qty.setDecimals(2)
        qty.setValue(it.quantity)
        price = QDoubleSpinBox()
        price.setRange(0, 100_000_000)
        price.setDecimals(2)
        price.setValue(it.unit_price)
        disc = QDoubleSpinBox()
        disc.setRange(0, 100)
        disc.setDecimals(1)
        disc.setValue(it.discount)
        for w in (qty, price, disc):
            w.setButtonSymbols(QDoubleSpinBox.ButtonSymbols.NoButtons)
            w.valueChanged.connect(self._recalc)
            w.setMinimumWidth(sp(80))
        sub = QTableWidgetItem("")
        sub.setFlags(Qt.ItemFlag.ItemIsEnabled)
        sub.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        rm = IconButton("trash", "Quitar ítem", "ghost", 32)
        rm.clicked.connect(lambda _=False, w=desc: self._remove(w))
        for c, w in enumerate((kind, desc, unit, qty, price, disc)):
            w.setEnabled(not self.readonly)
            self.table.setCellWidget(r, c, w)
        self.table.setItem(r, 6, sub)
        if not self.readonly:
            self.table.setCellWidget(r, 7, rm)
        self._recalc()

    def _remove(self, desc_widget):
        for r in range(self.table.rowCount()):
            if self.table.cellWidget(r, 1) is desc_widget:
                self.table.removeRow(r)
                break
        self._recalc()

    def items(self) -> List[LineItem]:
        out = []
        for r in range(self.table.rowCount()):
            g = self.table.cellWidget
            out.append(LineItem(description=g(r, 1).text(), quantity=g(r, 3).value(), unit_price=g(r, 4).value(),
                                discount=g(r, 5).value(), unit=g(r, 2).currentText() or "und", kind=g(r, 0).value(),
                                catalog_id=g(r, 1).property("catalog_id")))
        return out

    def _recalc(self, *_):
        items = self.items()
        for r, it in enumerate(items):
            cell = self.table.item(r, 6)
            if cell:
                cell.setText(f"{self.currency} {it.subtotal:,.2f}")
        subtotal = sum(i.subtotal for i in items)
        text = f"Subtotal: <b>{self.currency} {subtotal:,.2f}</b>"
        if self.tax_rate is not None:
            tax = subtotal * self.tax_rate / 100
            text += (f" &nbsp;&nbsp; {self.tax_name} ({self.tax_rate:g}%): <b>{self.currency} {tax:,.2f}</b>"
                     f" &nbsp;&nbsp; Total: <b style='color:{Palette.PRIMARY};'>{self.currency} {subtotal + tax:,.2f}</b>")
        self.totals_label.setText(text)

    def _save(self):
        try:
            if self.on_save:
                self.on_save(self.items())
        except ServiceError as e:
            self.show_error(str(e))
            return
        self.accept()
