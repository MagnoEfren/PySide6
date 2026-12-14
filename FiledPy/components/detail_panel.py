"""Panel de detalle violeta: cabecera, mosaicos de acción, totales y acciones."""
from __future__ import annotations

from typing import Callable, Dict, List, Optional

from PySide6.QtCore import QPoint, QRectF, Qt
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPen
from PySide6.QtWidgets import (QAbstractButton, QHBoxLayout, QLabel, QMenu, QSizePolicy, QStackedLayout,
                               QVBoxLayout, QWidget)

from components.cards import DetailCard
from components.controls import Avatar, Badge, ElidedLabel, IconButton, PillButton, _Hover
from components.icons import paint_icon
from theme import Palette, font, qcolor, sp, spf


class GlassTile(_Hover, QAbstractButton):
    """Mosaico translúcido con valor, etiqueta e icono (abre una acción)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._init_hover()
        self.value_text = ""
        self.label_text = ""
        self.icon_name = "arrow_up_right"
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setMinimumHeight(sp(84))
        self.setMaximumHeight(sp(150))

    def set_data(self, value: str, label: str, icon_name: str = "arrow_up_right", tooltip: str = ""):
        self.value_text, self.label_text, self.icon_name = value, label, icon_name
        self.setToolTip(tooltip or label)
        self.setAccessibleName(label)
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        p.setBrush(qcolor("#FFFFFF", 0.14 + 0.08 * self._hover))
        p.setPen(QPen(qcolor("#FFFFFF", 0.28), 1))
        p.drawRoundedRect(r, spf(14), spf(14))
        isz = spf(16)
        if self.value_text:
            paint_icon(p, self.icon_name, QRectF(r.right() - isz - spf(12), r.top() + spf(12), isz, isz), "#FFFFFF", 1.9)
        p.setPen(QColor("#FFFFFF"))
        p.setFont(font(17, "semibold"))
        fm = QFontMetricsF(p.font())
        val = fm.elidedText(self.value_text, Qt.TextElideMode.ElideRight, r.width() - spf(40))
        p.drawText(QRectF(r.x() + spf(14), r.y() + spf(10), r.width() - spf(40), r.height() * 0.5),
                   Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, val)
        p.setFont(font(11))
        fm = QFontMetricsF(p.font())
        p.setPen(qcolor("#FFFFFF", 0.82))
        lab = fm.elidedText(self.label_text, Qt.TextElideMode.ElideRight, r.width() - spf(24))
        p.drawText(QRectF(r.x() + spf(14), r.bottom() - spf(32), r.width() - spf(20), spf(24)),
                   Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, lab)


class AddTile(_Hover, QAbstractButton):
    """Mosaico punteado para la acción de agregar."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._init_hover()
        self.label_text = "Agregar"
        self.icon_name = "plus"
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setMinimumHeight(sp(84))
        self.setMaximumHeight(sp(150))

    def set_data(self, label: str, icon_name: str = "plus"):
        self.label_text, self.icon_name = label, icon_name
        self.setAccessibleName(label)
        self.setToolTip(label)
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        pen = QPen(qcolor("#FFFFFF", 0.55 + 0.3 * self._hover), spf(1.3), Qt.PenStyle.DashLine)
        p.setPen(pen)
        p.setBrush(qcolor("#FFFFFF", 0.06 * self._hover))
        p.drawRoundedRect(r, spf(14), spf(14))
        isz = spf(20)
        cy = r.center().y() - spf(9)
        paint_icon(p, self.icon_name, QRectF(r.center().x() - isz / 2, cy - isz / 2, isz, isz), "#FFFFFF", 2.0)
        p.setPen(QColor("#FFFFFF"))
        p.setFont(font(11, "medium"))
        fm = QFontMetricsF(p.font())
        p.drawText(QRectF(r.x() + spf(6), cy + isz / 2 + spf(4), r.width() - spf(12), spf(20)), Qt.AlignmentFlag.AlignCenter,
                   fm.elidedText(self.label_text, Qt.TextElideMode.ElideRight, r.width() - spf(12)))


def _caption(text: str = "") -> ElidedLabel:
    return ElidedLabel(text, 11, "regular", "rgba")


class _Divider(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(sp(1))

    def paintEvent(self, _):
        p = QPainter(self)
        p.fillRect(self.rect(), qcolor("#FFFFFF", 0.18))


class DetailPanel(DetailCard):
    """Contenido configurable por cada módulo mediante set_data(spec)."""

    def __init__(self, empty_text: str = "Selecciona un registro para ver su detalle.", parent=None):
        super().__init__(parent)
        self._actions: Dict[str, Callable] = {}
        self._menus: Dict[str, List] = {}
        stack = QStackedLayout(self)
        self.stack = stack
        # Vista vacía
        empty = QWidget()
        el = QVBoxLayout(empty)
        el.addStretch(1)
        self.empty_label = QLabel(empty_text)
        self.empty_label.setFont(font(13, "medium"))
        self.empty_label.setStyleSheet("color: rgba(255,255,255,0.85);")
        self.empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter | Qt.AlignmentFlag.AlignVCenter)
        self.empty_label.setWordWrap(True)
        self.empty_action = PillButton("Crear", "plus", "white")
        self.empty_action.clicked.connect(lambda: self._run("empty"))
        el.addWidget(self.empty_label)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(self.empty_action)
        row.addStretch(1)
        el.addSpacing(sp(10))
        el.addLayout(row)
        el.addStretch(1)
        stack.addWidget(empty)
        # Vista de contenido
        content = QWidget()
        lay = QVBoxLayout(content)
        lay.setContentsMargins(sp(20), sp(16), sp(20), sp(16))
        lay.setSpacing(0)
        head = QHBoxLayout()
        head.setSpacing(sp(16))
        c1 = QVBoxLayout()
        c1.setSpacing(sp(2))
        self.caption = _caption()
        c1.addWidget(self.caption)
        tl = QHBoxLayout()
        tl.setSpacing(sp(10))
        self.title_label = ElidedLabel("", 22, "semibold")
        self.title_label.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        self.badge = Badge("", "#FFFFFF", "glass")
        tl.addWidget(self.title_label, 1)
        tl.addWidget(self.badge)
        tl.addStretch(0)
        c1.addLayout(tl)
        self.subtitle = _caption()
        c1.addWidget(self.subtitle)
        head.addLayout(c1, 40)
        c2 = QVBoxLayout()
        c2.setSpacing(sp(2))
        self.col2_caption = _caption()
        self.col2_value = ElidedLabel("", 14, "semibold")
        self.col2_sub = _caption()
        for w in (self.col2_caption, self.col2_value, self.col2_sub):
            c2.addWidget(w)
        head.addLayout(c2, 30)
        c3 = QVBoxLayout()
        c3.setSpacing(sp(2))
        self.col3_caption = _caption()
        c3.addWidget(self.col3_caption)
        pr = QHBoxLayout()
        pr.setSpacing(sp(8))
        self.col3_avatar = Avatar("", Palette.PRIMARY, 34)
        pv = QVBoxLayout()
        pv.setSpacing(0)
        self.col3_value = ElidedLabel("", 13, "semibold")
        self.col3_sub = _caption()
        pv.addWidget(self.col3_value)
        pv.addWidget(self.col3_sub)
        pr.addWidget(self.col3_avatar)
        pr.addLayout(pv, 1)
        c3.addLayout(pr)
        head.addLayout(c3, 30)
        lay.addLayout(head)
        lay.addStretch(1)
        tiles = QHBoxLayout()
        tiles.setSpacing(sp(12))
        self.tiles: List[GlassTile] = []
        for i in range(3):
            t = GlassTile()
            t.clicked.connect(lambda _=False, k=f"tile{i}": self._run(k))
            self.tiles.append(t)
            tiles.addWidget(t, 1)
        self.add_tile = AddTile()
        self.add_tile.clicked.connect(lambda: self._run("add"))
        tiles.addWidget(self.add_tile, 1)
        lay.addLayout(tiles, 6)
        lay.addStretch(1)
        lay.addWidget(_Divider())
        lay.addStretch(1)
        foot = QHBoxLayout()
        foot.setSpacing(sp(14))
        self.stats = []
        for _ in range(3):
            v = QVBoxLayout()
            v.setSpacing(0)
            cap = _caption()
            val = ElidedLabel("", 15, "semibold")
            v.addWidget(cap)
            v.addWidget(val)
            foot.addLayout(v, 1)
            self.stats.append((cap, val))
        self.icon_row = QHBoxLayout()
        self.icon_row.setSpacing(sp(8))
        foot.addLayout(self.icon_row)
        self.primary_btn = PillButton("", "", "white", 40)
        self.primary_btn.clicked.connect(lambda: self._run("primary"))
        foot.addWidget(self.primary_btn)
        lay.addLayout(foot)
        stack.addWidget(content)
        self._icon_buttons: List[IconButton] = []

    # --- API ---
    def show_empty(self, text: str, action: Optional[tuple] = None):
        self.empty_label.setText(text)
        if action:
            self.empty_action.setText(action[0])
            self.empty_action.updateGeometry()
            self._actions["empty"] = action[1]
            self.empty_action.show()
        else:
            self.empty_action.hide()
        self.stack.setCurrentIndex(0)

    def set_data(self, spec: Dict):
        self._actions = {}
        self._menus = {}
        self.caption.setText(spec.get("caption", ""))
        self.title_label.setText(spec.get("title", ""))
        badge = spec.get("badge")
        self.badge.set(badge[0], badge[1]) if badge else self.badge.set("", "#FFFFFF")
        self.badge.setVisible(bool(badge))
        self.subtitle.setText(spec.get("subtitle", ""))
        cap, val, sub = (list(spec.get("col2", ("", "", ""))) + ["", "", ""])[:3]
        self.col2_caption.setText(cap)
        self.col2_value.setText(val)
        self.col2_sub.setText(sub)
        c3 = list(spec.get("col3", ("", "", "", "", Palette.PRIMARY))) + ["", "", "", "", Palette.PRIMARY]
        self.col3_caption.setText(c3[0])
        self.col3_value.setText(c3[1])
        self.col3_sub.setText(c3[2])
        self.col3_avatar.set(c3[3] or "—", c3[4] or Palette.PRIMARY)
        for i, t in enumerate(self.tiles):
            data = spec.get("tiles", [])[i] if i < len(spec.get("tiles", [])) else None
            if data:
                t.set_data(data["value"], data["label"], data.get("icon", "arrow_up_right"), data.get("tooltip", ""))
                self._actions[f"tile{i}"] = data.get("action")
                t.setEnabled(data.get("action") is not None)
            else:
                t.set_data("", "")
                t.setEnabled(False)
        add = spec.get("add")
        if add:
            self.add_tile.set_data(add[0], add[2] if len(add) > 2 else "plus")
            self._actions["add"] = add[1]
            self.add_tile.setEnabled(add[1] is not None)
        else:
            self.add_tile.set_data("", "plus")
            self.add_tile.setEnabled(False)
        for i, (cap_l, val_l) in enumerate(self.stats):
            data = spec.get("footer", [])[i] if i < len(spec.get("footer", [])) else ("", "")
            cap_l.setText(data[0])
            val_l.setText(data[1])
        for b in self._icon_buttons:
            b.deleteLater()
        self._icon_buttons = []
        for k, item in enumerate(spec.get("icons", [])):
            icon_name, tip, cb = item[0], item[1], item[2]
            enabled = item[3] if len(item) > 3 else True
            btn = IconButton(icon_name, tip, "glass", 38)
            btn.setEnabled(enabled)
            key = f"icon{k}"
            if isinstance(cb, list):
                self._menus[key] = cb
                btn.clicked.connect(lambda _=False, kk=key, b=btn: self._popup(kk, b))
            else:
                self._actions[key] = cb
                btn.clicked.connect(lambda _=False, kk=key: self._run(kk))
            self.icon_row.addWidget(btn)
            self._icon_buttons.append(btn)
        primary = spec.get("primary")
        if primary:
            self.primary_btn.setText(primary[0])
            self.primary_btn.icon_name = primary[2] if len(primary) > 2 else ""
            self.primary_btn.updateGeometry()
            self.primary_btn.setFixedSize(self.primary_btn.sizeHint())
            if isinstance(primary[1], list):
                self._menus["primary"] = primary[1]
            else:
                self._actions["primary"] = primary[1]
            self.primary_btn.setEnabled(primary[1] is not None and primary[1] != [])
            self.primary_btn.show()
        else:
            self.primary_btn.hide()
        self.stack.setCurrentIndex(1)

    def _run(self, key: str):
        if key in self._menus:
            self._popup(key, self.primary_btn if key == "primary" else self)
            return
        cb = self._actions.get(key)
        if cb:
            cb()

    def _popup(self, key: str, anchor: QWidget):
        menu = QMenu(self)
        for item in self._menus.get(key, []):
            if item is None:
                menu.addSeparator()
                continue
            label, cb = item[0], item[1]
            enabled = item[2] if len(item) > 2 else True
            act = menu.addAction(label)
            act.setEnabled(enabled and cb is not None)
            if cb:
                act.triggered.connect(cb)
        menu.exec(anchor.mapToGlobal(QPoint(0, anchor.height() + sp(4))))
