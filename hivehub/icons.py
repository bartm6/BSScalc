"""The small pictures on the tabs and the buttons, drawn on a square of 24 by 24."""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QPolygonF


def _cell(p: QPainter, x: float, y: float, r: float) -> None:
    p.drawPolygon(QPolygonF([QPointF(x + r * math.cos(math.radians(a)), y + r * math.sin(math.radians(a))) for a in range(0, 360, 60)]))


def _combos(p: QPainter) -> None:
    for x, y in ((8, 8), (16, 12.6), (8, 17.2)):
        _cell(p, x, y, 5)


def _hive(p: QPainter) -> None:
    _cell(p, 12, 12, 9.5)
    _cell(p, 12, 12, 4)


def _honey(p: QPainter) -> None:
    """A drop."""
    path = QPainterPath(QPointF(12, 2.8))
    path.cubicTo(QPointF(13.2, 6.4), QPointF(18.8, 10.6), QPointF(18.8, 15))
    path.arcTo(QRectF(5.2, 8.2, 13.6, 13.6), 0, -180)
    path.cubicTo(QPointF(5.2, 10.6), QPointF(10.8, 6.4), QPointF(12, 2.8))
    p.drawPath(path)
    p.drawArc(QRectF(8.4, 11.2, 7.2, 7.2), 185 * 16, 80 * 16)


def _search(p: QPainter) -> None:
    p.drawEllipse(QPointF(10.5, 10.5), 6.8, 6.8)
    p.drawLine(QPointF(15.6, 15.6), QPointF(20.5, 20.5))


def _cross(p: QPainter) -> None:
    p.drawLine(QPointF(5, 5), QPointF(19, 19))
    p.drawLine(QPointF(19, 5), QPointF(5, 19))


def _plus(p: QPainter) -> None:
    p.drawLine(QPointF(12, 4.5), QPointF(12, 19.5))
    p.drawLine(QPointF(4.5, 12), QPointF(19.5, 12))


def _play(p: QPainter) -> None:
    p.setBrush(p.pen().color())
    p.drawPolygon([QPointF(7.5, 5), QPointF(19, 12), QPointF(7.5, 19)])


def _stop(p: QPainter) -> None:
    p.setBrush(p.pen().color())
    p.drawRect(QRectF(6.5, 6.5, 11, 11))


def _trash(p: QPainter) -> None:
    p.drawLine(QPointF(4, 6.5), QPointF(20, 6.5))
    p.drawPolyline([QPointF(9, 6.2), QPointF(9.6, 3.5), QPointF(14.4, 3.5), QPointF(15, 6.2)])
    p.drawPolyline([QPointF(5.8, 6.8), QPointF(6.9, 20.5), QPointF(17.1, 20.5), QPointF(18.2, 6.8)])
    for x in (10.2, 13.8):
        p.drawLine(QPointF(x, 10.5), QPointF(x, 16.8))


def _again(p: QPainter) -> None:
    """Two arrows in a circle."""
    for turn in (0, 180):
        p.save()
        p.translate(12, 12)
        p.rotate(turn)
        p.drawArc(QRectF(-8, -8, 16, 16), 14 * 16, 142 * 16)
        p.drawPolyline([QPointF(8.6, -7.6), QPointF(8.6, -2.2), QPointF(3.2, -2.2)])
        p.restore()


def _undo(p: QPainter) -> None:
    p.drawPolyline([QPointF(8, 4.5), QPointF(3.8, 8.8), QPointF(8, 13)])
    path = QPainterPath(QPointF(4.2, 8.8))
    path.lineTo(14, 8.8)
    path.arcTo(QRectF(8.8, 8.8, 10.8, 10.4), 90, -180)
    path.lineTo(8.5, 19.2)
    p.drawPath(path)


def _down(p: QPainter) -> None:
    p.drawLine(QPointF(12, 3.5), QPointF(12, 15))
    p.drawPolyline([QPointF(6.5, 10), QPointF(12, 15.5), QPointF(17.5, 10)])
    p.drawLine(QPointF(4.5, 20), QPointF(19.5, 20))


def _person(p: QPainter) -> None:
    p.drawEllipse(QPointF(12, 8), 4.3, 4.3)
    path = QPainterPath(QPointF(4, 20.5))
    path.cubicTo(QPointF(4.6, 13.4), QPointF(19.4, 13.4), QPointF(20, 20.5))
    p.drawPath(path)


def _leave(p: QPainter) -> None:
    """Out of the door."""
    p.drawPolyline([QPointF(12.5, 4), QPointF(4.5, 4), QPointF(4.5, 20), QPointF(12.5, 20)])
    p.drawLine(QPointF(10, 12), QPointF(20.5, 12))
    p.drawPolyline([QPointF(16.5, 8), QPointF(20.5, 12), QPointF(16.5, 16)])


_DRAW = {
    "combos": _combos, "hive": _hive, "honey": _honey, "trash": _trash, "undo": _undo, "again": _again, "search": _search, "cross": _cross,
    "play": _play, "stop": _stop, "down": _down, "person": _person, "leave": _leave, "plus": _plus,
}  # fmt: skip


def paint(p: QPainter, name: str, box: QRectF, colour: str, thick: float = 1.9) -> None:
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.translate(box.topLeft())
    p.scale(box.width() / 24, box.height() / 24)
    p.setPen(QPen(QColor(colour), thick, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    p.setBrush(Qt.BrushStyle.NoBrush)
    _DRAW[name](p)
    p.restore()

