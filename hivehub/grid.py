"""Cards in straight rows, and a page for them with a field to search in. They can be in groups with a bar above them.

Every card is drawn once, and then stays in memory as a picture. So scrolling only has to put pictures in their place, and
can go as fast as the screen shows them. The cards that you can't see yet are drawn when there is nothing else to do, so that
they are ready before you get there. Of a page that you haven't opened yet, those are only the first ones.
"""
from __future__ import annotations

import math
import time
from typing import NamedTuple

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPixmap
from PySide6.QtWidgets import QAbstractScrollArea, QFrame, QVBoxLayout, QWidget

from . import theme
from .draw import paper, round_pen, write
from .widgets import Glide, Panel, Search


class Group(NamedTuple):
    """Cards that belong together. With a name there is a bar above them, also when there are no cards."""

    items: list
    name: str = ""


class Grid(QAbstractScrollArea):
    """`cards` knows how a card looks:

    WIDE, GAP: the smallest width of a column, and the room between two of them
    narrow(item, wide): only for cards that don't always need a whole column, how wide one of this kind is at least. So there are more of
    them next to each other, and those also fill the row. All cards in a group are of the same kind
    height(item, wide): how high the place for a card is. A row is as high as its highest place
    size(item, wide): how big the card itself is. It hangs in the middle of that place
    draw(p, item, wide, high, over): draws a card of that size. `over` is empty when the mouse is not on it
    parts(item, wide, high): only for cards with buttons on them, the name and the place of each. `over` is one of those names then,
    with an ! behind it as long as you hold that button down
    """

    BETWEEN = 40  # the room between two groups
    BAR = 38  # how high the bar with the name of a group is
    BELOW, SLIGHT = 10, 8  # the room between that and its cards, and between two bars when the first one has no cards
    WORDS = 90  # the room for the words when there are no cards
    EDGE = 4  # the room around cards that you can click, for the white line around the chosen one
    AHEAD = 300  # so many cards are drawn before you see them. Of a full Market all of them would need a lot of memory

    picked = Signal(object)  # the item that you clicked. A click next to them does nothing, so what is open stays open
    pressed = Signal(object, str)  # the item with the button that you clicked, and the name of that

    def __init__(self, cards, choosing: bool = False) -> None:
        """With `choosing` you can click on the cards."""
        super().__init__()
        self.cards, self.back = cards, QColor(theme.INSIDE)
        self.items: list = []
        self.words = ""  # what it says when there are no cards
        self.places: list[QRectF] = []  # where every card is, from the top of the list
        self.bars: list[tuple[QRectF, Group]] = []  # the names of the groups
        self.wide, self._ratio = 0.0, 1.0  # how wide a column is, and the display scaling
        self._groups: list[Group] = []
        self.chosen = None  # the item that you clicked last
        self._over = -1, ""  # the number of the card below the mouse, and which button on it
        self._mouse: QPointF | None = None
        self._down: tuple[int, str] | None = None  # the button that you hold down
        self._drawn: dict = {}  # the pictures of the cards and the bars
        self._todo: list[int] = []
        self._idle = QTimer(self, interval=0)
        self._idle.timeout.connect(self._draw_ahead)

        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.viewport().setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)
        self._bar = self.verticalScrollBar()  # it goes in pixels of the screen, so that it never has to be rounded
        self._glide = Glide(self._bar)
        self._choosing = choosing
        self.viewport().setMouseTracking(choosing)

    # ---------------------------------------------------------- where everything is

    def put(self, groups: list[Group], words: str) -> None:
        """Show these cards. `words` is what it says when there are none."""
        self._groups, self.words, self._down = [group for group in groups if group.items or group.name], words, None
        self.items = [item for group in self._groups for item in group.items]
        self._glide.stop()
        self._arrange()
        self._bar.setValue(0)

    def resizeEvent(self, _) -> None:
        self._arrange()

    def showEvent(self, _) -> None:
        self._idle.start()

    def _arrange(self) -> None:
        """In rows from left to right."""
        edge, gap = self.EDGE if self._choosing else 0, self.cards.GAP
        self._ratio = self._glide.fine = ratio = self.devicePixelRatioF()
        room = self.width() - self._bar.sizeHint().width() - 2 * edge  # also without a bar
        across, self.wide = self._fit(self.cards.WIDE, room)
        whole = across * (self.wide + gap) - gap
        top, self.places, self.bars, self._over = float(edge), [], [], (-1, "")
        for above, group in zip([None, *self._groups], self._groups):
            if above:
                top += self.BETWEEN - gap if above.items else self.SLIGHT - self.BELOW
            if group.name:
                self.bars.append((self._snap(QRectF(edge, top, whole, self.BAR)), group))
                top += self.BAR + self.BELOW
            narrow = hasattr(self.cards, "narrow") and group.items
            across, wide = self._fit(self.cards.narrow(group.items[0], self.wide) if narrow else self.wide, whole)
            lefts = [edge + i * (whole + gap) / across for i in range(across)]
            for first in range(0, len(group.items), across):
                row = group.items[first : first + across]
                for left, item in zip(lefts, row):
                    size = self.cards.size(item, wide)
                    self.places.append(self._snap(QRectF(left + (wide - size[0]) / 2, top, *size)))
                top += max(self.cards.height(item, wide) for item in row) + gap
        top += 0 if self.items else self.WORDS
        high = self.viewport().height()
        self._bar.setPageStep(round(high * ratio))
        self._bar.setSingleStep(round(Glide.NOTCH / 3 * ratio))
        self._bar.setRange(0, max(0, math.ceil((top - gap + edge - high) * ratio)))
        self._todo = list(range(min(self.AHEAD, len(self.items))))[::-1]
        self._idle.start()
        self.viewport().update()

    def _fit(self, least: float, room: float) -> tuple[int, float]:
        """How many places of at least that width there are next to each other, and how wide each of them is then. Together they fill
        the room."""
        gap, nearly = self.cards.GAP, 0.001  # dividing can end up just below a whole number
        across = max(1, int((room + gap) / (least + gap) + nearly))
        return across, math.floor((room - gap * (across - 1)) / across * self._ratio + nearly) / self._ratio

    def _snap(self, place: QRectF) -> QRectF:
        """On whole pixels of the screen, so that everything stays sharp."""
        whole = lambda n: math.floor(n * self._ratio + 0.5) / self._ratio
        return QRectF(whole(place.x()), whole(place.y()), whole(place.width()), whole(place.height()))

    @property
    def _shift(self) -> float:
        """How far it's scrolled."""
        return self._bar.value() / self._ratio

    # ---------------------------------------------------------- scrolling

    def wheelEvent(self, event) -> None:
        self._glide.turn(event)

    def scrollContentsBy(self, _, __) -> None:
        self._look_below_mouse()
        self.viewport().update()

    # ---------------------------------------------------------- the mouse

    def choose(self, item) -> None:
        """Mark one of the cards, or none of them."""
        for one in (self.chosen, item):
            self._refresh(self.items.index(one) if one in self.items else -1)
        self.chosen = item

    def seen(self, number: int) -> QRectF | None:
        """Where this card is on the screen now, or None when you don't see it."""
        place = self.places[number].translated(0, -self._shift) if 0 <= number < len(self.places) else QRectF()
        return place if place.intersects(QRectF(self.viewport().rect())) else None

    def reveal(self, item) -> None:
        """Scroll as far as it takes to see this card."""
        place, high = self.places[self.items.index(item)], self.viewport().height()
        self._glide.stop()
        lowest, highest = place.bottom() + self.EDGE - high, place.top() - self.EDGE
        self._bar.setValue(round(min(max(self._shift, lowest), highest) * self._ratio))

    def _refresh(self, number: int) -> None:
        """Draw one card again."""
        if 0 <= number < len(self.places):
            self.viewport().update(self.places[number].translated(0, -self._shift).adjusted(-3, -3, 3, 3).toAlignedRect())

    def _at(self, place: QPointF) -> tuple[int, str]:
        """The number of the card there, and which part of it that is. A card without buttons is one part."""
        place = place + QPointF(0, self._shift)
        number = next((i for i, box in enumerate(self.places) if box.contains(place)), -1)
        if number < 0 or not hasattr(self.cards, "parts"):
            return number, "all" * (number >= 0)
        box = self.places[number]
        parts = self.cards.parts(self.items[number], box.width(), box.height())
        return number, next((name for name, where in parts if where.contains(place - box.topLeft())), "")

    def _look_below_mouse(self) -> None:
        over = self._at(self._mouse) if self._choosing and self._mouse else (-1, "")
        if over != self._over:
            self._refresh(self._over[0])
            self._refresh(over[0])
            self._over = over
            self.viewport().setCursor(Qt.CursorShape.PointingHandCursor if over[1] else Qt.CursorShape.ArrowCursor)

    def mouseMoveEvent(self, event) -> None:
        self._mouse = event.position()
        self._look_below_mouse()

    def leaveEvent(self, _) -> None:
        self._mouse = None
        self._look_below_mouse()

    def mousePressEvent(self, event) -> None:
        if self._choosing and event.button() == Qt.MouseButton.LeftButton:
            number, part = self._at(event.position())
            if number >= 0 and not hasattr(self.cards, "parts"):
                self.picked.emit(self.items[number])
            elif part:
                self._down = number, part
                self._refresh(number)

    def mouseReleaseEvent(self, event) -> None:
        """A button does something when you let go of it, just like every other button."""
        down, self._down = self._down, None
        if down:
            self._refresh(down[0])
            if self._at(event.position()) == down:
                self.pressed.emit(self.items[down[0]], down[1])

    # ---------------------------------------------------------- drawing

    def _picture(self, key, place: QRectF, draw) -> QPixmap:
        """What draw(p) draws at this size, together with what is behind it. That goes a lot faster than something see-through."""
        found, wide, high = self._drawn.get(key), round(place.width() * self._ratio), round(place.height() * self._ratio)
        if found is None or (found.width(), found.height(), found.devicePixelRatio()) != (wide, high, self._ratio):
            found, p = paper(place.width(), place.height(), self._ratio, self.back)
            draw(p)
            p.end()
            self._drawn[key] = found
        return found

    def forget(self) -> None:
        """The pictures of the cards that aren't there anymore. In the Market there are other ones all the time."""
        there = set(self.items)
        self._drawn = {key: one for key, one in self._drawn.items() if isinstance(key, str) or key[0] in there}

    def _card(self, number: int, over: str = "") -> QPixmap:
        item, place = self.items[number], self.places[number]
        return self._picture((item, over), place, lambda p: self.cards.draw(p, item, place.width(), place.height(), over))

    def rest(self, seconds: float) -> None:
        """Don't draw ahead for so long, because something else has to go smoothly now."""
        self._idle.setInterval(round(1000 * seconds))

    def _draw_ahead(self) -> None:
        if self._idle.interval():
            self._idle.setInterval(0)
        until = time.perf_counter() + 0.004
        far = math.inf if self.isVisible() else self.viewport().height()
        while self._todo and self.places[self._todo[-1]].top() < far:
            self._card(self._todo.pop())
            if time.perf_counter() > until:
                return
        self._idle.stop()

    def paintEvent(self, event) -> None:
        if self.devicePixelRatioF() != self._ratio:  # it went to another screen
            self._arrange()
        p, seen = QPainter(self.viewport()), QRectF(event.rect()).translated(0, self._shift)
        p.fillRect(event.rect(), self.back)
        corner = p.deviceTransform().map(QPointF(0, 0))  # with a scaling of 125% this can be half a pixel
        p.translate((round(corner.x()) - corner.x()) / self._ratio, (round(corner.y()) - corner.y()) / self._ratio - self._shift)
        for place, group in self.bars:
            if place.intersects(seen):
                p.drawPixmap(place.topLeft(), self._picture(group.name, place, lambda q, group=group, place=place: self._draw_bar(q, place, group)))
        for number, place in enumerate(self.places):
            if place.intersects(seen):
                over = self._over[1] if number == self._over[0] else ""
                p.drawPixmap(place.topLeft(), self._card(number, over + "!" * (over != "" and self._down == self._over)))
        if not self.items:  # in the middle of what is left
            above = self.bars[-1][0].bottom() if self.bars else 0
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            y = (above + max(self.viewport().height(), above + self.WORDS)) / 2
            write(p, self.words, self.viewport().width() / 2, y, 21, theme.SOFT, room=self.viewport().width() - 20)
        if self.chosen in self.items:
            self._draw_line(p, self.places[self.items.index(self.chosen)])

    @staticmethod
    def _draw_line(p: QPainter, place: QRectF) -> None:
        """Around the chosen card, like around the bee that you clicked in the hive."""
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setBrush(Qt.BrushStyle.NoBrush)
        for colour, width in ((theme.INK, 5), ("white", 3)):
            p.setPen(round_pen(colour, width))
            p.drawRoundedRect(place.adjusted(1, 1, -1, -1), 5, 5)

    @staticmethod
    def _draw_bar(p: QPainter, place: QRectF, group: Group) -> None:
        """The name of a group, like Cub Skins and Hive Skins in the Sticker Index of the game."""
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(theme.GROUP))
        p.drawRoundedRect(QRectF(0, 0, place.width(), place.height()), 6, 6)
        x, y, room, size = place.width() / 2, place.height() / 2, place.width() - 40, place.height() * 24 / 38
        write(p, group.name, x, y + size / 16, size, theme.INK, room=room, edge=theme.INK, thick=size * 5.5 / 24)  # its shadow
        write(p, group.name, x, y, size, "white", room=room, edge=theme.INK, thick=size * 5 / 24)


class Page(QWidget):
    """A page with cards. The field to search in them is next to the tabs, see Section."""

    NOTHING = ""  # what it says when there is nothing to search in

    def __init__(self, hint: str, grid: Grid, fill: str, inside: QWidget | None = None) -> None:
        """`fill` is the colour of its tab. `inside` is what is on the page, when that is more than only the cards."""
        super().__init__()
        self.grid = grid
        self.search = Search(hint)
        self.search.changed.connect(self.refresh)
        self.panel = Panel(inside or grid, 14, fill, theme.INSIDE)
        self._old = True  # whether it has to be filled again before you see it
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.addWidget(self.panel)

    def groups(self, words: list[str]) -> list[Group]:
        """The cards with all of these words."""
        raise NotImplementedError

    def showEvent(self, _) -> None:
        self.prepare()

    def prepare(self) -> None:
        """Before you open it, so that its first cards are already there then."""
        if self._old:
            self.refresh()
            self.grid.forget()

    def renew(self) -> None:
        """There is something else to show. It stays where it was scrolled to."""
        self._old = True
        if self.isVisible():
            bar = self.grid.verticalScrollBar()
            far = bar.value()
            self.prepare()
            bar.setValue(far)

    def refresh(self) -> None:
        self._old = False
        words = self.search.entry.text().lower().split()
        self.grid.put(self.groups(words), f"Nothing found for \u201c{' '.join(words)}\u201d." if words else self.NOTHING)
