"""Cards in rows, all equally big. The one under the mouse opens to show everything, and a click keeps it open.

Scrolling only has to put pictures in their place: a card is drawn once, in small parts that stay in memory. The cards
that you can't see yet are drawn when there is nothing else to do, so that they are ready before you get there.
"""
from __future__ import annotations

import math
import time

from PySide6.QtCore import QEasingCurve, QEvent, QPointF, QPropertyAnimation, QRectF, Qt, QTimer, QVariantAnimation
from PySide6.QtGui import QColor, QCursor, QPainter
from PySide6.QtWidgets import QAbstractScrollArea, QFrame

from . import theme
from .draw import write

BACK, LINE = "#C4C8CB", "#A3ACB2"  # behind the cards, and between two groups
GAP, BETWEEN = 10, 46  # the room between two cards, and between two groups
NOTCH = 110  # so far it scrolls for one notch of the mouse wheel


class Grid(QAbstractScrollArea):
    """`cards` knows how a card looks:

    WIDE and HIGH: the smallest width, and the height of a closed card
    parts(item, wide, ratio): the pictures that make a closed card, each with its place on it
    height(item, wide): how high it is when it's open
    opened(item, wide, ratio): a picture of the whole open card
    Every item has a name. `ratio` is the display scaling.
    """

    def __init__(self, cards) -> None:
        super().__init__()
        self._cards = cards
        self.items: list = []
        self.words = ""  # what it says when there are no cards
        self.places: list[QRectF] = []  # where every card is, from the top of the list
        self._groups: list[list] = []
        self._lines: list[float] = []  # how high the lines between the groups are
        self._wide, self._ratio = 0.0, 0.0
        self._parts: dict = {}
        self._todo: list = []
        self._idle = QTimer(self, interval=0)
        self._idle.timeout.connect(self._draw_ahead)

        self.kept: set[str] = set()  # the names of the cards that stay open
        self._at: int | None = None  # the card under the mouse
        self._shut: str | None = None  # the one that you just closed. It opens again after the mouse has been somewhere else
        self.over: int | None = None  # the card that is open because the mouse is on it
        self._soon = QTimer(self, interval=60, singleShot=True)  # not for every card that the mouse only passes
        self._soon.timeout.connect(self._open)
        self._rest = QTimer(self, interval=250, singleShot=True)  # nothing opens while it scrolls
        self._rest.timeout.connect(self._look_for_mouse)
        self._grow = QVariantAnimation(self, startValue=0.0, endValue=1.0, duration=130, easingCurve=QEasingCurve.Type.OutCubic)
        self._grow.valueChanged.connect(lambda _: self.viewport().update())

        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.viewport().setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)  # so scrolling can move what is already there
        self.viewport().setMouseTracking(True)
        self._bar = self.verticalScrollBar()
        self._bar.setSingleStep(NOTCH // 3)
        self._bar.sliderPressed.connect(lambda: self._glide.stop())
        self._glide = QPropertyAnimation(self._bar, b"value", self, duration=190, easingCurve=QEasingCurve.Type.OutCubic)

    # ---------------------------------------------------------- where everything is

    def put(self, groups: list[list], words: str) -> None:
        """Show these cards. There is a gap between two groups."""
        self._groups, self.words = [group for group in groups if group], words
        self._enter(None)
        self.items = [item for group in self._groups for item in group]
        self._glide.stop()
        self._arrange()
        self._bar.setValue(0)

    def resizeEvent(self, _) -> None:
        self._arrange()

    def _arrange(self) -> None:
        ratio, room = self.devicePixelRatioF(), self.width() - self._bar.sizeHint().width()  # also when there is no bar
        across = max(1, int((room + GAP) // (self._cards.WIDE + GAP)))
        wide = math.floor((room - GAP * (across - 1)) / across * ratio) / ratio
        if (wide, ratio) != (self._wide, self._ratio):
            self._wide, self._ratio = wide, ratio
            self._parts.clear()
        row = self._cards.HIGH + GAP
        top, self.places, self._lines = 0.0, [], []
        for group in self._groups:
            if self.places:
                self._lines.append(top + BETWEEN / 2 - GAP)
                top += BETWEEN - GAP
            lowest = [top] * across
            for i, item in enumerate(group):
                column = i % across
                high = self._cards.height(item, wide) if item.name in self.kept else self._cards.HIGH
                self.places.append(QRectF(self._snap(column * (wide + GAP)), self._snap(lowest[column]), wide, high))
                lowest[column] += math.ceil((high + GAP) / row) * row  # an open card takes whole rows, so the others stay in line
            top = max(lowest)
        self._bar.setPageStep(self.viewport().height())
        self._bar.setRange(0, max(0, math.ceil(top - GAP) - self.viewport().height()))
        self._todo = [item for item in reversed(self.items) if item not in self._parts]
        self._idle.start()
        self.viewport().update()

    def _snap(self, place: float) -> float:
        """The nearest whole pixel of the screen, so that everything stays sharp."""
        return math.floor(place * self._ratio + 0.5) / self._ratio

    @property
    def _shift(self) -> float:
        """How far it's scrolled."""
        return self._snap(self._bar.value())

    # ---------------------------------------------------------- opening and closing

    def is_open(self, i: int) -> bool:
        return i == self.over or self.items[i].name in self.kept

    def place_of_open(self) -> QRectF:
        """Where the card is that is open because of the mouse. It opens downwards, and moves up when it doesn't fit there."""
        place, grown = self.places[self.over], self._grow.currentValue()
        high = self._cards.height(self.items[self.over], self._wide)
        top = max(self._shift, min(place.top(), self._shift + self.viewport().height() - high))
        top, high = place.top() + (top - place.top()) * grown, place.height() + (high - place.height()) * grown
        return QRectF(place.left(), self._snap(top), place.width(), high)

    def _card_at(self, spot: QPointF) -> int | None:
        spot = spot + QPointF(0, self._shift)
        if self.over is not None and self.place_of_open().contains(spot):
            return self.over
        return next((i for i, place in enumerate(self.places) if place.contains(spot)), None)

    def _enter(self, i: int | None) -> None:
        """The mouse is on another card now, or on none."""
        if i == self._at:
            return
        self._at = i
        self.viewport().setCursor(Qt.CursorShape.ArrowCursor if i is None else Qt.CursorShape.PointingHandCursor)
        self._close()
        if i is None or self.items[i].name != self._shut:
            self._shut = None
            self._soon.start()

    def _open(self) -> None:
        if self._at is None or self.is_open(self._at) or self._rest.isActive():
            return
        self.over = self._at
        self._cards.opened(self.items[self.over], self._wide, self._ratio)  # draw it before it starts to grow
        self._grow.stop()
        self._grow.start()

    def _close(self) -> None:
        self._soon.stop()
        if self.over is not None:
            self.over = None
            self._grow.stop()
            self.viewport().update()

    def _look_for_mouse(self) -> None:
        self._at = None
        if self.viewport().underMouse():
            self._enter(self._card_at(QPointF(self.viewport().mapFromGlobal(QCursor.pos()))))

    def mouseMoveEvent(self, event) -> None:
        self._enter(self._card_at(event.position()))

    def viewportEvent(self, event) -> bool:
        if event.type() in (QEvent.Type.Leave, QEvent.Type.Hide):
            self._enter(None)
        return super().viewportEvent(event)

    def mousePressEvent(self, event) -> None:
        """Keep a card open, or close it again."""
        i = self._card_at(event.position())
        if i is None or event.button() != Qt.MouseButton.LeftButton:
            return
        name, top = self.items[i].name, self.place_of_open().top() if i == self.over else self.places[i].top()
        self.kept ^= {name}
        self._close()
        self._at, self._shut = i, None if name in self.kept else name
        self._arrange()
        if name in self.kept:
            place = self.places[i]
            self._bar.setValue(self._bar.value() + round(place.top() - top))  # it stays where you saw it
            hidden = min(place.bottom() - self._shift - self.viewport().height(), place.top() - self._shift)
            if hidden > 0:
                self._scroll_to(self._bar.value() + math.ceil(hidden))

    mouseDoubleClickEvent = mousePressEvent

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
        self._rest.start()
        if self.over is None:
            self._soon.stop()
            self.viewport().scroll(across, down)
        else:
            self._close()

    # ---------------------------------------------------------- drawing

    def _closed(self, i: int) -> list:
        item = self.items[i]
        if item not in self._parts:
            self._parts[item] = self._cards.parts(item, self._wide, self._ratio)
        return self._parts[item]

    def _draw_ahead(self) -> None:
        until = time.perf_counter() + 0.004
        while self._todo and time.perf_counter() < until:
            item = self._todo.pop()
            if item not in self._parts:
                self._parts[item] = self._cards.parts(item, self._wide, self._ratio)
        if not self._todo:
            self._idle.stop()

    def paintEvent(self, event) -> None:
        if self.devicePixelRatioF() != self._ratio:  # it went to another screen
            self._arrange()
        p, seen = QPainter(self.viewport()), QRectF(event.rect()).translated(0, self._shift)
        p.fillRect(event.rect(), QColor(BACK))
        if not self.items:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            write(p, self.words, self.viewport().width() / 2, self.viewport().height() / 2, 21, theme.SOFT, room=self.viewport().width() - 20)
            return
        corner = p.deviceTransform().map(QPointF(0, 0))  # with a scaling of 125% this can be half a pixel
        p.translate((round(corner.x()) - corner.x()) / self._ratio, (round(corner.y()) - corner.y()) / self._ratio - self._shift)
        for y in self._lines:
            p.fillRect(QRectF(0, self._snap(y), self.viewport().width(), 2), QColor(LINE))
        for i, place in enumerate(self.places):
            if i != self.over and place.intersects(seen):
                if self.items[i].name in self.kept:
                    p.drawPixmap(place.topLeft(), self._cards.opened(self.items[i], self._wide, self._ratio))
                else:
                    for at, part in self._closed(i):
                        p.drawPixmap(place.topLeft() + at, part)
        if self.over is not None:
            self._draw_open(p)

    def _draw_open(self, p: QPainter) -> None:
        """The card under the mouse, on top of the others. While it grows, its bottom edge comes down and shows more of it."""
        place, whole = self.place_of_open(), self._cards.opened(self.items[self.over], self._wide, self._ratio)
        edge, high = 8, whole.deviceIndependentSize().height()
        p.setClipRect(QRectF(place.left(), place.top(), place.width(), place.height() - edge))
        p.drawPixmap(place.topLeft(), whole)
        p.setClipRect(QRectF(place.left(), place.bottom() - edge, place.width(), edge))
        p.drawPixmap(QPointF(place.left(), self._snap(place.bottom() - high)), whole)
