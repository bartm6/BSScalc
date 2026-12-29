"""Cards in straight rows, in groups that each have a bar with their name above them. Every card in a row is equally high.

Scrolling only has to put pictures in their place: the parts of a card are drawn once and stay in memory. The cards that
you can't see yet are drawn when there is nothing else to do, so that they are ready before you get there.
"""
from __future__ import annotations

import math
import time
from typing import NamedTuple

from PySide6.QtCore import QEasingCurve, QPointF, QPropertyAnimation, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPixmap
from PySide6.QtWidgets import QAbstractScrollArea, QFrame

from . import theme
from .draw import draw_tag, write

GAP, BETWEEN = 10, 40  # the room between two cards, and between two groups
BAR = 38  # how high the bar with the name of a group is
NOTCH = 110  # so far it scrolls for one notch of the mouse wheel


class Group(NamedTuple):
    """Cards that belong together, with a bar above them. The ones that you use in your own hive have their own colour."""

    name: str
    items: list
    yours: bool = False
    tag: str = ""  # a label at the left side of that bar


def paper(wide: float, high: float, ratio: float) -> tuple[QPixmap, QPainter]:
    """Something to draw a part of a card on. `ratio` is the display scaling."""
    drawn = QPixmap(max(1, round(wide * ratio)), max(1, round(high * ratio)))
    drawn.setDevicePixelRatio(ratio)
    drawn.fill(Qt.GlobalColor.transparent)
    p = QPainter(drawn)
    p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
    return drawn, p


def around(middle: QPointF, part: QPixmap) -> tuple[QPointF, QPixmap]:
    """Where a picture has to be for this middle. On whole pixels, so that it stays sharp."""
    ratio = part.devicePixelRatio()
    corner = middle * ratio - QPointF(part.width() / 2, part.height() / 2)
    return QPointF(round(corner.x()) / ratio, round(corner.y()) / ratio), part


class Grid(QAbstractScrollArea):
    """`cards` knows how a card looks:

    WIDE: the smallest width of a card
    height(item, wide): how high it has to be
    boxes(p, item, place, yours): draws the boxes of a card
    parts(item, wide, ratio): the pictures on them, each with its place on the card. `ratio` is the display scaling
    """

    def __init__(self, cards, back: str) -> None:
        super().__init__()
        self.cards, self.back = cards, QColor(back)
        self.items: list = []
        self.words = ""  # what it says when there are no cards
        self.places: list[QRectF] = []  # where every card is, from the top of the list
        self.bars: list[tuple[QRectF, Group]] = []  # the names of the groups
        self.wide, self._ratio = 0.0, 0.0
        self._groups: list[Group] = []
        self._yours = 0  # so many of the cards are your own. Those come first
        self._parts: dict = {}
        self._todo: list = []
        self._idle = QTimer(self, interval=0)
        self._idle.timeout.connect(self._draw_ahead)

        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.viewport().setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)  # so scrolling can move what is already there
        self._bar = self.verticalScrollBar()
        self._bar.setSingleStep(NOTCH // 3)
        self._bar.sliderPressed.connect(lambda: self._glide.stop())
        self._glide = QPropertyAnimation(self._bar, b"value", self, duration=190, easingCurve=QEasingCurve.Type.OutCubic)

    # ---------------------------------------------------------- where everything is

    def put(self, groups: list[Group], words: str) -> None:
        """Show these cards. `words` is what it says when there are none."""
        self._groups, self.words = [group for group in groups if group.items], words
        self.items = [item for group in self._groups for item in group.items]
        self._yours = sum(len(group.items) for group in self._groups if group.yours)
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
        ratio, room = self.devicePixelRatioF(), self.width() - self._bar.sizeHint().width()  # also when there is no bar
        across = max(1, int((room + GAP) // (self.cards.WIDE + GAP)))
        wide = math.floor((room - GAP * (across - 1)) / across * ratio) / ratio
        if (wide, ratio) != (self.wide, self._ratio):
            self.wide, self._ratio = wide, ratio
            self._parts.clear()
        columns = [self._snap(i * (wide + GAP)) for i in range(across)]
        top, self.places, self.bars = 0.0, [], []
        for group in self._groups:
            top += BETWEEN - GAP if self.bars else 0
            self.bars.append((QRectF(0, self._snap(top), columns[-1] + wide, BAR), group))
            top += BAR + GAP
            for first in range(0, len(group.items), across):
                row = group.items[first : first + across]
                high = max(self.cards.height(item, wide) for item in row)
                self.places += [QRectF(left, self._snap(top), wide, self._snap(high)) for left, _ in zip(columns, row)]
                top += high + GAP
        self._bar.setPageStep(self.viewport().height())
        self._bar.setRange(0, max(0, math.ceil(top - GAP) - self.viewport().height()))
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
        turn = event.angleDelta().y()
        if not event.pixelDelta().isNull() or not turn:  # a touchpad already moves smoothly
            super().wheelEvent(event)
            return
        gliding = self._glide.state() == QPropertyAnimation.State.Running
        self._scroll_to((self._glide.endValue() if gliding else self._bar.value()) - turn / 120 * NOTCH)
        event.accept()

    def _scroll_to(self, value: float) -> None:
        """Smoothly, instead of in steps."""
        self._glide.stop()
        self._glide.setStartValue(self._bar.value())
        self._glide.setEndValue(round(min(self._bar.maximum(), max(0, value))))
        self._glide.start()

    def scrollContentsBy(self, across: int, down: int) -> None:
        self.viewport().scroll(across, down)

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
                self.cards.boxes(p, item, place, i < self._yours)
                for at, part in self._parts_of(item):
                    p.drawPixmap(place.topLeft() + at, part)

    def _draw_bar(self, p: QPainter, place: QRectF, group: Group) -> None:
        """The name of a group, like Cub Skins and Hive Skins in the Sticker Index of the game."""
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(theme.YOURS if group.yours else theme.OTHERS))
        p.drawRoundedRect(place, 6, 6)
        middle, room = place.center(), place.width() - 300
        write(p, group.name, middle.x(), middle.y() + 1.5, 24, theme.INK, room=room, edge=theme.INK, thick=5.5)  # its shadow
        write(p, group.name, middle.x(), middle.y(), 24, "white", room=room, edge=theme.INK, thick=5)
        write(p, str(len(group.items)), place.right() - 16, middle.y(), 18, theme.INK, side="right")
        if group.tag:
            draw_tag(p, QPointF(place.left() + 11, middle.y() - 12), group.tag, 0.72)
