"""Draws pictures and text like the game does. The hive and the cards both use it."""
from __future__ import annotations

import math
from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPainterPath, QPen, QPixmap, QPolygonF

from .theme import game_font

PICTURES = Path(__file__).parent / "pictures"


@lru_cache(maxsize=None)
def picture(kind: str, name: str) -> QPixmap | None:
    """One of the pictures that come with the program. kind is the folder: bees, models, faces or beequips."""
    found = QPixmap(str(PICTURES / kind / f"{name}.png"))
    return None if found.isNull() else found


def as_list(value, between: str = ", ") -> list:
    """A macro can give a list, or one text with everything in it."""
    return list(value) if isinstance(value, (list, tuple)) else [v for v in str(value or "").split(between) if v]


def put_picture(p: QPainter, found: QPixmap | None, middle: QPointF, width: float) -> bool:
    if found:
        height = width * found.height() / found.width()
        p.drawPixmap(QRectF(middle.x() - width / 2, middle.y() - height / 2, width, height), found, QRectF(found.rect()))
    return found is not None


def paper(wide: float, high: float, ratio: float) -> tuple[QPixmap, QPainter]:
    """Something to draw a part of a card on, so that it only has to be drawn once. `ratio` is the display scaling."""
    drawn = QPixmap(max(1, round(wide * ratio)), max(1, round(high * ratio)))
    drawn.setDevicePixelRatio(ratio)
    drawn.fill(Qt.GlobalColor.transparent)
    p = QPainter(drawn)
    p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
    return drawn, p


def round_pen(colour: QColor | str, width: float) -> QPen:
    return QPen(QColor(colour), width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)


def write(
    p: QPainter, text: str, x: float, y: float, size: float, colour: QColor | str, font: str = "title", side: str = "middle",
    room: float = 0, edge: QColor | str = "", thick: float = 4, spacing: float = 0,
) -> None:  # fmt: skip
    """One line of text, with an edge around the letters if you want.

    y is the middle of the capital letters, and side says whether x is the left, the middle or the right
    of the text. When the text is wider than the room it gets smaller.
    """
    fine = 100 / size  # the letters are made big first, because fonts only come in whole pixels
    letters = game_font(font, 100)
    letters.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, spacing * fine)
    letters.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    metrics = QFontMetricsF(letters)
    wide = max(1.0, metrics.horizontalAdvance(text) - spacing * fine)
    k = min(1.0, room / (wide / fine)) / fine if room else 1 / fine
    path = QPainterPath()
    path.addText(0, 0, letters, text)
    p.save()
    p.translate(x - wide * k * {"left": 0, "middle": 0.5, "right": 1}[side], y + metrics.capHeight() / 2 * k)
    p.scale(k, k)
    if edge:
        p.strokePath(path, round_pen(edge, thick * fine))
    p.fillPath(path, QColor(colour))
    p.restore()


@lru_cache(maxsize=500)
def label(text: str, size: float, colour: str, ratio: float) -> QPixmap:
    """The level of a bee as a small picture, because drawing letters takes long. ratio is the display scaling."""
    wide, high = size * (0.7 * len(text) + 0.5), size * 1.2
    drawn = QPixmap(round(wide * ratio), round(high * ratio))
    drawn.setDevicePixelRatio(ratio)
    drawn.fill(Qt.GlobalColor.transparent)
    p = QPainter(drawn)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    write(p, text, wide / 2, high / 2, size, colour, "bold", edge="#D22C2412", thick=size * 0.125)
    p.end()
    return drawn


def draw_star(p: QPainter, middle: QPointF, r: float, colour: str, full: bool = True) -> None:
    """A star with five points. When it's not full, it's only a thin line."""
    points = [middle + QPointF(math.sin(i * math.pi / 5), -math.cos(i * math.pi / 5)) * (r if i % 2 == 0 else r * 0.42) for i in range(10)]
    p.setPen(Qt.PenStyle.NoPen if full else QColor(colour))
    p.setBrush(QColor(colour) if full else Qt.BrushStyle.NoBrush)
    p.drawPolygon(QPolygonF(points))


def lines_of(text: str, size: float, room: float, font: str = "bold") -> list[str]:
    """Breaks a text into lines that fit. A * only says where bright letters start or end, so that needs no room."""
    metrics = QFontMetricsF(game_font(font, 100))
    lines = [""]
    for word in text.split():
        longer = f"{lines[-1]} {word}".strip()
        if lines[-1] and metrics.horizontalAdvance(longer.replace("*", "")) * size / 100 > room:
            lines.append(word)
        else:
            lines[-1] = longer
    return lines


def combo_box(p: QPainter | None, x: float, y: float, title: str, texts: tuple[str, ...] | list[str]) -> tuple[float, float]:
    """The box of a hive combo with its name and what it does, as big as at 150% scaling. Gives its width and height.

    Without a painter it only measures.
    """
    metrics = QFontMetricsF(game_font("bold", 100))
    blocks = [lines_of(text, 22, 416) for text in texts]
    widest = max([metrics.horizontalAdvance(f'"{title}"') * 0.27] + [metrics.horizontalAdvance(l) * 0.22 for b in blocks for l in b])
    wide, high = max(230.0, min(460.0, widest + 48)), 60 + sum(41 + 27 * (len(block) - 1) for block in blocks)
    if p is None:
        return wide, high
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor("#D2E6F3"))
    p.drawRoundedRect(QRectF(x, y, wide, high), 9, 9)
    p.setBrush(QColor("#343E48"))
    p.drawRoundedRect(QRectF(x + 11, y + 11, wide - 22, 39), 6, 6)
    write(p, f'"{title}"', x + wide / 2, y + 30, 27, "#FFEA7A", "bold", room=wide - 40, edge="#0C0C0C", thick=4)
    top = y + 56
    for block in blocks:
        box = QRectF(x + 11, top, wide - 22, 34 + 27 * (len(block) - 1))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#B4C5D0"))
        p.drawRoundedRect(box, 6, 6)
        for i, text in enumerate(block):
            write(p, text, x + wide / 2, top + 17 + 27 * i, 22, "#FFE870", "bold", edge="#8C7A2E", thick=2.6)
        top += box.height() + 7
    return wide, high


def draw_tag(p: QPainter, corner: QPointF, tag: str, size: float = 1) -> None:
    """A label like the one below the picture of a beequip. In winter most of those have one that says Beesmas."""
    festive = tag == "Beesmas"
    wide = 117 if festive else min(210, 24 + 12 * len(tag))
    p.save()
    p.translate(corner)
    p.scale(size, size)
    p.setPen(Qt.PenStyle.NoPen)
    for high, colour in ((34, "#813030" if festive else "#75828B"), (32, "#DC5C5C" if festive else "#8F9DA5")):
        p.setBrush(QColor(colour))
        p.drawRoundedRect(QRectF(0, 0, wide, high), 5, 5)
    if festive:
        write(p, tag, 26, 16.5, 18.2, "#6BF37F", side="left")
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#6B4226"))
        p.drawRect(QRectF(10, 22, 4, 5))
        p.setBrush(QColor("#2F7D3B"))
        for top, half, down in ((7, 4, 13), (10, 6, 18), (14, 8, 23)):
            p.drawPolygon(QPolygonF([QPointF(12, top), QPointF(12 + half, down), QPointF(12 - half, down)]))
        p.setBrush(QColor("#FFD84A"))
        p.drawEllipse(QPointF(12, 7), 2, 2)
    else:
        write(p, tag, wide / 2, 16, 21, "white", room=wide - 16)
    p.restore()
