"""Lista de registros para el panel oscuro (avatar, título, estado y valor)."""
from __future__ import annotations

from typing import List, Optional

from PySide6.QtCore import QModelIndex, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import (QAbstractItemView, QListWidget, QListWidgetItem, QStyle, QStyledItemDelegate,
                               QStyleOptionViewItem)

from models.entities import ListRow
from theme import Palette, font, qcolor, sp, spf

ROLE = Qt.ItemDataRole.UserRole + 1


class _RowDelegate(QStyledItemDelegate):
    def sizeHint(self, option, index) -> QSize:
        return QSize(option.rect.width(), sp(58))

    def paint(self, p: QPainter, option: QStyleOptionViewItem, index: QModelIndex):
        row: ListRow = index.data(ROLE)
        if row is None:
            return
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(option.rect).adjusted(spf(2), spf(3), -spf(4), -spf(3))
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        hovered = bool(option.state & QStyle.StateFlag.State_MouseOver)
        if selected:
            g = QLinearGradient(r.topLeft(), r.topRight())
            g.setColorAt(0, QColor(Palette.PRIMARY))
            g.setColorAt(1, QColor(Palette.PRIMARY_LIGHT))
            p.setBrush(g)
            p.setPen(Qt.PenStyle.NoPen)
            p.drawRoundedRect(r, spf(14), spf(14))
        elif hovered:
            p.setBrush(qcolor("#FFFFFF", 0.05))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawRoundedRect(r, spf(14), spf(14))
        # Avatar con iniciales
        ar = spf(17)
        c = QPointF(r.x() + spf(12) + ar, r.center().y())
        p.setBrush(QColor(row.avatar_color))
        p.setPen(QPen(qcolor("#FFFFFF", 0.9), spf(1.5)))
        p.drawEllipse(c, ar, ar)
        p.setPen(QColor("#FFFFFF"))
        p.setFont(font(11, "semibold"))
        p.drawText(QRectF(c.x() - ar, c.y() - ar, 2 * ar, 2 * ar), Qt.AlignmentFlag.AlignCenter, row.initials)
        # Valor a la derecha
        right = r.right() - spf(12)
        if row.value:
            p.setFont(font(13, "semibold"))
            fm = QFontMetricsF(p.font())
            vw = fm.horizontalAdvance(row.value)
            p.setPen(QColor("#FFFFFF"))
            p.drawText(QRectF(right - vw, r.y(), vw + 1, r.height()), Qt.AlignmentFlag.AlignVCenter, row.value)
            right -= vw + spf(12)
        # Etiqueta de estado
        if row.badge:
            p.setFont(font(10.5, "medium"))
            fm = QFontMetricsF(p.font())
            bw = fm.horizontalAdvance(row.badge) + spf(22)
            br = QRectF(right - bw, r.center().y() - spf(11), bw, spf(22))
            if selected:
                p.setBrush(QColor("#FFFFFF"))
                p.setPen(Qt.PenStyle.NoPen)
                p.drawRoundedRect(br, br.height() / 2, br.height() / 2)
                p.setPen(QColor(Palette.TEXT))
            else:
                p.setBrush(qcolor(row.badge_color, 0.18))
                p.setPen(Qt.PenStyle.NoPen)
                p.drawRoundedRect(br, br.height() / 2, br.height() / 2)
                p.setPen(QColor(row.badge_color).lighter(135))
            p.drawText(br, Qt.AlignmentFlag.AlignCenter, row.badge)
            right = br.left() - spf(10)
        # Título y subtítulo
        tx = c.x() + ar + spf(12)
        tw = max(spf(20), right - tx)
        p.setFont(font(12.5, "semibold"))
        fm = QFontMetricsF(p.font())
        p.setPen(QColor("#FFFFFF"))
        title = fm.elidedText(row.title, Qt.TextElideMode.ElideRight, tw)
        p.drawText(QRectF(tx, r.y() + spf(9), tw, r.height() / 2 - spf(7)), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, title)
        p.setFont(font(11))
        fm = QFontMetricsF(p.font())
        p.setPen(qcolor("#FFFFFF", 0.85) if selected else QColor(Palette.ON_DARK_MUTED))
        sub = fm.elidedText(row.subtitle, Qt.TextElideMode.ElideRight, tw)
        p.drawText(QRectF(tx, r.center().y() + spf(1), tw, r.height() / 2 - spf(9)), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, sub)
        p.restore()


class RecordList(QListWidget):
    """Lista oscura de registros; emite el id seleccionado."""

    selected_id = Signal(int)

    def __init__(self, empty_text: str = "No hay registros para mostrar.", parent=None):
        super().__init__(parent)
        self.empty_text = empty_text
        self.setItemDelegate(_RowDelegate(self))
        self.setMouseTracking(True)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setStyleSheet("QListWidget { background: transparent; border: none; padding: 0; }"
                           "QListWidget::item { padding: 0; border: none; background: transparent; }"
                           "QListWidget::item:selected { background: transparent; }")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setUniformItemSizes(True)
        self.currentItemChanged.connect(self._on_current)
        self._rows: List[ListRow] = []

    def set_rows(self, rows: List[ListRow], select_id: Optional[int] = None):
        """Carga filas y conserva la selección si sigue existiendo."""
        self.blockSignals(True)
        self.clear()
        self._rows = rows
        target = None
        for row in rows:
            it = QListWidgetItem()
            it.setData(ROLE, row)
            it.setData(Qt.ItemDataRole.AccessibleTextRole, f"{row.title} {row.badge}")
            it.setToolTip(f"{row.title}\n{row.subtitle}")
            self.addItem(it)
            if select_id is not None and row.id == select_id:
                target = it
        if target is None and self.count():
            target = self.item(0)
        if target is not None:
            self.setCurrentItem(target)
            self.scrollToItem(target)
        self.blockSignals(False)
        self.viewport().update()
        cur = self.current_id()
        self.selected_id.emit(cur if cur is not None else 0)

    def current_id(self) -> Optional[int]:
        it = self.currentItem()
        return it.data(ROLE).id if it is not None else None

    def select_id(self, record_id: int) -> bool:
        for i in range(self.count()):
            if self.item(i).data(ROLE).id == record_id:
                self.setCurrentRow(i)
                self.scrollToItem(self.item(i))
                return True
        return False

    def _on_current(self, cur, _prev):
        self.selected_id.emit(cur.data(ROLE).id if cur is not None else 0)

    def paintEvent(self, e):
        super().paintEvent(e)
        if self.count() == 0:
            p = QPainter(self.viewport())
            p.setPen(QColor(Palette.ON_DARK_MUTED))
            p.setFont(font(12))
            p.drawText(QRectF(self.viewport().rect()).adjusted(spf(16), 0, -spf(16), 0),
                       Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap, self.empty_text)
