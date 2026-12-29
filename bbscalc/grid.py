"""Cards in straight rows. They can be in groups with a bar above them. Every card in a row is equally high.

Scrolling only has to put pictures in their place: the parts of a card are drawn once and stay in memory. The cards that
you can't see yet are drawn when there is nothing else to do, so that they are ready before you get there.
"""
from __future__ import annotations

import math
import time
from typing import NamedTuple

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPixmap
from PySide6.QtWidgets import QAbstractScrollArea, QFrame

from . import theme
from .draw import write
from .widgets import Glide

BETWEEN = 40  # the room between two groups
BAR = 38  # how high the bar with the name of a group is


class Group(NamedTuple):
    """Cards that belong together. With a name there is a bar above them."""

    items: list
    name: str = ""


def around(middle: QPointF, part: QPixmap) -> tuple[QPointF, QPixmap]:
    """Where a picture has to be for this middle. On whole pixels, so that it stays sharp."""
    ratio = part.devicePixelRatio()
    corner = middle * ratio - QPointF(part.width() / 2, part.height() / 2)
    return QPointF(round(corner.x()) / ratio, round(corner.y()) / ratio), part


class Grid(QAbstractScrollArea):
    """`cards` knows how a card looks:

    WIDE, GAP: the smallest width of a card, and the room between two of them
    height(item, wide): how high it has to be
    boxes(p, item, place, look): draws the boxes of a card. `look` is "over" with the mouse on it, "chosen", or ""
    parts(item, wide, ratio): the pictures on them, each with its place on the card. `ratio` is the display scaling
    """

    picked = Signal(object)  # the item that you clicked, or None next to them

    def __init__(self, cards, back: str, choosing: bool = False) -> None:
        """With `choosing` you can click on the cards."""
        super().__init__()
        self.cards, self.back = cards, QColor(back)
        self.items: list = []
        self.words = ""  # what it says when there are no cards
        self.places: list[QRectF] = []  # where every card is, from the top of the list
        self.bars: list[tuple[QRectF, Group]] = []  # the names of the groups
        self.wide, self._ratio = 0.0, 0.0
        self._groups: list[Group] = []
        self.chosen = None  # the item that you clicked last
        self._over = -1  # the number of the card below the mouse
        self._parts: dict = {}
        self._todo: list = []
        self._idle = QTimer(self, interval=0)
        self._idle.timeout.connect(self._draw_ahead)

        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.viewport().setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)  # so scrolling can move what is already there
        self._bar = self.verticalScrollBar()
        self._bar.setSingleStep(Glide.NOTCH // 3)
        self._glide = Glide(self._bar)
        self._choosing = choosing
        self.viewport().setMouseTracking(choosing)

    # ---------------------------------------------------------- where everything is

    def put(self, groups: list[Group], words: str) -> None:
        """Show these cards. `words` is what it says when there are none."""
        self._groups, self.words = [group for group in groups if group.items], words
        self.items = [item for group in self._groups for item in group.items]
        self._glide.stop()
        self._arrange()
        self._bar.setValue(0)

    def resizeEvent(self, _) -> None:
        self._arrange()

    def showEvent(self, _) -> None:
        self._idle.start()

    def hideEvent(self, _) -> None:
        self._idle.stop()  # the page that you look at now goes first

    def _arrange(self) -> None:
        """In rows from left to right. A row is as high as its highest card."""
        ratio, room, gap = self.devicePixelRatioF(), self.width() - self._bar.sizeHint().width(), self.cards.GAP  # also without a bar
        across = max(1, int((room + gap) // (self.cards.WIDE + gap)))
        wide = math.floor((room - gap * (across - 1)) / across * ratio) / ratio
        if (wide, ratio) != (self.wide, self._ratio):
            self.wide, self._ratio = wide, ratio
            self._parts.clear()
        columns = [self._snap(i * (wide + gap)) for i in range(across)]
        top, self.places, self.bars, self._over = 0.0, [], [], -1
        for group in self._groups:
            top += BETWEEN - gap if self.places else 0
            if group.name:
                self.bars.append((QRectF(0, self._snap(top), columns[-1] + wide, BAR), group))
                top += BAR + 10
            for first in range(0, len(group.items), across):
                row = group.items[first : first + across]
                high = max(self.cards.height(item, wide) for item in row)
                self.places += [QRectF(left, self._snap(top), wide, self._snap(high)) for left, _ in zip(columns, row)]
                top += high + gap
        self._bar.setPageStep(self.viewport().height())
        self._bar.setRange(0, max(0, math.ceil(top - gap) - self.viewport().height()))
        self._todo = [item for item in reversed(self.items) if item not in self._parts]
        if self.isVisible():
            self._idle.start()
        self.viewport().update()

    def _snap(self, place: float) -> float:
        """The nearest whole pixel of the screen, so that everything stays sharp."""
        return math.floor(place * self._ratio + 0.5) / self._ratio

    @property
    def _shift(self) -> float:
        """How far it's scrolled."""
        return self._snap(self._bar.value())

    # ---------------------------------------------------------- scrolling

    def wheelEvent(self, event) -> None:
        self._glide.turn(event)

    def scrollContentsBy(self, across: int, down: int) -> None:
        self._point_at(-1)
        self.viewport().scroll(across, down)

    # ---------------------------------------------------------- the mouse

    def choose(self, item) -> None:
        """Mark one of the cards, or none of them."""
        self.chosen = item
        self.viewport().update()

    def _at(self, place: QPointF) -> int:
        """The number of the card there."""
        place = place + QPointF(0, self._shift)
        return next((i for i, box in enumerate(self.places) if box.contains(place)), -1)

    def _point_at(self, number: int) -> None:
        if number != self._over:
            self._over = number
            self.viewport().setCursor(Qt.CursorShape.PointingHandCursor if number >= 0 else Qt.CursorShape.ArrowCursor)
            self.viewport().update()

    def mouseMoveEvent(self, event) -> None:
        self._point_at(self._at(event.position()) if self._choosing else -1)

    def leaveEvent(self, _) -> None:
        self._point_at(-1)

    def mousePressEvent(self, event) -> None:
        if self._choosing and event.button() == Qt.MouseButton.LeftButton:
            number = self._at(event.position())
            self.picked.emit(self.items[number] if number >= 0 else None)

    # ---------------------------------------------------------- drawing

    def _parts_of(self, item) -> list[tuple[QPointF, QPixmap]]:
        if item not in self._parts:
            self._parts[item] = self.cards.parts(item, self.wide, self._ratio)
        return self._parts[item]

    def _draw_ahead(self) -> None:
        until = time.perf_counter() + 0.004
        while self._todo and time.perf_counter() < until:
            self._parts_of(self._todo.pop())
        if not self._todo:
            self._idle.stop()

    def paintEvent(self, event) -> None:
        if self.devicePixelRatioF() != self._ratio:  # it went to another screen
            self._arrange()
        p, seen = QPainter(self.viewport()), QRectF(event.rect()).translated(0, self._shift)
        p.fillRect(event.rect(), self.back)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if not self.items:
            write(p, self.words, self.viewport().width() / 2, self.viewport().height() / 2, 21, theme.SOFT, room=self.viewport().width() - 20)
            return
        corner = p.deviceTransform().map(QPointF(0, 0))  # with a scaling of 125% this can be half a pixel
        p.translate((round(corner.x()) - corner.x()) / self._ratio, (round(corner.y()) - corner.y()) / self._ratio - self._shift)
        for place, group in self.bars:
            if place.intersects(seen):
                self._draw_bar(p, place, group)
        for i, (item, place) in enumerate(zip(self.items, self.places)):
            if place.intersects(seen):
                self.cards.boxes(p, item, place, "chosen" if item is self.chosen else "over" if i == self._over else "")
                for at, part in self._parts_of(item):
                    p.drawPixmap(place.topLeft() + at, part)

    def _draw_bar(self, p: QPainter, place: QRectF, group: Group) -> None:
        """The name of a group, like Cub Skins and Hive Skins in the Sticker Index of the game."""
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(theme.GROUP))
        p.drawRoundedRect(place, 6, 6)
        middle, room = place.center(), place.width() - 40
        write(p, group.name, middle.x(), middle.y() + 1.5, 24, theme.INK, room=room, edge=theme.INK, thick=5.5)  # its shadow
        write(p, group.name, middle.x(), middle.y(), 24, "white", room=room, edge=theme.INK, thick=5)
