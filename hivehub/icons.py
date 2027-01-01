"""The small pictures on the buttons and in the field to search in, drawn on a square of 24 by 24."""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen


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


def _lock(p: QPainter) -> None:
    shackle = QPainterPath(QPointF(7.5, 11))
    shackle.lineTo(7.5, 8)
    shackle.arcTo(QRectF(7.5, 3.5, 9, 9), 180, -180)
    shackle.lineTo(16.5, 11)
    p.drawPath(shackle)
    p.setBrush(p.pen().color())
    p.drawRoundedRect(QRectF(5, 11, 14, 9.5), 1.5, 1.5)


_DRAW = {
    "trash": _trash, "undo": _undo, "search": _search, "cross": _cross, "play": _play, "stop": _stop, "down": _down, "person": _person,
    "leave": _leave, "plus": _plus, "lock": _lock,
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

