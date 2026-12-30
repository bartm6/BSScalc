"""The message about a trade, on top of the game. So you see it at once, also when HiveHub itself is behind it.

It never takes the keyboard away from the game. When the game isn't open, it's at the same place on the screen.
"""
from __future__ import annotations

import math
from typing import NamedTuple

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QCursor, QGuiApplication, QPainter

from .cards import INK, LIGHT, Card, blend, fill_box, framed, written
from .draw import draw_star, lines_of, picture, put_picture, write
from .market import Offer, draw_dot, draw_potential, draw_rep, draw_thing, potential_wide, rep_wide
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


class Popup(Card):
    WIDE, SIDE = 461, 205  # of the message, and of what one of you gives
    ON_SCREEN, EDGE, HOW_HIGH = 340, 14, 0.3  # how wide it is at 100%, how far from the edge, and how far down
    WORDS, HEAD, LINE, BONUS = 24, 36, 34, 25  # from line to line, the top of a box, one thing of the price, and one bonus

    def __init__(self, game) -> None:
        super().__init__(None)
        kind = Qt.WindowType
        self.setWindowFlags(kind.FramelessWindowHint | kind.WindowStaysOnTopHint | kind.Tool | kind.WindowDoesNotAcceptFocus | kind.NoDropShadowWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self._game = game
        self.says: Says | None = None
        self._again = QTimer(self, interval=1000)  # the game can go to another place, or come in front of it
        self._again.timeout.connect(self._place)

    def say(self, says: Says | None, busy: bool = False) -> None:
        """Without anything to say it goes away. While it's busy, the buttons don't work."""
        if says is None:
            self.says = None
            self._again.stop()
            self.hide()
            return
        if (says, busy) == (self.says, self.values.get("Busy")) and self.isVisible():
            return
        self.says, self._down = says, ""  # a button that you hold down belongs to the message before it
        self.setAccessibleName(f"{says.title}. {says.words}")
        self.put({"Busy": busy})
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

    # ---------------------------------------------------------- how it looks

    def _lines(self) -> list[str]:
        return lines_of(self.says.words, 20, 421, "title") if self.says.words else []

    def _goods_high(self) -> float:
        goods = self.says.goods
        if not goods:
            return 0
        name = 24 * len(lines_of(goods.item, 20, self.SIDE - 20, "title"))
        return max(self.HEAD + 96 + 10 + name + (26 if goods.beequip or goods.amount > 1 else 0), self.HEAD + self.LINE * len(goods.price)) + 10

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
        parts = self.WORDS * len(self._lines()), self._goods_high(), *beequips, 44 * bool(self.says.who)
        return self.WIDE, 62 + 14 + sum(high + 12 for high in parts if high) + 54 + 18

    def draw(self, p: QPainter) -> None:
        says, (wide, high) = self.says, self.room()
        framed(p, QRectF(0, 0, wide, high), "#615833", "#A8B8C3")
        fill_box(p, QRectF(3, 3, wide - 6, 59), "#FFE85D")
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
                fill_box(p, box, LIGHT, 14)
                write(p, name, box.left() + 13, box.top() + 20, 20, INK, side="left")
            self._draw_goods(p, boxes[not says.selling], says.goods)
            self._draw_price(p, boxes[says.selling], says.goods)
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
            fill_box(p, box, LIGHT, 14)
            draw_rep(p, box.right() - 14, box.center().y() + 0.5, says.rep, 20)
            room = 421 - 28 - rep_wide(says.rep, 20) - 36
            write(p, says.who, box.left() + 14, box.center().y() + 0.5, 20, INK, side="left", room=room)
            draw_dot(p, QPointF(box.left() + 14 + min(room, wide_of(says.who, 20)) + 16, box.center().y()), says.online, 7)
            y += 56
        busy, many = self.values.get("Busy"), len(says.buttons)
        each = (421 - 10 * (many - 1)) / max(1, many)
        for i, (part, text, look) in enumerate(says.buttons):
            self.deep_button(p, QRectF(20 + (each + 10) * i, y, each, 54), part, text, 23, look, not busy)

    def _draw_goods(self, p: QPainter, box: QRectF, goods: Offer) -> None:
        view = QRectF(box.left() + 13, box.top() + self.HEAD, self.SIDE - 26, 96)
        fill_box(p, view, blend(view, "#75808C", "#8B98A0", down=True), 10)
        found = picture("beequips" if goods.beequip else "stickers", goods.item)
        put_picture(p, found, view.center(), min(150, 88 * found.width() / found.height()))
        y = view.bottom() + 10
        for line in lines_of(goods.item, 20, self.SIDE - 20, "title"):
            write(p, line, box.center().x(), y + 12, 20, INK, room=self.SIDE - 16)
            y += 24
        if goods.amount > 1:
            write(p, f"{goods.amount} of them", box.center().x(), y + 12, 18, INK)
        elif goods.beequip:
            for i in range(5):
                draw_star(p, QPointF(box.center().x() + 22 * (i - 2), y + 12), 10, INK, i < int(goods.potential or 0))

    def _draw_price(self, p: QPainter, box: QRectF, goods: Offer) -> None:
        for i, part in enumerate(goods.price):
            y, label = box.top() + self.HEAD + self.LINE * (i + 0.5), potential_wide(part.potential, False)
            draw_thing(p, part.name, QPointF(box.left() + 28, y), 32)
            room = self.SIDE - 60 - (label + 6) * bool(label)
            write(p, part.words, box.left() + 50, y, 18, INK, side="left", room=room)
            if label:
                fill_box(p, QRectF(box.left() + 55 + min(room, wide_of(part.words, 18)), y - 10, label + 2, 20), "#B4C5D0", 6)
            draw_potential(p, box.left() + 56 + min(room, wide_of(part.words, 18)), y, part.potential, False)
