"""The message about a trade, at the right side on top of the game. So you see it at once, also when HiveHub itself is behind it.
When there is more than one, there is a list of them above it. A click on one of those shows that one.

It never takes the keyboard away from the game. When the game isn't open, it's at the same place on the screen.
"""
from __future__ import annotations

import math
import time
from typing import NamedTuple, Sequence

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QCursor, QGuiApplication, QPainter

from . import theme
from .cards import BEHIND, RED, Card, blend, fill_box, framed, written
from .draw import draw_stars, lines_of, picture, put_picture, round_pen, write
from .market import Offer, Part, draw_monitor, draw_potential, draw_thing, draw_who, potential_wide
from .theme import BOX, CARD_OVER, INK, SOFT
from .widgets import wide_of


class Says(NamedTuple):
    """What is in the message."""

    title: str
    words: str = ""
    buttons: tuple[tuple[str, str, str], ...] = ()  # for every button its part, what is on it and how it looks
    goods: Offer | None = None  # what is sold, and for how much
    selling: bool = False  # whether that is what you give, and not what you get
    who: str = ""
    online: bool = False
    rep: int = 0
    instead_of: tuple[Part, ...] = ()  # the price that it was, when they offer another one
    until: float | None = None  # when something has to be done in time
    whole: float = 1.0  # and how many seconds there are for that, so that it's known how full the bar is


class Line(NamedTuple):
    """A message in the list."""

    title: str
    words: str = ""
    item: str = ""  # what it's about
    online: bool = False
    until: float | None = None


def _left(until: float) -> float:
    """Seconds."""
    return max(0.0, until - time.time())


def _clock(until: float) -> str:
    left = math.ceil(_left(until))
    return f"{left // 60}:{left % 60:02}"


class Popup(Card):
    WIDE, SIDE = 461, 205  # of the message, and of what one of you gives
    ON_SCREEN, EDGE, HOW_HIGH = 340, 14, 0.3  # how wide it is at 100%, how far from the edge, and how far down
    WORDS, HEAD, LINE, BONUS = 24, 36, 34, 25  # from line to line, the top of a box, one thing of the price, and one bonus
    OLD, GONE, THROUGH = "#8796A1", 0.55, "#E2382C"  # the words, the icons and the line through a price that isn't it anymore
    TOP, ROW, SHOWS, MORE = 52, 56, 5, 26  # of the list: its title, one of the messages, so many of those, and that there are more
    HURRY = 20  # with so many seconds left the time is red

    def __init__(self, game) -> None:
        super().__init__(None)
        kind = Qt.WindowType
        self.setWindowFlags(kind.FramelessWindowHint | kind.WindowStaysOnTopHint | kind.Tool | kind.WindowDoesNotAcceptFocus | kind.NoDropShadowWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self._game = game
        self.says: Says | None = None
        self.lines: list[Line] = []  # all messages, when there is more than one
        self.at = 0  # the one of those that you see below it
        self._from = 0  # the first one that shows, when there are too many
        self._again = QTimer(self, interval=1000)  # the game can go to another place, or come in front of it
        self._again.timeout.connect(self._place)
        self._tick = QTimer(self, interval=200)
        self._tick.timeout.connect(self.update)

    def say(self, says: Says | None, busy: bool = False, lines: Sequence[Line] = (), at: int = 0) -> None:
        """Without anything to say it goes away. While it's busy, the buttons don't work. `lines` is the list, and `at` is which
        one of those this is."""
        if says is None:
            self.says, self.lines = None, []
            self._again.stop()
            self._tick.stop()
            self.hide()
            return
        if (says, busy, list(lines), at) == (self.says, self.values.get("Busy"), self.lines, self.at) and self.isVisible():
            return
        if says != self.says:
            self._down = ""  # a button that you hold down belongs to the message before it
        if at != self.at or len(lines) != len(self.lines):  # so that you see which one it is
            self._from = max(at - self.SHOWS + 1, min(self._from, at))
        self.says, self.lines, self.at = says, list(lines), at
        self._scroll(0)
        self.setAccessibleName(f"{says.title}. {says.words}")
        self.put({"Busy": busy})
        if any(one.until for one in (says, *lines)):
            self._tick.start()
        else:
            self._tick.stop()
        self._place()
        self.show()
        self._place()  # Windows only accepts everything once it shows
        self._again.start()

    # ---------------------------------------------------------- where it is

    def _place(self) -> None:
        wide, high = self.room()
        if self._game.find() and not self._game.minimised():
            _, _, width, height = self._game.area()
            k = min(self.ON_SCREEN * self._game.scale(), width * 0.45, height * 0.9 * wide / high) / wide
            top = max(0, min(height * self.HOW_HIGH, height - high * k - 10))
            left = width - wide * k - self.EDGE * self._game.scale()
            self._game.cover(int(self.winId()), round(left), round(top), round(wide * k), round(high * k), hidden=False)
            return
        area = (QGuiApplication.screenAt(QCursor.pos()) or self.screen()).availableGeometry()  # where your mouse is
        k = min(self.ON_SCREEN, area.width() * 0.45, area.height() * 0.9 * wide / high) / wide
        top = min(area.height() * self.HOW_HIGH, area.height() - high * k - 10)
        self.setGeometry(round(area.right() - wide * k - self.EDGE), round(area.top() + top), round(wide * k), round(high * k))

    def resizeEvent(self, _) -> None:
        self._k = self.width() / self.WIDE

    # ---------------------------------------------------------- the list

    def _scroll(self, steps: int) -> None:
        self._from = max(0, min(self._from + steps, len(self.lines) - self.SHOWS))
        self.update()

    def more(self) -> None:
        """The next ones. After the last ones it starts again."""
        self._from = self._from + self.SHOWS if self._from + self.SHOWS < len(self.lines) else 0
        self._scroll(0)

    def wheelEvent(self, event) -> None:
        if self.lines and event.angleDelta().y():
            self._scroll(-1 if event.angleDelta().y() > 0 else 1)

    def _list_high(self) -> float:
        many = len(self.lines)
        return self.TOP + self.ROW * min(many, self.SHOWS) + self.MORE * (many > self.SHOWS) + 8 if many else 0

    def _draw_list(self, p: QPainter) -> None:
        high, many = self._list_high(), len(self.lines)
        framed(p, QRectF(0, 0, self.WIDE, high + 3), theme.EDGE, theme.MENU)
        fill_box(p, QRectF(3, 3, self.WIDE - 6, 40), theme.OLIVE)
        write(p, f"Your trades ({many})", self.WIDE / 2, 23.5, 24, "white", room=421, edge="#D03A3620", thick=3)
        shown = range(self._from, min(many, self._from + self.SHOWS))
        for i in shown:
            self._draw_line(p, QRectF(12, self.TOP + self.ROW * (i - self._from), self.WIDE - 24, self.ROW - 6), i)
        if many > self.SHOWS:
            above, below = self._from, many - self._from - self.SHOWS
            words = " and ".join([f"{above} more above"] * (above > 0) + [f"{below} more below"] * (below > 0))
            box = QRectF(12, self.TOP + self.ROW * self.SHOWS - 2, self.WIDE - 24, self.MORE - 2)
            fill_box(p, box, theme.STRIPE if self.spot(p, "more", box) else theme.MENU, 7)
            write(p, words, box.center().x(), box.center().y(), 17, INK)

    def _draw_line(self, p: QPainter, box: QRectF, i: int) -> None:
        line, left, right = self.lines[i], box.left() + 12, box.right() - 12
        on = self.spot(p, f"show:{i}", box)
        fill_box(p, box, theme.YELLOW if i == self.at else CARD_OVER if on else BOX, 9)
        if line.item:
            view = QRectF(box.left() + 5, box.top() + 5, 52, box.height() - 10)
            fill_box(p, view, blend(view, *BEHIND, down=True), 6)
            draw_thing(p, line.item, view.center(), 36)
            left = view.right() + 11
            draw_monitor(p, QPointF(right - 10, box.center().y()), line.online, 22)
            right -= 30
        if line.until:
            time_left = QRectF(right - 56, box.center().y() - 13, 56, 26)
            fill_box(p, time_left, RED if _left(line.until) < self.HURRY else INK, 7)
            write(p, _clock(line.until), time_left.center().x(), time_left.center().y(), 18, "white")
            right = time_left.left() - 8
        write(p, line.title, left, box.center().y() - 11 * bool(line.words), 20, INK, side="left", room=right - left)
        if line.words:
            write(p, line.words, left, box.center().y() + 11.5, 17, SOFT if i != self.at else INK, side="left", room=right - left)

    # ---------------------------------------------------------- how it looks

    def _lines(self) -> list[str]:
        return lines_of(self.says.words, 20, 421, "title") if self.says.words else []

    def _goods_high(self) -> float:
        goods = self.says.goods
        if not goods:
            return 0
        name = 24 * len(lines_of(goods.item, 20, self.SIDE - 20, "title"))
        price = self.LINE * (len(self.says.instead_of) + len(goods.price)) + 6 * bool(self.says.instead_of)
        return max(self.HEAD + 96 + 10 + name + (26 if goods.beequip or goods.amount > 1 else 0), self.HEAD + price) + 10

    def _beequips(self) -> list[tuple[str, tuple[str, ...]]]:
        """What is on every beequip, so that you can compare it with the one in the trade. With only one of them it's clear which
        one that is, so then it has no name."""
        goods = self.says.goods
        found = [(goods.item, goods.bonuses), *((part.name, part.bonuses) for part in goods.wants)] if goods else []
        found = [(name, bonuses) for name, bonuses in found if bonuses]
        return found if len(found) > 1 else [("", bonuses) for _, bonuses in found]

    def _bonuses_high(self, name: str, bonuses: tuple[str, ...]) -> float:
        return 16 + self.BONUS * len(bonuses) + 26 * bool(name)

    def room(self, most: float = math.inf) -> tuple[float, float]:
        beequips = [self._bonuses_high(*one) for one in self._beequips()]
        parts = self.WORDS * len(self._lines()), self._goods_high(), *beequips, 44 * bool(self.says.who), 36 * bool(self.says.until)
        return self.WIDE, self._list_high() + 62 + 14 + sum(high + 12 for high in parts if high) + 54 + 18

    def draw(self, p: QPainter) -> None:
        says, wide, high = self.says, self.WIDE, self.room()[1] - self._list_high()
        if self.lines:
            self._draw_list(p)
            p.translate(0, self._list_high())
        framed(p, QRectF(0, 0, wide, high), theme.EDGE, theme.MENU)
        fill_box(p, QRectF(3, 3, wide - 6, 59), theme.YELLOW)
        write(p, says.title, wide / 2, 33, 29, INK, room=421)
        y = 76.0
        for line in self._lines():
            write(p, line, wide / 2, y + self.WORDS / 2, 20, INK, room=425)
            y += self.WORDS
        y += 12 if says.words else 0
        if says.goods:
            deep = self._goods_high()
            boxes = QRectF(20, y, self.SIDE, deep), QRectF(20 + self.SIDE + 11, y, self.SIDE, deep)
            for box, name in zip(boxes, ("You give:", "You get:")):
                fill_box(p, box, BOX, 14)
                write(p, name, box.left() + 13, box.top() + 20, 20, INK, side="left")
            self._draw_goods(p, boxes[not says.selling], says.goods)
            self._draw_price(p, boxes[says.selling], says)
            y += deep + 12
        for name, bonuses in self._beequips():
            box = QRectF(20, y, 421, self._bonuses_high(name, bonuses))
            fill_box(p, box, "#7C8B96", 14)
            if name:
                write(p, name, 34, y + 21, 20, "white", side="left", room=393, edge=INK, thick=3)
            for i, text in enumerate(bonuses):
                colour, edge, *_ = written(text)
                write(p, text, 34, y + 8 + 26 * bool(name) + self.BONUS * (i + 0.5), 19, colour, "bold", "left", room=393, edge=edge, thick=2.8)
            y += box.height() + 12
        if says.who:
            box = QRectF(20, y, 421, 44)
            fill_box(p, box, BOX, 14)
            draw_who(p, box.left() + 14, box.center().y() + 0.5, says, 20, 421 - 28, says.who)
            y += 56
        if says.until:
            self._draw_time(p, QRectF(20, y, 421, 36), says.until, says.whole)
            y += 48
        busy, many = self.values.get("Busy"), len(says.buttons)
        each = (421 - 10 * (many - 1)) / max(1, many)
        for i, (part, text, look) in enumerate(says.buttons):
            self.deep_button(p, QRectF(20 + (each + 10) * i, y, each, 54), part, text, 23, look, not busy)

    def _draw_time(self, p: QPainter, bar: QRectF, until: float, whole: float) -> None:
        """A bar like in the game, that gets empty."""
        left = _left(until)
        framed(p, bar, "#2C4A38", "#476846", 4)
        part = QRectF(bar.x() + 4, bar.y() + 4, (bar.width() - 8) * min(1, left / whole), bar.height() - 8)
        fill_box(p, part, RED if left < self.HURRY else "#3CFF55")
        write(p, _clock(until), bar.center().x(), bar.center().y(), 23, "white", "bold", edge="#E0303540", thick=4)

    def _draw_goods(self, p: QPainter, box: QRectF, goods: Offer) -> None:
        view = QRectF(box.left() + 13, box.top() + self.HEAD, self.SIDE - 26, 96)
        fill_box(p, view, blend(view, *BEHIND, down=True), 10)
        found = picture("beequips" if goods.beequip else "stickers", goods.item)
        put_picture(p, found, view.center(), min(150, 88 * found.width() / found.height()))
        y = view.bottom() + 10
        for line in lines_of(goods.item, 20, self.SIDE - 20, "title"):
            write(p, line, box.center().x(), y + 12, 20, INK, room=self.SIDE - 16)
            y += 24
        if goods.amount > 1:
            write(p, f"{goods.amount} of them", box.center().x(), y + 12, 18, INK)
        elif goods.beequip:
            draw_stars(p, QPointF(box.center().x() - 2 * 24, y + 12), 24, 10, int(goods.potential or 0))

    def _draw_price(self, p: QPainter, box: QRectF, says: Says) -> None:
        """When it's another price than before, that one is above it, gray and with a red line through it."""
        old = says.instead_of
        for i, part in enumerate((*old, *says.goods.price)):
            gone = i < len(old)
            y, label = box.top() + self.HEAD + self.LINE * (i + 0.5) + 6 * (bool(old) and not gone), potential_wide(part.potential, gone)
            p.setOpacity(self.GONE if gone else 1)
            draw_thing(p, part.name, QPointF(box.left() + 28, y), 32, gray=gone)
            room = self.SIDE - 60 - (label + 6) * bool(label)
            wide = min(room, wide_of(part.words, 18))
            if label:
                fill_box(p, QRectF(box.left() + 55 + wide, y - 10, label + 2, 20), "#B4C5D0", 6)
            draw_potential(p, box.left() + 56 + wide, y, part.potential, gone)
            p.setOpacity(1)
            write(p, part.words, box.left() + 50, y, 18, self.OLD if gone else INK, side="left", room=room)
            if gone:
                p.setPen(round_pen(self.THROUGH, 3))
                p.drawLine(QPointF(box.left() + 9, y), QPointF(box.left() + 55 + wide + (label + 6) * bool(label), y))
