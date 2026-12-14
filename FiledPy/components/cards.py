"""Tarjetas: base blanca, indicadores, panel oscuro con muesca y tarjeta violeta."""
from __future__ import annotations

from typing import Optional, Sequence, Tuple

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget

from components.controls import ElidedLabel
from components.charts import BarChart, LineChart, MiniTiles, SegmentBar
from components.icons import paint_icon
from theme import Palette, font, qcolor, sp, spf


def _shadow(p: QPainter, r: QRectF, radius: float, strength: float = 0.05):
    # Sombra sutil pintada a mano (sin QGraphicsEffect)
    p.setPen(Qt.PenStyle.NoPen)
    for i in range(4, 0, -1):
        c = qcolor("#3A2FA0", strength * (5 - i) / 5)
        p.setBrush(c)
        p.drawRoundedRect(r.adjusted(-i * 0.5, i * 0.6, i * 0.5, i * 1.2), radius + i, radius + i)


class Card(QFrame):
    def __init__(self, parent=None, radius: float = 18, color: str = Palette.SURFACE):
        super().__init__(parent)
        self._radius = radius
        self._color = color
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(2, 1, -2, -4)
        rad = spf(self._radius)
        _shadow(p, r, rad)
        p.setBrush(QColor(self._color))
        p.setPen(QPen(QColor(Palette.BORDER), 1))
        p.drawRoundedRect(r, rad, rad)


class IconChip(QWidget):
    def __init__(self, icon_name: str, color: str, size: int = 28, parent=None):
        super().__init__(parent)
        self.icon_name = icon_name
        self.color = color
        self.setFixedSize(sp(size), sp(size))

    def set_icon(self, icon_name: str, color: str):
        self.icon_name, self.color = icon_name, color
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        p.setPen(QPen(qcolor(self.color, 0.35), 1))
        p.setBrush(qcolor(self.color, 0.1))
        p.drawEllipse(r)
        s = r.width() * 0.55
        paint_icon(p, self.icon_name, QRectF(r.center().x() - s / 2, r.center().y() - s / 2, s, s), self.color, 2.0)


class StatCard(Card):
    """Indicador: título, valor, variación y gráfico opcional a la derecha."""

    def __init__(self, title: str, icon_name: str, color: str = Palette.PRIMARY, chart: str = "", parent=None):
        super().__init__(parent)
        self.chart_kind = chart
        lay = QVBoxLayout(self)
        lay.setContentsMargins(sp(18), sp(14), sp(16), sp(16))
        lay.setSpacing(sp(4))
        top = QHBoxLayout()
        top.setSpacing(sp(8))
        self.title_label = QLabel(title)
        self.title_label.setFont(font(13, "medium"))
        self.title_label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.chip = IconChip(icon_name, color)
        top.addWidget(self.title_label, 1)
        top.addWidget(self.chip)
        lay.addLayout(top)
        body = QHBoxLayout()
        body.setSpacing(sp(10))
        left = QVBoxLayout()
        left.setSpacing(sp(2))
        left.addStretch(1)
        self.value_label = ElidedLabel("0", 26, "semibold", Palette.TEXT)
        self.sub_label = QLabel("")
        self.sub_label.setFont(font(11))
        self.sub_label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.sub_label.setStyleSheet(f"color: {Palette.MUTED};")
        self.sub_label.setTextFormat(Qt.TextFormat.RichText)
        left.addWidget(self.value_label)
        left.addWidget(self.sub_label)
        body.addLayout(left, 8 if chart == "tiles" else 10)
        self.chart_widget: Optional[QWidget] = None
        if chart == "bar":
            self.chart_widget = BarChart()
        elif chart == "line":
            self.chart_widget = LineChart()
        elif chart == "tiles":
            self.chart_widget = MiniTiles()
        elif chart == "segment":
            self.chart_widget = SegmentBar()
        if self.chart_widget is not None:
            self.chart_widget.setMinimumWidth(sp(90))
            body.addWidget(self.chart_widget, 15 if chart == "tiles" else 11)
        lay.addLayout(body, 1)
        # Las etiquetas no imponen ancho: las 4 tarjetas quedan iguales
        for lbl in (self.title_label, self.sub_label):
            lbl.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            lbl.setMinimumWidth(sp(40))

    def set_value(self, value: str, sub: str = "", sub_color: str = "", trend: str = ""):
        self.value_label.setText(value)
        arrow = {"up": "&#8593; ", "down": "&#8595; "}.get(trend, "")
        color = sub_color or Palette.MUTED
        self.sub_label.setText(f'<span style="color:{color};">{arrow}{sub}</span>' if sub else "")

    def set_chart(self, data: Sequence[Tuple]):
        if self.chart_widget is not None:
            self.chart_widget.set_data(data)


class DarkPanel(QWidget):
    """Panel oscuro inferior con muesca central para las pestañas."""

    def __init__(self, tabs: Optional[QWidget] = None, parent=None):
        super().__init__(parent)
        self.tabs = tabs
        if tabs is not None:
            tabs.setParent(self)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def set_tabs(self, tabs: QWidget):
        self.tabs = tabs
        tabs.setParent(self)
        tabs.show()
        self._place()

    def notch_rect(self) -> QRectF:
        if self.tabs is None:
            return QRectF()
        w = self.tabs.width() + spf(20)
        h = self.tabs.height() + spf(14)
        return QRectF((self.width() - w) / 2, -spf(1), w, h)

    def _place(self):
        if self.tabs is not None:
            nr = self.notch_rect()
            self.tabs.move(int(nr.center().x() - self.tabs.width() / 2), int(spf(4)))
            self.tabs.raise_()

    def resizeEvent(self, e):
        self._place()
        super().resizeEvent(e)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect())
        rad = spf(22)
        body = QPainterPath()
        body.addRoundedRect(r, rad, rad)
        if self.tabs is not None:
            nr = self.notch_rect()
            notch = QPainterPath()
            notch.addRoundedRect(nr.adjusted(0, -spf(20), 0, 0), spf(18), spf(18))
            body = body.subtracted(notch)
            # Pequeñas curvas que suavizan la unión de la muesca
            fil = spf(12)
            for side in (-1, 1):
                x = nr.left() if side < 0 else nr.right()
                corner = QPainterPath()
                corner.moveTo(x + side * fil, 0)
                corner.lineTo(x, 0)
                corner.lineTo(x, fil)
                corner.quadTo(x, 0, x + side * fil, 0)
                body = body.subtracted(corner)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#FFFFFF"))
            pill = QRectF(self.tabs.geometry()).adjusted(-spf(2), -spf(2), spf(2), spf(2))
            p.drawRoundedRect(pill, pill.height() / 2, pill.height() / 2)
        g = QLinearGradient(r.topLeft(), r.bottomRight())
        g.setColorAt(0, QColor(Palette.DARK_2))
        g.setColorAt(1, QColor(Palette.DARK))
        p.fillPath(body, g)


class DetailCard(QFrame):
    """Tarjeta violeta con degradado para el detalle del registro."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect())
        rad = spf(20)
        g = QLinearGradient(r.topLeft(), r.bottomRight())
        g.setColorAt(0, QColor(Palette.DETAIL_A))
        g.setColorAt(1, QColor(Palette.DETAIL_B))
        path = QPainterPath()
        path.addRoundedRect(r, rad, rad)
        p.fillPath(path, g)
        p.setClipPath(path)
        glow = QRadialGradient(QPointF(r.right() - r.width() * 0.15, r.top() + r.height() * 0.1), r.width() * 0.45)
        glow.setColorAt(0, qcolor("#FFFFFF", 0.16))
        glow.setColorAt(1, qcolor("#FFFFFF", 0.0))
        p.fillRect(r, glow)
