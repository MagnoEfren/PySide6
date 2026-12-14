"""Controles reutilizables pintados a mano: botones, navegación, pestañas, badges y campos."""
from __future__ import annotations

from typing import List, Sequence, Tuple

from PySide6.QtCore import (QDate, QEasingCurve, QPointF, QPropertyAnimation, QRectF, QSize, Qt, QTimer,
                            QVariantAnimation, Property, Signal)
from PySide6.QtGui import QColor, QFontMetricsF, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import (QAbstractButton, QComboBox, QDateEdit, QLabel, QLineEdit, QSizePolicy, QWidget)

import theme
from components.icons import make_icon, paint_icon
from theme import Anim, Palette, font, qcolor, sp, spf


class _Hover:
    """Mezcla: nivel de hover animado (0..1)."""

    def _init_hover(self):
        self._hover = 0.0
        self._hover_anim = QVariantAnimation(self)
        self._hover_anim.setDuration(Anim.FAST)
        self._hover_anim.valueChanged.connect(self._set_hover)

    def _set_hover(self, v):
        self._hover = float(v)
        self.update()

    def _animate_hover(self, target: float):
        self._hover_anim.stop()
        self._hover_anim.setStartValue(self._hover)
        self._hover_anim.setEndValue(target)
        self._hover_anim.start()

    def enterEvent(self, e):
        self._animate_hover(1.0)
        super().enterEvent(e)

    def leaveEvent(self, e):
        self._animate_hover(0.0)
        super().leaveEvent(e)


def _mix(a: str, b: str, t: float) -> QColor:
    ca, cb = QColor(a), QColor(b)
    return QColor(round(ca.red() + (cb.red() - ca.red()) * t), round(ca.green() + (cb.green() - ca.green()) * t),
                  round(ca.blue() + (cb.blue() - ca.blue()) * t))


class PillButton(_Hover, QAbstractButton):
    """Botón redondeado con texto e icono opcional."""

    STYLES = {
        "primary": (Palette.PRIMARY, Palette.PRIMARY_HOVER, "#FFFFFF", None),
        "secondary": ("#FFFFFF", Palette.SURFACE_2, Palette.TEXT, Palette.BORDER),
        "white": ("#FFFFFF", "#F1EFFF", Palette.TEXT, None),
        "dark": (Palette.DARK, Palette.DARK_3, "#FFFFFF", None),
        "danger": ("#FFFFFF", "#FFF1F1", Palette.DANGER, "#F6C9CB"),
        "soft": (Palette.PRIMARY_SOFT, "#E0DDFD", Palette.PRIMARY, None),
    }

    def __init__(self, text: str, icon_name: str = "", variant: str = "primary", height: int = 38, parent=None):
        super().__init__(parent)
        self._init_hover()
        self.setText(text)
        self.icon_name = icon_name
        self.variant = variant
        self._base_h = height
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

    def sizeHint(self) -> QSize:
        fm = QFontMetricsF(font(13, "medium"))
        w = fm.horizontalAdvance(self.text()) + sp(36) + (sp(24) if self.icon_name else 0)
        return QSize(int(w), sp(self._base_h))

    def minimumSizeHint(self) -> QSize:
        return self.sizeHint()

    def paintEvent(self, _):
        bg, hover_bg, fg, border = self.STYLES.get(self.variant, self.STYLES["primary"])
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        rad = r.height() / 2
        color = _mix(bg, hover_bg, self._hover)
        if not self.isEnabled():
            color.setAlphaF(0.45)
        p.setBrush(color)
        p.setPen(QPen(QColor(border), 1) if border else Qt.PenStyle.NoPen)
        p.drawRoundedRect(r, rad, rad)
        if self.hasFocus() and self.variant != "white":
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(qcolor(Palette.PRIMARY, 0.35), spf(2)))
            p.drawRoundedRect(r.adjusted(1, 1, -1, -1), rad, rad)
        fgc = QColor(fg)
        if not self.isEnabled():
            fgc.setAlphaF(0.6)
        p.setFont(font(13, "medium"))
        fm = QFontMetricsF(p.font())
        tw = fm.horizontalAdvance(self.text())
        iw = spf(18) if self.icon_name else 0
        gap = spf(8) if self.icon_name else 0
        x = (r.width() - tw - iw - gap) / 2
        if self.icon_name:
            paint_icon(p, self.icon_name, QRectF(x, (r.height() - iw) / 2, iw, iw), fgc, 2.0)
        p.setPen(fgc)
        p.drawText(QRectF(x + iw + gap, 0, tw + 2, r.height()), Qt.AlignmentFlag.AlignVCenter, self.text())


class IconButton(_Hover, QAbstractButton):
    """Botón de icono circular o redondeado con insignia opcional."""

    def __init__(self, icon_name: str, tooltip: str = "", variant: str = "light", size: int = 36,
                 shape: str = "circle", parent=None):
        super().__init__(parent)
        self._init_hover()
        self.icon_name = icon_name
        self.variant = variant
        self.shape = shape
        self._base = size
        self.badge_count = 0
        self.setToolTip(tooltip)
        self.setAccessibleName(tooltip or icon_name)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(sp(size), sp(size))

    def set_badge(self, n: int):
        self.badge_count = n
        self.update()

    def set_icon_name(self, name: str):
        self.icon_name = name
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        rad = r.height() / 2 if self.shape == "circle" else spf(10)
        v = self.variant
        if v == "light":
            p.setBrush(_mix("#FFFFFF", Palette.SURFACE_2, self._hover))
            p.setPen(QPen(QColor(Palette.BORDER), 1))
            fg = Palette.TEXT
        elif v == "dark":
            p.setBrush(qcolor("#FFFFFF", 0.06 + 0.08 * self._hover))
            p.setPen(QPen(qcolor("#FFFFFF", 0.12), 1))
            fg = "#FFFFFF"
        elif v == "glass":
            p.setBrush(qcolor("#FFFFFF", 0.16 + 0.12 * self._hover))
            p.setPen(QPen(qcolor("#FFFFFF", 0.35), 1))
            fg = "#FFFFFF"
        elif v == "primary":
            p.setBrush(_mix(Palette.PRIMARY, Palette.PRIMARY_HOVER, self._hover))
            p.setPen(Qt.PenStyle.NoPen)
            fg = "#FFFFFF"
        else:  # ghost
            p.setBrush(qcolor(Palette.PRIMARY, 0.08 * self._hover))
            p.setPen(Qt.PenStyle.NoPen)
            fg = Palette.TEXT_2
        if not self.isEnabled():
            p.setOpacity(0.4)
        p.drawRoundedRect(r, rad, rad)
        s = r.width() * 0.48
        paint_icon(p, self.icon_name, QRectF(r.center().x() - s / 2, r.center().y() - s / 2, s, s), fg, 1.8)
        if self.badge_count:
            br = spf(7.5)
            c = QPointF(r.right() - br * 0.6, r.top() + br * 0.6)
            p.setBrush(QColor(Palette.DANGER))
            p.setPen(QPen(QColor("#FFFFFF"), spf(1.5)))
            p.drawEllipse(c, br, br)
            p.setPen(QColor("#FFFFFF"))
            p.setFont(font(9, "semibold"))
            p.drawText(QRectF(c.x() - br, c.y() - br, 2 * br, 2 * br), Qt.AlignmentFlag.AlignCenter,
                       "9+" if self.badge_count > 9 else str(self.badge_count))


class NavPill(QWidget):
    """Navegación principal: píldora oscura con indicador animado."""

    changed = Signal(str)

    def __init__(self, items: Sequence[Tuple[str, str, str]], parent=None):
        super().__init__(parent)
        self.entries = list(items)
        self.current = self.entries[0][0]
        self._hover_idx = -1
        self._ind_x = 0.0
        self._ind_w = 0.0
        self._anim = QPropertyAnimation(self, b"indicator_x", self)
        self._anim.setDuration(Anim.NORMAL)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim_w = QPropertyAnimation(self, b"indicator_w", self)
        self._anim_w.setDuration(Anim.NORMAL)
        self._anim_w.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(sp(42))
        self.setFixedWidth(int(self._layout()[-1].right() + spf(5)))
        self._snap()

    def _get_x(self):
        return self._ind_x

    def _set_x(self, v):
        self._ind_x = v
        self.update()

    def _get_w(self):
        return self._ind_w

    def _set_w(self, v):
        self._ind_w = v
        self.update()

    indicator_x = Property(float, _get_x, _set_x)
    indicator_w = Property(float, _get_w, _set_w)

    def _item_width(self, i: int) -> float:
        # Solo el elemento activo muestra icono: el ancho total se mantiene constante
        fm = QFontMetricsF(font(12.5, "medium"))
        icon_w = spf(21) if self.entries[i][0] == self.current else 0
        return fm.horizontalAdvance(self.entries[i][1]) + spf(26) + icon_w

    def _layout(self) -> List[QRectF]:
        x = spf(5)
        rects = []
        for i in range(len(self.entries)):
            w = self._item_width(i)
            rects.append(QRectF(x, spf(5), w, self.height() - spf(10) if self.height() else spf(32)))
            x += w
        return rects

    def _snap(self):
        idx = [k for k, _, _ in self.entries].index(self.current)
        r = self._layout()[idx]
        self._ind_x, self._ind_w = r.x(), r.width()

    def set_current(self, key: str, animate: bool = True):
        if key not in [k for k, _, _ in self.entries]:
            self.current = key
            self.update()
            return
        self.current = key
        r = self._layout()[[k for k, _, _ in self.entries].index(key)]
        if animate and self.isVisible():
            for anim, start, end in ((self._anim, self._ind_x, r.x()), (self._anim_w, self._ind_w, r.width())):
                anim.stop()
                anim.setStartValue(start)
                anim.setEndValue(end)
                anim.start()
        else:
            self._ind_x, self._ind_w = r.x(), r.width()
        self.update()

    def mouseMoveEvent(self, e):
        idx = next((i for i, r in enumerate(self._layout()) if r.contains(e.position())), -1)
        if idx != self._hover_idx:
            self._hover_idx = idx
            self.update()

    def leaveEvent(self, e):
        self._hover_idx = -1
        self.update()

    def mousePressEvent(self, e):
        for i, r in enumerate(self._layout()):
            if r.contains(e.position()):
                key = self.entries[i][0]
                if key != self.current:
                    self.set_current(key)
                    self.changed.emit(key)
                return

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect())
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(Palette.DARK))
        p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
        rects = self._layout()
        keys = [k for k, _, _ in self.entries]
        if self.current in keys:
            ir = QRectF(self._ind_x, spf(5), self._ind_w, r.height() - spf(10))
            g = QLinearGradient(ir.topLeft(), ir.bottomRight())
            g.setColorAt(0, QColor(Palette.PRIMARY_LIGHT))
            g.setColorAt(1, QColor(Palette.PRIMARY))
            p.setBrush(g)
            p.drawRoundedRect(ir, ir.height() / 2, ir.height() / 2)
        p.setFont(font(12.5, "medium"))
        for i, (key, label, icon_name) in enumerate(self.entries):
            rr = rects[i]
            active = key == self.current
            color = QColor("#FFFFFF") if active else (QColor("#FFFFFF") if i == self._hover_idx else QColor(Palette.ON_DARK_MUTED))
            isz = spf(15) if active else 0
            gap = spf(6) if active else 0
            fm = QFontMetricsF(p.font())
            tw = fm.horizontalAdvance(label)
            x = rr.x() + (rr.width() - tw - isz - gap) / 2
            if active:
                paint_icon(p, icon_name, QRectF(x, rr.center().y() - isz / 2, isz, isz), color, 1.9)
            p.setPen(color)
            p.drawText(QRectF(x + isz + gap, rr.y(), tw + 2, rr.height()), Qt.AlignmentFlag.AlignVCenter, label)


class SegmentedTabs(QWidget):
    """Pestañas tipo píldora con contador (van en la muesca del panel oscuro)."""

    changed = Signal(str)

    def __init__(self, items: Sequence[Tuple[str, str]], parent=None):
        super().__init__(parent)
        self.entries = list(items)
        self.counts = {}
        self.current = self.entries[0][0] if self.entries else ""
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(sp(36))
        self._recalc()

    def set_counts(self, counts: dict):
        self.counts = dict(counts)
        self._recalc()
        self.update()

    def set_current(self, key: str):
        self.current = key
        self.update()

    def _widths(self) -> List[float]:
        fm = QFontMetricsF(font(12, "medium"))
        out = []
        for key, label in self.entries:
            w = fm.horizontalAdvance(label) + spf(30)
            if self.counts.get(key) is not None:
                w += spf(26)
            out.append(w)
        return out

    def _recalc(self):
        self.setFixedWidth(int(sum(self._widths()) + spf(8)))

    def _rects(self) -> List[QRectF]:
        x = spf(4)
        out = []
        for w in self._widths():
            out.append(QRectF(x, spf(3), w, self.height() - spf(6)))
            x += w
        return out

    def mousePressEvent(self, e):
        for (key, _), r in zip(self.entries, self._rects()):
            if r.contains(e.position()) and key != self.current:
                self.current = key
                self.update()
                self.changed.emit(key)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setFont(font(12, "medium"))
        for (key, label), r in zip(self.entries, self._rects()):
            active = key == self.current
            if active:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(Palette.PRIMARY))
                p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
            count = self.counts.get(key)
            tx = r.x() + spf(15)
            p.setPen(QColor("#FFFFFF") if active else QColor(Palette.TEXT))
            fm = QFontMetricsF(p.font())
            p.drawText(QRectF(tx, r.y(), fm.horizontalAdvance(label) + 2, r.height()), Qt.AlignmentFlag.AlignVCenter, label)
            if count is not None:
                cr = spf(10)
                c = QPointF(r.right() - spf(15) - cr + spf(4), r.center().y())
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor("#FFFFFF") if active else QColor(Palette.SURFACE_2))
                p.drawEllipse(c, cr, cr)
                p.setPen(QColor(Palette.PRIMARY) if active else QColor(Palette.TEXT_2))
                p.setFont(font(10, "semibold"))
                p.drawText(QRectF(c.x() - cr, c.y() - cr, 2 * cr, 2 * cr), Qt.AlignmentFlag.AlignCenter,
                           "99+" if count > 99 else str(count))
                p.setFont(font(12, "medium"))


class Badge(QWidget):
    """Etiqueta de estado con color."""

    def __init__(self, text: str = "", color: str = Palette.GRAY, mode: str = "soft", size: float = 11, parent=None):
        super().__init__(parent)
        self.text_value = text
        self.color = color
        self.mode = mode
        self.font_size = size
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self._resize()

    def set(self, text: str, color: str):
        self.text_value, self.color = text, color
        self._resize()
        self.update()

    def _resize(self):
        fm = QFontMetricsF(font(self.font_size, "medium"))
        self.setFixedSize(int(fm.horizontalAdvance(self.text_value) + sp(24)), sp(self.font_size * 2.2))

    def paintEvent(self, _):
        if not self.text_value:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect())
        if self.mode == "solid":
            bg, fg = QColor("#FFFFFF"), QColor(Palette.TEXT)
        elif self.mode == "glass":
            bg, fg = qcolor("#FFFFFF", 0.2), QColor("#FFFFFF")
        else:
            bg, fg = qcolor(self.color, 0.14), QColor(self.color)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(bg)
        p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
        dot = spf(3)
        p.setBrush(QColor(self.color) if self.mode != "glass" else QColor("#FFFFFF"))
        p.drawEllipse(QPointF(spf(10), r.center().y()), dot, dot)
        p.setPen(fg)
        p.setFont(font(self.font_size, "medium"))
        p.drawText(r.adjusted(spf(16), 0, -spf(6), 0), Qt.AlignmentFlag.AlignVCenter, self.text_value)


class Avatar(QWidget):
    def __init__(self, text: str = "", color: str = Palette.PRIMARY, size: int = 36, parent=None):
        super().__init__(parent)
        self.initials_text = text
        self.color = color
        self.setFixedSize(sp(size), sp(size))

    def set(self, text: str, color: str):
        self.initials_text, self.color = text, color
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        g = QLinearGradient(r.topLeft(), r.bottomRight())
        g.setColorAt(0, QColor(self.color).lighter(125))
        g.setColorAt(1, QColor(self.color))
        p.setBrush(g)
        p.setPen(QPen(QColor("#FFFFFF"), spf(2)))
        p.drawEllipse(r)
        p.setPen(QColor("#FFFFFF"))
        p.setFont(font(r.height() * 0.36 / theme.scale(), "semibold"))
        p.drawText(r, Qt.AlignmentFlag.AlignCenter, self.initials_text)


class SearchField(QLineEdit):
    def __init__(self, placeholder: str = "Buscar...", parent=None):
        super().__init__(parent)
        self.setPlaceholderText(placeholder)
        self.addAction(make_icon("search", Palette.MUTED, 18), QLineEdit.ActionPosition.LeadingPosition)
        self.setClearButtonEnabled(True)
        self.setMinimumHeight(sp(36))


class ComboField(QComboBox):
    """Combo con opciones (texto, dato) que conserva la selección al recargar."""

    def __init__(self, placeholder: str = "", parent=None):
        super().__init__(parent)
        self.placeholder = placeholder
        self.setMinimumHeight(sp(36))
        self.setMaxVisibleItems(14)
        self.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.setMinimumContentsLength(8)

    def set_options(self, options: Sequence[Tuple[str, object]], keep: bool = True):
        current = self.currentData() if keep else None
        self.blockSignals(True)
        self.clear()
        if self.placeholder:
            self.addItem(self.placeholder, None)
        for label, data in options:
            self.addItem(label, data)
        idx = self.findData(current) if current is not None else -1
        self.setCurrentIndex(idx if idx >= 0 else 0)
        self.blockSignals(False)

    def value(self):
        return self.currentData()

    def set_value(self, data):
        idx = self.findData(data)
        self.setCurrentIndex(idx if idx >= 0 else 0)


class DateField(QDateEdit):
    """Fecha con calendario; admite valor vacío (fecha mínima = sin fecha)."""

    NULL = QDate(2000, 1, 1)

    def __init__(self, placeholder: str = "Sin fecha", allow_empty: bool = True, parent=None):
        super().__init__(parent)
        self.setCalendarPopup(True)
        self.setDisplayFormat("dd/MM/yyyy")
        self.allow_empty = allow_empty
        self.setMinimumHeight(sp(36))
        if allow_empty:
            self.setMinimumDate(self.NULL)
            self.setSpecialValueText(placeholder)
            self.setDate(self.NULL)
        else:
            self.setDate(QDate.currentDate())
        cal = self.calendarWidget()
        cal.setGridVisible(False)
        cal.setVerticalHeaderFormat(cal.VerticalHeaderFormat.NoVerticalHeader)
        cal.clicked.connect(self._on_pick)

    def _on_pick(self, d):
        self.setDate(d)

    def mousePressEvent(self, e):
        # Si está vacío, el calendario abre en el mes actual
        if self.allow_empty and self.date() == self.NULL:
            self.calendarWidget().setSelectedDate(QDate.currentDate())
        super().mousePressEvent(e)

    def value(self) -> str:
        if self.allow_empty and self.date() == self.NULL:
            return ""
        return self.date().toString("yyyy-MM-dd")

    def set_value(self, iso: str):
        if iso:
            self.setDate(QDate.fromString(iso[:10], "yyyy-MM-dd"))
        elif self.allow_empty:
            self.setDate(self.NULL)

    def clear_value(self):
        self.set_value("")


class Toast(QWidget):
    """Mensaje flotante temporal en la esquina inferior."""

    COLORS = {"ok": Palette.SUCCESS, "error": Palette.DANGER, "info": Palette.PRIMARY, "warn": Palette.WARNING}

    def __init__(self, parent):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.message = ""
        self.kind = "ok"
        self._opacity = 0.0
        self._anim = QPropertyAnimation(self, b"opacity_level", self)
        self._anim.setDuration(Anim.NORMAL)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(lambda: self._fade(0.0))
        self.hide()

    def _get_o(self):
        return self._opacity

    def _set_o(self, v):
        self._opacity = v
        self.update()
        if v <= 0.001 and self._anim.endValue() == 0.0:
            self.hide()

    opacity_level = Property(float, _get_o, _set_o)

    def _fade(self, target: float):
        self._anim.stop()
        self._anim.setStartValue(self._opacity)
        self._anim.setEndValue(target)
        self._anim.start()

    def show_message(self, message: str, kind: str = "ok"):
        self.message, self.kind = message, kind
        fm = QFontMetricsF(font(13, "medium"))
        lines = message.split("\n")
        w = min(sp(520), int(max(fm.horizontalAdvance(x) for x in lines) + sp(64)))
        h = int(sp(24) + fm.height() * len(lines) + sp(10))
        par = self.parentWidget()
        self.setGeometry(par.width() - w - sp(24), par.height() - h - sp(24), w, h)
        self.show()
        self.raise_()
        self._fade(1.0)
        self._timer.start(3200 if kind != "error" else 5200)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setOpacity(self._opacity)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(Palette.DARK))
        p.drawRoundedRect(r, spf(12), spf(12))
        c = QColor(self.COLORS.get(self.kind, Palette.PRIMARY))
        p.setBrush(c)
        p.drawEllipse(QPointF(spf(22), r.center().y()), spf(5), spf(5))
        p.setPen(QColor("#FFFFFF"))
        p.setFont(font(13, "medium"))
        p.drawText(r.adjusted(spf(40), 0, -spf(14), 0), Qt.AlignmentFlag.AlignVCenter, self.message)


class FieldLabel(QLabel):
    def __init__(self, text: str, size: float = 12, weight: str = "medium", color: str = Palette.TEXT_2, parent=None):
        super().__init__(text, parent)
        self.setFont(font(size, weight))
        self.setStyleSheet(f"color: {color}; background: transparent;")
        self.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)


def mark_invalid(widget: QWidget, invalid: bool):
    widget.setProperty("invalid", "true" if invalid else "false")
    widget.style().unpolish(widget)
    widget.style().polish(widget)


class ElidedLabel(QLabel):
    """Etiqueta de una línea que recorta con «…» según el ancho disponible."""

    def __init__(self, text: str = "", size: float = 13, weight: str = "regular", color: str = "#FFFFFF", parent=None):
        super().__init__(text, parent)
        self.setFont(font(size, weight))
        self._fg = color
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.setFixedHeight(int(QFontMetricsF(self.font()).height() + sp(2)))

    def setText(self, text: str):
        super().setText(text)
        self.setToolTip(text if len(text) > 24 else "")
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setFont(self.font())
        fm = QFontMetricsF(self.font())
        p.setPen(QColor(self._fg) if not self._fg.startswith("rgba") else QColor(255, 255, 255, 190))
        p.drawText(QRectF(self.rect()), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                   fm.elidedText(self.text(), Qt.TextElideMode.ElideRight, self.width()))
