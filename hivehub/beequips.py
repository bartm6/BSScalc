"""Beequips, in the tab Collectables: a small picture of every beequip, and a field to search in them. A click on one of them shows
its card.

That card looks like the screen of a beequip in the game, only with what every bonus can be. Behind the bonuses that you only
get with a Caustic Wax is the icon of that. Every size on it is measured on that screen, with 150% display scaling.
"""
from __future__ import annotations

import math
from functools import lru_cache
from typing import NamedTuple

from PySide6.QtCore import QPointF, QRectF
from PySide6.QtGui import QPainter

from . import theme
from .cards import BEHIND, Card, blend, draw_caustic, draw_menu, fill_box, row_about, written
from .draw import draw_tag, lines_of, picture, put_picture, write
from .facts import BEEQUIPS, Beequip, Bonus
from .grid import Group
from .shelf import Icons
from .theme import BOX, INK
from .widgets import wide_of

WIDTH = 461  # of the screen in the game
VIEW = QRectF(33, 99, 210, 121)  # the picture
NEEDS, FACE = 58, 39  # how high the box with the bees that can wear it is, and one of those bees


class Pictures:
    """The small pictures with their names. They look like the top of a card. There is no number on them, because that would
    look like how many you have."""

    WIDE, GAP = 96, 8
    NAME = 34  # how high the part with the name is
    LETTERS, LINE = 14.5, 15 / 14.5  # how big the letters of a name are, and how far apart two lines are compared to that

    @classmethod
    def height(cls, _, wide: float) -> float:
        return round(wide * 0.66) + cls.NAME

    @classmethod
    def size(cls, one, wide: float) -> tuple[float, float]:
        return wide, cls.height(one, wide)

    @classmethod
    def draw(cls, p: QPainter, one, wide: float, high: float, over: str) -> None:
        view = cls.draw_card(p, one.name, wide, high, bool(over))
        put_picture(p, picture("beequips", one.name), view.center(), view.height() * 0.92)

    @classmethod
    def draw_card(cls, p: QPainter, name: str, wide: float, high: float, over: bool = False) -> QRectF:
        """The card with only the name on it. Gives where the picture has to be."""
        fill_box(p, QRectF(0, 0, wide, high), theme.CARD_OVER if over else theme.CARD, 7)
        view = QRectF(4, 4, wide - 8, high - cls.NAME - 4)
        fill_box(p, view, blend(view, *BEHIND, down=True), 5)
        lines, size = cls.lines(name, wide)
        for i, text in enumerate(lines):
            write(p, text, wide / 2, high - cls.NAME / 2 + cls.LINE * size * (i - (len(lines) - 1) / 2), size, INK, room=wide - 8)
        return view

    @classmethod
    def lines(cls, name: str, wide: float) -> tuple[list[str], float]:
        """There is room for two lines. So a long name gets smaller letters, as big as possible. Gives the lines and that size."""
        size = cls.LETTERS
        while len(found := lines_of(name, size, wide - 8, "title")) > 2:
            size -= 0.1
        return found, size


class Row(NamedTuple):
    """A bonus."""

    box: QRectF
    lines: list[str]
    size: float  # of the letters
    step: float  # from line to line
    colour: str
    edge: str


class Everything(Card):
    """The card with all that a beequip can have."""

    @staticmethod
    def _tops(one: Beequip) -> tuple[float, float]:
        """Where the box with the bees starts, and the one with the bonuses."""
        needs = VIEW.bottom() + 13 + 48 * one.beesmas + 18
        return needs, needs + NEEDS + 18

    @classmethod
    @lru_cache(maxsize=100)
    def _rows(cls, one: Beequip) -> list[Row]:
        """A bit smaller than in the game, because "+10\u201315%" is longer than "+12%". So most of them still are on one line."""
        found, y = [], cls._tops(one)[1] + 14
        for bonus in one.bonuses:
            text, room, (colour, edge, size, _, step) = bonus.possible, cls._room(bonus), written(bonus.possible)
            size, step = size * 0.93, step * 0.93
            lines = [text] if wide_of(text, size, "bold") <= room * 1.07 else lines_of(text, size, room)
            found.append(Row(QRectF(35, y, 391, 37 + step * (len(lines) - 1)), lines, size, step, colour, edge))
            y = found[-1].box.bottom() + 6
        return found

    @staticmethod
    def _room(bonus: Bonus) -> float:
        """For the text of a bonus. Behind it can be a Caustic Wax."""
        return 374 - 36 * bonus.only_caustic

    @classmethod
    def _high(cls, one: Beequip) -> float:
        """It ends right below the last bonus."""
        return cls._rows(one)[-1].box.bottom() + 14 + 18 + 3

    def room(self, most: float = math.inf) -> tuple[float, float]:
        return WIDTH, self._high(self.values["Beequip"])

    def draw(self, p: QPainter) -> None:
        one: Beequip = self.values["Beequip"]
        (needs, top), high = self._tops(one), self._high(one)
        draw_menu(p, WIDTH, high, one.name)
        self.cross(p, 400)
        fill_box(p, QRectF(20, 86, 421, needs - 18 - 86), BOX, 18)
        fill_box(p, VIEW, blend(VIEW, *BEHIND, down=True), 10)
        put_picture(p, picture("beequips", one.name), VIEW.center(), 116)
        for i, (name, value) in enumerate((("Level", one.level), ("Color", one.color), ("Limit", one.limit))):
            row_about(p, QRectF(260, VIEW.top() + 43.4 * i, 166, 34), name, str(value))
        if one.beesmas:
            draw_tag(p, QPointF(32, VIEW.bottom() + 10), "Beesmas")
        fill_box(p, QRectF(20, needs, 421, NEEDS), "#8F9DA5", 18)
        self._draw_needs(p, one, needs + NEEDS / 2)
        fill_box(p, QRectF(20, top, 421, high - 21 - top), BOX, 18)
        rows = self._rows(one)
        for i, row in enumerate(rows):
            if i:
                fill_box(p, QRectF(42, row.box.top() - 8, 377, 10), "#96A5AD")
            fill_box(p, row.box, "#96A5AD", 7)
        for bonus, row in zip(one.bonuses, rows):
            middle = row.box.center().y()
            for i, text in enumerate(row.lines):
                y = middle + row.step * (i - (len(row.lines) - 1) / 2)
                write(p, text, 46, y, row.size, row.colour, "bold", "left", room=self._room(bonus), edge=row.edge, thick=3)
            if bonus.only_caustic:
                draw_caustic(p, QPointF(406, middle), 28)

    @staticmethod
    def _draw_needs(p: QPainter, one: Beequip, y: float) -> None:
        """Which bees can wear it."""
        if not one.bees:
            words = one.needs or ("bee" if one.color == "Any" else f"{one.color} bee")
            if words.endswith("bee"):  # and not "Bee must be Gifted"
                words = f"For every {words}"
            write(p, words, 35, y, 22.2, INK, side="left", room=391)
            return
        gifted = one.needs == "Bee must be Gifted"
        label = "Only Gifted:" if gifted else "Only For:"
        write(p, label, 35, y, 22.2, INK, side="left")
        left = 35 + wide_of(label, 22.2) + 12
        step = min(47, (426 - FACE - left) / max(1, len(one.bees) - 1))
        for i, bee in enumerate(one.bees):
            put_picture(p, picture("faces", bee), QPointF(left + FACE / 2 + step * i, y), FACE)
        if one.needs and not gifted:
            left += step * len(one.bees) + 6
            write(p, one.needs, left, y, 22.2, INK, side="left", room=426 - left)


def by_event(found: list) -> list[Group]:
    """First the ones that you can always get and then those of Beesmas, both from the lowest level to the highest one."""
    found = sorted(found, key=lambda one: (one.level, one.name))
    return [Group([one for one in found if one.beesmas == beesmas], name) for name, beesmas in (("Non-event", False), ("Beesmas", True))]


class Beequips(Icons):
    def __init__(self, fill: str, pictures=Pictures, card: type[Card] = Everything) -> None:
        super().__init__("Search a beequip or a bee", pictures, card(None), fill, "Click a beequip to see its card.")

    def about(self, one) -> dict:
        return {"Beequip": one}

    @staticmethod
    def _fits(one: Beequip, words: list[str]) -> bool:
        about = [one.name, one.color, *one.bees, one.needs, "Beesmas" if one.beesmas else "Non-event"]
        everything = " ".join([*about, *(bonus.text() + " Caustic Wax" * bonus.only_caustic for bonus in one.bonuses)]).lower()
        return all(word in everything for word in words)

    def groups(self, words: list[str]) -> list[Group]:
        return by_event([one for one in BEEQUIPS.values() if self._fits(one, words)])
