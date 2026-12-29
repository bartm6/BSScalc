"""Stickers, in the tab Collectables: a card for every sticker with what it gives and where it's from, and a field to search in them.

They look like the card of a sticker in the game. Every size here is measured on that card, with 150% display scaling. How
many you have and what is in your Sticker Stack comes from your own game, see collect_stickers() in the macro.
"""
from __future__ import annotations

import json
import logging
from functools import lru_cache
from typing import NamedTuple

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QFontMetricsF, QPainter, QPixmap
from PySide6.QtWidgets import QVBoxLayout, QWidget

from . import theme
from .cards import blend, fill_box
from .draw import PICTURES, lines_of, round_pen, write
from .facts import Sticker, stickers
from .grid import Grid, Group, around, paper
from .theme import game_font
from .widgets import Panel, Search

log = logging.getLogger(__name__)
BAR, BODY, BOX, INK = "#FFF940", "#EBD844", "#D8C441", "#26272B"
CHECK = "#77B255"  # behind the white check of the ones in the Sticker Stack
EVENT = {"Beesmas": "#D9555A", "Limited": "#8A6BD1"}
CARD = 345  # how wide the card in the game is
LEFT, WIDE = 12, 321
PICTURE = QRectF(LEFT, 66, 166, 139)
ROW, ROWS = QRectF(186, 66, 147, 30), 36.3  # the first box next to the picture, and from one to the next
GIVES, BIG, LINE = 18, 20.5, 24  # the sizes of the texts below it, and from line to line


class Card(NamedTuple):
    """A sticker, with how many you have and whether it's in your Sticker Stack. Those are None as long as that isn't known."""

    sticker: Sticker
    amount: int | None = None
    stacked: bool | None = None

    @property
    def in_book(self) -> str:
        return f"In Book: {'?' if self.amount is None else self.amount}"

    @property
    def in_stack(self) -> str:
        return f"In Stack: {'?' if self.stacked is None else 'Yes' if self.stacked else 'No'}"

    def fits(self, words: list[str]) -> bool:
        one = self.sticker
        everything = "\n".join([one.name, one.kind, one.event, self.in_book, self.in_stack, one.boost, one.reward, *one.ways]).lower()
        return all(word in everything for word in words)


@lru_cache(maxsize=6000)
def _line(text: str, size: float, colour: str, k: float, ratio: float) -> QPixmap:
    """A line of text. Many cards have the same ones, so they are drawn only once."""
    wide = QFontMetricsF(game_font("title", 100)).horizontalAdvance(text) * size / 100
    drawn, p = paper((wide + 4) * k, size * 1.5 * k, ratio)
    p.scale(k, k)
    write(p, text, 2, size * 0.75, size, colour, side="left")
    p.end()
    return drawn


@lru_cache(maxsize=1000)
def _icon(kind: str, name: str, size: float, ratio: float) -> QPixmap | None:
    found = QPixmap(str(PICTURES / kind / f"{name}.png"))  # not kept, because there are a lot of them
    if found.isNull():
        return None
    drawn = found.scaled(round(size * ratio), round(size * ratio), Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
    drawn.setDevicePixelRatio(ratio)
    return drawn


@lru_cache(maxsize=8)
def _view(k: float, ratio: float) -> QPixmap:
    """The box behind a picture."""
    box = QRectF(0, 0, PICTURE.width() * k, PICTURE.height() * k)
    drawn, p = paper(box.width(), box.height(), ratio)
    fill_box(p, box, blend(box, "#997B0D", "#CAB226", down=True), 8)
    p.end()
    return drawn


@lru_cache(maxsize=8)
def _check(size: float, ratio: float) -> QPixmap:
    drawn, p = paper(size, size, ratio)
    p.scale(size / 30, size / 30)
    fill_box(p, QRectF(1, 1, 28, 28), CHECK, 5)
    p.setPen(round_pen("white", 4.4))
    p.drawPolyline([QPointF(7.5, 16), QPointF(12.5, 21.5), QPointF(22.5, 8.5)])
    p.end()
    return drawn


class Cards:
    WIDE = 279

    @staticmethod
    @lru_cache(maxsize=600)
    def _texts(one: Sticker) -> tuple[list[str], list[tuple[bool, str]]]:
        """What it gives, and where it's from: every line, with whether it's the first one of a way."""
        gives = [line for text in (f"Stack Boost: {one.boost}", f"Stack Reward: {one.reward}") for line in lines_of(text, GIVES, WIDE, "title")]
        ways = [(not i, line) for way in one.ways or ("Nobody knows yet",) for i, line in enumerate(lines_of(way, GIVES, WIDE - 40, "title"))]
        return gives, ways

    @classmethod
    def _where(cls, one: Sticker) -> QRectF:
        """The box with where it's from."""
        gives, ways = cls._texts(one)
        return QRectF(LEFT, PICTURE.bottom() + 12 + LINE * len(gives) + 8, WIDE, 40 + LINE * len(ways) + 8)

    @classmethod
    def height(cls, card: Card, wide: float) -> float:
        return (cls._where(card.sticker).bottom() + 13) * wide / CARD

    @classmethod
    def boxes(cls, p: QPainter, card: Card, place: QRectF, yours: bool) -> None:
        k, one = place.width() / CARD, card.sticker
        box = lambda q: QRectF(place.left() + q.left() * k, place.top() + q.top() * k, q.width() * k, q.height() * k)
        fill_box(p, place, BODY, 8)
        p.save()
        p.setClipRect(box(QRectF(0, 0, CARD, 54)), Qt.ClipOperation.IntersectClip)
        fill_box(p, box(QRectF(0, 0, CARD, 80)), BAR, 8)
        p.restore()
        for i in range(3):
            fill_box(p, box(ROW.translated(0, ROWS * i)), BOX, 4)
        if one.event:
            fill_box(p, box(ROW.translated(0, ROWS * 3)), EVENT[one.event], 4)
        fill_box(p, box(cls._where(one)), BOX, 9)

    @classmethod
    def parts(cls, card: Card, wide: float, ratio: float) -> list[tuple[QPointF, QPixmap]]:
        k, one = wide / CARD, card.sticker
        found = [around(PICTURE.center() * k, _view(k, ratio))]

        def line(text: str, x: float, middle: float, size: float, room: float = 0, side: str = "left", colour: str = INK) -> None:
            long = QFontMetricsF(game_font("title", 100)).horizontalAdvance(text) / 100
            size = round(min(size, room / long), 1) if room else size
            drawn = _line(text, size, colour, k, ratio)
            left = x - 2 if side == "left" else x - long * size / 2 - 2
            found.append((QPointF(round(left * k * ratio) / ratio, round(middle * k * ratio - drawn.height() / 2) / ratio), drawn))

        line(one.name, CARD / 2, 28, 31, CARD - 26, "middle")
        art = _icon("stickers", one.name, 128 * k, ratio)
        if art:
            found.append(around(PICTURE.center() * k, art))
        if card.stacked:
            found.append(around(QPointF(PICTURE.right() - 19, PICTURE.bottom() - 19) * k, _check(30 * k, ratio)))
        kind = _icon("kinds", one.kind, 25 * k, ratio)
        middle = ROW.center().y()
        if kind:
            found.append(around(QPointF(ROW.left() + 18, middle) * k, kind))
        line(one.kind, ROW.left() + (36 if kind else 9), middle, 20, ROW.width() - 44)
        line(card.in_book, ROW.left() + 9, middle + ROWS, 20, ROW.width() - 16)
        line(card.in_stack, ROW.left() + 9, middle + ROWS * 2, 20, ROW.width() - 16)
        if one.event:
            line(one.event, ROW.left() + 9, middle + ROWS * 3, 20, ROW.width() - 16, colour="#FFFFFF")
        gives, ways = cls._texts(one)
        y = PICTURE.bottom() + 12 + LINE / 2
        for text in gives:
            line(text, LEFT + 2, y, GIVES, WIDE)
            y += LINE
        box = cls._where(one)
        line("Where it's from:", box.left() + 12, box.top() + 21, BIG)
        y = box.top() + 40 + LINE / 2
        for first, text in ways:
            if first:
                line("\u2022", box.left() + 13, y, 24)
            line(text, box.left() + 28, y, GIVES, WIDE - 38)
            y += LINE
        return found


class Stickers(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.book: dict[str, int] | None = None  # how many you have of each
        self.stack: dict[str, bool] | None = None  # whether each of them is in your Sticker Stack
        self.search = Search("Search a sticker")
        self.search.changed.connect(self._refresh)
        self.grid = Grid(Cards, theme.ALBUM)
        self.panel = Panel(self.grid, 14, theme.ALBUM)
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.addWidget(self.panel)

    def put(self, values: dict) -> bool:
        """What the macro found in your game. Gives whether something changed."""
        before = self.book, self.stack
        known = {one.name for one in stickers()}
        if isinstance(values.get("Book"), dict):
            self.book = {name: amount for name, amount in values["Book"].items() if name in known and isinstance(amount, int) and amount > 0}
        if isinstance(values.get("Stack"), dict):  # it can have missed some, and those stay as they were
            self.stack = (self.stack or {}) | {name: bool(there) for name, there in values["Stack"].items() if name in known}
        changed = before != (self.book, self.stack)
        if changed and self.grid.items:
            self._refresh()
        return changed

    def show_cards(self) -> None:
        """The first time that you look at them."""
        if not self.grid.items:
            self._refresh()

    def saved(self) -> str:
        return json.dumps({"Book": self.book, "Stack": self.stack}, ensure_ascii=False)

    def load(self, text: str | None) -> None:
        try:
            self.put(json.loads(text or "{}"))
        except (ValueError, AttributeError):
            log.exception("The saved stickers couldn't be read")

    def _refresh(self, _=None) -> None:
        """The ones that you have are at the top, apart from the others. Both in the order of the game."""
        words = self.search.entry.text().lower().split()
        cards = [
            Card(one, None if self.book is None else self.book.get(one.name, 0), (self.stack or {}).get(one.name))
            for one in stickers()
        ]
        cards = [card for card in cards if card.fits(words)]
        others = "All stickers" if self.book is None else "Not in your Sticker Book"
        groups = [Group("In your Sticker Book", [card for card in cards if card.amount], True), Group(others, [card for card in cards if not card.amount])]
        self.grid.put(groups, f"Nothing found for \u201c{' '.join(words)}\u201d.")
