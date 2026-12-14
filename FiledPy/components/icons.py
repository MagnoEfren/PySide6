"""Iconos lineales dibujados por código (cuadrícula de 24x24)."""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap


def _path(name: str) -> QPainterPath:
    pa = QPainterPath()

    def line(*pts):
        pa.moveTo(*pts[0])
        for pt in pts[1:]:
            pa.lineTo(*pt)

    def rect(x, y, w, h, r=2.0):
        pa.addRoundedRect(QRectF(x, y, w, h), r, r)

    def circle(cx, cy, r):
        pa.addEllipse(QPointF(cx, cy), r, r)

    if name == "dashboard":
        rect(3, 3, 7.5, 7.5); rect(13.5, 3, 7.5, 7.5); rect(3, 13.5, 7.5, 7.5); rect(13.5, 13.5, 7.5, 7.5)
    elif name == "clients":
        circle(9, 8, 3.5); pa.moveTo(2.5, 20); pa.cubicTo(3, 14.5, 15, 14.5, 15.5, 20)
        pa.moveTo(16, 4.8); pa.cubicTo(19.5, 5.5, 19.5, 10.5, 16, 11.2); line((18, 14.5), (21.5, 20))
    elif name == "technicians":
        pa.moveTo(4, 14); pa.cubicTo(4, 6, 20, 6, 20, 14); line((2.5, 14), (21.5, 14))
        line((12, 4.5), (12, 9)); pa.moveTo(6.5, 17); pa.cubicTo(7.5, 21, 16.5, 21, 17.5, 17)
    elif name == "orders":
        rect(5, 4, 14, 17, 2.5); rect(9, 2.5, 6, 3.5, 1.2); line((8.5, 11), (15.5, 11)); line((8.5, 15), (13.5, 15))
    elif name == "calendar":
        rect(3.5, 5, 17, 15.5, 2.5); line((3.5, 10), (20.5, 10)); line((8, 3), (8, 7)); line((16, 3), (16, 7))
    elif name == "quotes":
        pa.moveTo(6, 2.5); line((6, 2.5), (14.5, 2.5), (19, 7), (19, 21.5), (6, 21.5), (6, 2.5))
        line((14.5, 2.5), (14.5, 7), (19, 7)); line((12.5, 9.5), (12.5, 19))
        pa.moveTo(15, 11.5); pa.cubicTo(14, 10, 9.5, 10.5, 10.2, 12.8); pa.cubicTo(10.8, 14.8, 15.3, 13.6, 15, 16.2)
        pa.cubicTo(14.6, 18.2, 10.6, 18, 10, 16.6)
    elif name == "reports":
        pa.moveTo(6, 2.5); line((6, 2.5), (14.5, 2.5), (19, 7), (19, 21.5), (6, 21.5), (6, 2.5))
        line((14.5, 2.5), (14.5, 7), (19, 7)); line((9, 12), (16, 12)); line((9, 15.5), (16, 15.5)); line((9, 19), (13, 19))
    elif name == "settings":
        for k in range(8):
            a = k * math.pi / 4
            line((12 + 7 * math.cos(a), 12 + 7 * math.sin(a)), (12 + 9.5 * math.cos(a), 12 + 9.5 * math.sin(a)))
        circle(12, 12, 6.5); circle(12, 12, 2.6)
    elif name == "search":
        circle(10.5, 10.5, 6.5); line((15.5, 15.5), (20.5, 20.5))
    elif name == "bell":
        pa.moveTo(5, 17); pa.cubicTo(6.5, 15, 6, 12, 6.2, 10); pa.cubicTo(6.5, 3, 17.5, 3, 17.8, 10)
        pa.cubicTo(18, 12, 17.5, 15, 19, 17); pa.lineTo(5, 17); pa.moveTo(10, 20); pa.cubicTo(10.5, 21.6, 13.5, 21.6, 14, 20)
    elif name == "plus":
        line((12, 5), (12, 19)); line((5, 12), (19, 12))
    elif name == "filter":
        line((4, 7), (20, 7)); line((4, 12), (20, 12)); line((4, 17), (20, 17))
        circle(9, 7, 1.8); circle(15, 12, 1.8); circle(8, 17, 1.8)
    elif name == "back":
        line((19, 12), (5, 12)); line((11, 6), (5, 12), (11, 18))
    elif name == "arrow_up_right":
        line((7, 17), (17, 7)); line((9, 7), (17, 7), (17, 15))
    elif name == "edit":
        line((4, 20), (4.5, 16), (15.5, 5), (19, 8.5), (8, 19.5), (4, 20)); line((13, 7.5), (16.5, 11))
    elif name == "trash":
        line((4, 6.5), (20, 6.5)); line((9, 6.5), (9.5, 3.5), (14.5, 3.5), (15, 6.5))
        line((6, 6.5), (7, 20.5), (17, 20.5), (18, 6.5)); line((10, 10.5), (10, 16.5)); line((14, 10.5), (14, 16.5))
    elif name == "more":
        circle(12, 5.5, 1.1); circle(12, 12, 1.1); circle(12, 18.5, 1.1)
    elif name == "clock":
        circle(12, 12, 8.5); line((12, 7), (12, 12), (15.5, 14))
    elif name == "check":
        line((5, 12.5), (10, 17.5), (19, 7))
    elif name == "close":
        line((6, 6), (18, 18)); line((18, 6), (6, 18))
    elif name == "pdf":
        pa.moveTo(6, 2.5); line((6, 2.5), (14.5, 2.5), (19, 7), (19, 21.5), (6, 21.5), (6, 2.5))
        line((14.5, 2.5), (14.5, 7), (19, 7)); line((12.5, 10), (12.5, 18)); line((9.5, 15), (12.5, 18), (15.5, 15))
    elif name == "share":
        circle(17.5, 5.5, 2.5); circle(6.5, 12, 2.5); circle(17.5, 18.5, 2.5)
        line((8.7, 10.8), (15.3, 6.8)); line((8.7, 13.2), (15.3, 17.2))
    elif name == "history":
        pa.moveTo(4.5, 12); pa.arcTo(QRectF(4, 3.5, 17, 17), 180, -300); line((4.5, 7.5), (4.5, 12), (9, 12))
        line((12.5, 8), (12.5, 12.5), (15.5, 14.5))
    elif name == "camera":
        rect(3, 7, 18, 13, 2.5); line((8, 7), (9.5, 4), (14.5, 4), (16, 7)); circle(12, 13.5, 3.5)
    elif name == "tools":
        line((4, 20), (13, 11)); pa.moveTo(13, 11); pa.cubicTo(11, 6, 15, 2.5, 19.5, 4)
        line((19.5, 4), (16.5, 7), (17, 9), (19, 9.5), (22, 6.5)); pa.moveTo(22, 6.5); pa.cubicTo(22, 11, 17, 13, 13, 11)
    elif name == "link":
        pa.moveTo(10, 14); pa.lineTo(14, 10); rect(2.8, 11.5, 10, 6, 3); rect(11.2, 6.5, 10, 6, 3)
    elif name == "user":
        circle(12, 8, 4); pa.moveTo(4, 21); pa.cubicTo(4.5, 13.5, 19.5, 13.5, 20, 21)
    elif name == "building":
        rect(4, 3, 10, 18, 1.5); rect(14, 9, 6, 12, 1.5)
        for y in (7, 11, 15):
            line((7, y), (8, y)); line((10, y), (11, y))
    elif name == "pin":
        pa.moveTo(12, 21.5); pa.cubicTo(5, 14, 4.5, 11, 4.8, 9.5); pa.cubicTo(5.5, 1.5, 18.5, 1.5, 19.2, 9.5)
        pa.cubicTo(19.5, 11, 19, 14, 12, 21.5); circle(12, 9.5, 2.8)
    elif name == "phone":
        pa.moveTo(5, 3.5); pa.lineTo(9, 3.5); pa.lineTo(10.5, 8); pa.lineTo(8.5, 9.5)
        pa.cubicTo(9.5, 12, 12, 14.5, 14.5, 15.5); pa.lineTo(16, 13.5); pa.lineTo(20.5, 15); pa.lineTo(20.5, 19)
        pa.cubicTo(20.5, 20.5, 19, 21, 17.5, 20.8); pa.cubicTo(10, 19.5, 4.5, 14, 3.2, 6.5); pa.cubicTo(3, 5, 3.5, 3.5, 5, 3.5)
    elif name == "mail":
        rect(3, 5.5, 18, 13, 2.5); line((3.5, 7), (12, 13), (20.5, 7))
    elif name == "chevron_left":
        line((15, 5), (8, 12), (15, 19))
    elif name == "chevron_right":
        line((9, 5), (16, 12), (9, 19))
    elif name == "chevron_down":
        line((6, 9), (12, 15), (18, 9))
    elif name == "refresh":
        pa.moveTo(19.5, 12); pa.arcTo(QRectF(4.5, 4.5, 15, 15), 0, 290); line((19.5, 5), (19.5, 10.5), (14, 10.5))
    elif name == "logout":
        line((14, 4), (5, 4), (5, 20), (14, 20)); line((10, 12), (20.5, 12)); line((17, 8.5), (20.5, 12), (17, 15.5))
    elif name == "database":
        pa.addEllipse(QRectF(4.5, 3, 15, 5)); line((4.5, 5.5), (4.5, 18.5)); line((19.5, 5.5), (19.5, 18.5))
        pa.moveTo(4.5, 12); pa.cubicTo(4.5, 15, 19.5, 15, 19.5, 12)
        pa.moveTo(4.5, 18.5); pa.cubicTo(4.5, 21.5, 19.5, 21.5, 19.5, 18.5)
    elif name == "upload":
        line((12, 16), (12, 4)); line((7, 9), (12, 4), (17, 9)); line((4, 15), (4, 20), (20, 20), (20, 15))
    elif name == "download":
        line((12, 4), (12, 16)); line((7, 11), (12, 16), (17, 11)); line((4, 15), (4, 20), (20, 20), (20, 15))
    elif name == "eye":
        pa.moveTo(2.5, 12); pa.cubicTo(7, 4.5, 17, 4.5, 21.5, 12); pa.cubicTo(17, 19.5, 7, 19.5, 2.5, 12); circle(12, 12, 3)
    elif name == "play":
        line((7, 4.5), (19, 12), (7, 19.5), (7, 4.5))
    elif name == "flag":
        line((5, 21), (5, 3.5)); pa.moveTo(5, 4); pa.cubicTo(10, 1.5, 13, 6.5, 19, 4); line((19, 4), (19, 13))
        pa.moveTo(19, 13); pa.cubicTo(13, 15.5, 10, 10.5, 5, 13)
    elif name == "box":
        line((3.5, 7.5), (12, 3), (20.5, 7.5), (20.5, 16.5), (12, 21), (3.5, 16.5), (3.5, 7.5))
        line((3.5, 7.5), (12, 12), (20.5, 7.5)); line((12, 12), (12, 21))
    elif name == "list_check":
        line((10, 6), (20, 6)); line((10, 12), (20, 12)); line((10, 18), (20, 18))
        line((3.5, 6), (5, 7.5), (7.5, 4.5)); line((3.5, 12), (5, 13.5), (7.5, 10.5)); line((3.5, 18), (5, 19.5), (7.5, 16.5))
    elif name == "signature":
        pa.moveTo(3, 17); pa.cubicTo(6, 4, 9, 4, 8, 13); pa.cubicTo(7.5, 18, 11, 9, 13, 12); pa.cubicTo(14, 14, 16, 11, 21, 12)
        line((3, 20.5), (21, 20.5))
    elif name == "lock":
        rect(5, 10.5, 14, 10, 2.5); pa.moveTo(8, 10.5); pa.lineTo(8, 7.5); pa.cubicTo(8, 2.5, 16, 2.5, 16, 7.5); pa.lineTo(16, 10.5)
    elif name == "alert":
        line((12, 3.5), (21.5, 20), (2.5, 20), (12, 3.5)); line((12, 9.5), (12, 14)); circle(12, 17, 0.6)
    elif name == "image":
        rect(3, 4.5, 18, 15, 2.5); circle(8.5, 9.5, 1.8); line((3.5, 17.5), (9, 12.5), (13, 16), (16, 13), (20.5, 17.5))
    elif name == "folder":
        line((3, 6), (3, 19.5), (21, 19.5), (21, 8.5), (11.5, 8.5), (9.5, 5.5), (3, 5.5), (3, 6))
    elif name == "convert":
        line((4, 8), (19, 8)); line((15.5, 4.5), (19, 8), (15.5, 11.5)); line((20, 16), (5, 16)); line((8.5, 12.5), (5, 16), (8.5, 19.5))
    else:
        circle(12, 12, 8)
    return pa


_FILLED = {"more", "play"}


def paint_icon(p: QPainter, name: str, rect: QRectF, color, width: float = 1.7):
    """Dibuja el icono escalado al rectángulo indicado."""
    s = min(rect.width(), rect.height()) / 24.0
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.translate(rect.center().x() - 12 * s, rect.center().y() - 12 * s)
    p.scale(s, s)
    pen = QPen(QColor(color), width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    pen.setCosmetic(False)
    p.setPen(pen)
    if name in _FILLED:
        p.setBrush(QColor(color))
    else:
        p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawPath(_path(name))
    p.restore()


def icon_pixmap(name: str, size: int, color, width: float = 1.7) -> QPixmap:
    pm = QPixmap(size * 2, size * 2)
    pm.fill(Qt.GlobalColor.transparent)
    pm.setDevicePixelRatio(2.0)
    p = QPainter(pm)
    paint_icon(p, name, QRectF(0, 0, size, size), color, width)
    p.end()
    return pm


def make_icon(name: str, color="#55546A", size: int = 20) -> QIcon:
    return QIcon(icon_pixmap(name, size, color))
