"""Gráficos ligeros pintados con QPainter (barras, línea, segmentos y mini tarjetas)."""
from __future__ import annotations

from typing import List, Sequence, Tuple

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QVariantAnimation
from PySide6.QtGui import QColor, QFontMetricsF, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget

from theme import Anim, Palette, font, qcolor, spf


class _Animated(QWidget):
    """Base: animación de crecimiento al recibir datos."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._progress = 1.0
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(Anim.SLOW + 200)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(self._tick)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def _tick(self, v):
        self._progress = float(v)
        self.update()

    def _start(self):
        self._anim.stop()
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(1.0)
        self._anim.start()


class BarChart(_Animated):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.data: List[Tuple[str, float]] = []
        self.highlight = -1

    def set_data(self, data: Sequence[Tuple[str, float]], highlight: int = -1):
        new = list(data)
        changed = new != self.data
        self.data = new
        self.highlight = highlight if highlight >= 0 else len(new) - 1
        self.setToolTip("\n".join(f"{k}: {v:,.0f}" for k, v in new))
        if changed:
            self._start()
        self.update()

    def paintEvent(self, _):
        if not self.data:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect())
        label_h = spf(14)
        chart_h = r.height() - label_h - spf(2)
        n = len(self.data)
        slot = r.width() / n
        bw = min(slot * 0.56, spf(22))
        top = max(v for _, v in self.data) or 1
        p.setFont(font(9))
        for i, (label, v) in enumerate(self.data):
            x = r.x() + slot * i + (slot - bw) / 2
            h = max(spf(6), chart_h * 0.92 * (v / top)) * self._progress
            br = QRectF(x, chart_h - h, bw, h)
            if i == self.highlight:
                g = QLinearGradient(br.topLeft(), br.bottomLeft())
                g.setColorAt(0, QColor(Palette.PRIMARY))
                g.setColorAt(1, QColor(Palette.PRIMARY_LIGHT))
                p.setBrush(g)
            else:
                g = QLinearGradient(br.topLeft(), br.bottomLeft())
                g.setColorAt(0, QColor("#C9C3FA"))
                g.setColorAt(1, QColor("#ECE9FE"))
                p.setBrush(g)
            p.setPen(Qt.PenStyle.NoPen)
            p.drawRoundedRect(br, spf(4), spf(4))
            fm = QFontMetricsF(p.font())
            dense = max(fm.horizontalAdvance(lb) for lb, _ in self.data) > slot - spf(2)
            if not dense or (n - 1 - i) % 2 == 0:
                p.setPen(QColor(Palette.MUTED))
                p.drawText(QRectF(r.x() + slot * i - slot / 2, chart_h + spf(2), slot * 2, label_h),
                           Qt.AlignmentFlag.AlignCenter, label)


class LineChart(_Animated):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.data: List[Tuple[str, float]] = []

    def set_data(self, data: Sequence[Tuple[str, float]]):
        new = list(data)
        changed = new != self.data
        self.data = new
        self.setToolTip("  ".join(f"{k}: {v:g}" for k, v in new))
        if changed:
            self._start()
        self.update()

    def paintEvent(self, _):
        if len(self.data) < 2:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(spf(4), spf(6), -spf(6), -spf(4))
        top = max(v for _, v in self.data) or 1
        n = len(self.data)
        pts = [QPointF(r.x() + r.width() * i / (n - 1),
                       r.bottom() - (r.height() * 0.85 * (v / top)) * self._progress - spf(2))
               for i, (_, v) in enumerate(self.data)]
        line = QPainterPath(pts[0])
        for a, b in zip(pts, pts[1:]):
            mid = (a.x() + b.x()) / 2
            line.cubicTo(QPointF(mid, a.y()), QPointF(mid, b.y()), b)
        area = QPainterPath(line)
        area.lineTo(pts[-1].x(), r.bottom())
        area.lineTo(pts[0].x(), r.bottom())
        area.closeSubpath()
        g = QLinearGradient(0, r.top(), 0, r.bottom())
        g.setColorAt(0, qcolor(Palette.PRIMARY, 0.22))
        g.setColorAt(1, qcolor(Palette.PRIMARY, 0.0))
        p.fillPath(area, g)
        p.setPen(QPen(QColor(Palette.PRIMARY), spf(2)))
        p.drawPath(line)
        step = max(1, n // 7)
        for i, pt in enumerate(pts):
            if i % step == 0 or i == n - 1:
                p.setBrush(QColor("#FFFFFF"))
                p.setPen(QPen(QColor(Palette.PRIMARY), spf(2)))
                p.drawEllipse(pt, spf(3), spf(3))


class SegmentBar(QWidget):
    """Barra horizontal segmentada con leyenda."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.parts: List[Tuple[str, float, str]] = []
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def set_data(self, parts: Sequence[Tuple[str, float, str]]):
        self.parts = list(parts)
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect())
        total = sum(v for _, v, _ in self.parts)
        bar = QRectF(r.x(), r.bottom() - spf(40), r.width(), spf(10))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(Palette.SURFACE_2))
        p.drawRoundedRect(bar, bar.height() / 2, bar.height() / 2)
        if total:
            clip = QPainterPath()
            clip.addRoundedRect(bar, bar.height() / 2, bar.height() / 2)
            p.setClipPath(clip)
            x = bar.x()
            for _, v, c in self.parts:
                w = bar.width() * v / total
                p.setBrush(QColor(c))
                p.drawRect(QRectF(x, bar.y(), w, bar.height()))
                x += w
            p.setClipping(False)
        p.setFont(font(10))
        fm = QFontMetricsF(p.font())
        x = r.x()
        y = bar.bottom() + spf(8)
        for label, v, c in self.parts:
            text = f"{label} {v:g}"
            if x + fm.horizontalAdvance(text) + spf(12) > r.right():
                break
            p.setBrush(QColor(c))
            p.drawEllipse(QPointF(x + spf(4), y + fm.height() / 2), spf(4), spf(4))
            p.setPen(QColor(Palette.TEXT_2))
            p.drawText(QRectF(x + spf(12), y, fm.horizontalAdvance(text) + 2, fm.height()), Qt.AlignmentFlag.AlignVCenter, text)
            p.setPen(Qt.PenStyle.NoPen)
            x += fm.horizontalAdvance(text) + spf(18)


class MiniTiles(QWidget):
    """Mini tarjetas apiladas como en la referencia (la central resaltada)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.tiles: List[Tuple[str, str]] = []
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def set_data(self, tiles: Sequence[Tuple[str, str]]):
        self.tiles = list(tiles)[:3]
        self.update()

    def paintEvent(self, _):
        if not self.tiles:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect())
        n = len(self.tiles)
        gap = spf(6)
        w = (r.width() - gap * (n - 1)) / n
        for i, (value, label) in enumerate(self.tiles):
            hi = i == 1 or n == 1
            extra = spf(10) if hi else 0
            tr = QRectF(r.x() + i * (w + gap), r.y() + spf(10) - extra, w, r.height() - spf(10) + extra)
            if hi:
                g = QLinearGradient(tr.topLeft(), tr.bottomLeft())
                g.setColorAt(0, QColor(Palette.PRIMARY_LIGHT))
                g.setColorAt(1, QColor(Palette.PRIMARY))
                p.setBrush(g)
                fg, fg2 = QColor("#FFFFFF"), qcolor("#FFFFFF", 0.8)
            else:
                p.setBrush(QColor(Palette.SURFACE_2))
                fg, fg2 = QColor(Palette.TEXT), QColor(Palette.MUTED)
            p.setPen(Qt.PenStyle.NoPen)
            p.drawRoundedRect(tr, spf(10), spf(10))
            p.setPen(fg)
            p.setFont(font(15, "semibold"))
            p.drawText(tr.adjusted(spf(8), spf(6), -spf(4), -tr.height() / 2), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, value)
            p.setPen(fg2)
            p.setFont(font(9))
            p.drawText(tr.adjusted(spf(8), tr.height() / 2, -spf(4), -spf(4)), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, label)
