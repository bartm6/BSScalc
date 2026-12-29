"""Beequips, in the tab Collectables: a card for every beequip with all that it can roll, and a field to search in them.

The cards look like the screen of a beequip in the game. In front of every bonus is what it can be. At the right is the chance
that it has that bonus, when it doesn't always have it, or the wax that you need for it.
"""
from __future__ import annotations

from functools import lru_cache
from typing import NamedTuple

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QPainter, QPixmap
from PySide6.QtWidgets import QVBoxLayout, QWidget

from . import theme
from .cards import blend, fill_box
from .draw import lines_of, picture, put_picture, write
from .facts import BEEQUIPS, Beequip, Bonus, between
from .grid import Grid, Group, paper
from .theme import INK
from .widgets import Panel, Search, wide_of


class Look(NamedTuple):
    card: str
    title: str
    box: str  # around the picture, and around the bonuses
    about: str  # behind the level, the color and the limit
    needs: str  # behind the bees that can wear it
    bonus: str


LOOKS = (
    Look("#A8B8C3", "#D2E6F3", "#D2E6F3", "#B4C5D0", "#8F9DA5", "#96A5AD"),
    Look("#E2C766", "#FFF3C2", "#FFF3C2", "#EBD78C", "#C9AE52", "#AE9B57"),  # for the ones that you use
)
EDGE, GAP, TITLE = 9, 8, 40  # around the boxes, between them, and how high the title is
VIEW, NEEDS, LINE = 112, 38, 27  # how high the box with the picture is, the one below it, and a bonus
TOP = TITLE + GAP + VIEW + GAP + NEEDS + GAP  # where the bonuses start
FACE = 26


def written(bonus: Bonus) -> str:
    """Like the game does it, with all that it can be: "+15–20% Energy". What only comes from wax starts at one wax point."""
    return f"{bonus.rolls or bonus.adds} {bonus.what}" if bonus.has_amount else bonus.text()


def ink(bonus: Bonus) -> tuple[str, str]:
    """The colour and the edge. Green helps the bee that wears it, yellow all bees, and red costs something."""
    if bonus.sign == "-" or bonus.sign == "x" and 0 < bonus.high < 1:
        return "#FFC4BC", "#6E2C26"
    return ("#FFEC89", "#6E6335") if bonus.for_all else ("#C5FFCA", "#2D503B")


def _at_the_right(bonus: Bonus) -> float:
    """How much room the chance or the wax needs."""
    if not bonus.chance[1]:
        return 24
    return 0 if bonus.chance[0] == 100 else wide_of(f"{between(*bonus.chance)}%", 15, "bold") + 8


class Cards:
    WIDE = 290

    @staticmethod
    @lru_cache(maxsize=200)
    def _rows(one: Beequip, wide: float) -> list[tuple[QRectF, list[str]]]:
        """Where every bonus is, and its text. A long one gets two lines."""
        found, y = [], TOP + 7.0
        for bonus in one.bonuses:
            room = wide - 2 * EDGE - 31 - _at_the_right(bonus)
            text = written(bonus)
            lines = [text] if wide_of(text, 14, "bold") <= room else lines_of(text, 16, room)
            high = LINE - 3 + 19 * (len(lines) - 1)
            found.append((QRectF(EDGE + 7, y, wide - 2 * EDGE - 14, high), lines))
            y += high + 3
        return found

    @classmethod
    def height(cls, one: Beequip, wide: float) -> float:
        return cls._rows(one, wide)[-1][0].bottom() + 10 + EDGE

    @classmethod
    def boxes(cls, p: QPainter, one: Beequip, place: QRectF, yours: bool) -> None:
        look, left, wide = LOOKS[yours], place.left() + EDGE, place.width() - 2 * EDGE
        fill_box(p, place, look.card, 8)
        p.save()
        p.setClipRect(QRectF(place.left(), place.top(), place.width(), TITLE), Qt.ClipOperation.IntersectClip)
        fill_box(p, QRectF(place.left(), place.top(), place.width(), TITLE + 20), look.title, 8)
        p.restore()
        y = place.top() + TITLE + GAP
        fill_box(p, QRectF(left, y, wide, VIEW), look.box, 12)
        view, rows = cls._about(place.width())
        view = view.translated(place.topLeft())
        fill_box(p, view, blend(view, "#75808C", "#8B98A0", down=True), 7)
        for name, row in zip(("level", "color", "limit"), rows):
            fill = {"Red": "#FC482F", "Blue": "#3F8EEA"}.get(one.color) if name == "color" else None
            fill_box(p, row.translated(place.topLeft()), fill or look.about, 5)
        fill_box(p, QRectF(left, y + VIEW + GAP, wide, NEEDS), look.needs, 10)
        fill_box(p, QRectF(left, place.top() + TOP, wide, place.height() - TOP - EDGE), look.box, 12)
        for row, _ in cls._rows(one, place.width()):
            fill_box(p, row.translated(place.topLeft()), look.bonus, 5)

    @staticmethod
    def _about(wide: float) -> tuple[QRectF, list[QRectF]]:
        """Where the picture is, and next to it the level, the color and the limit."""
        inside = QRectF(EDGE, TITLE + GAP, wide - 2 * EDGE, VIEW).adjusted(9, 9, -9, -9)
        view = QRectF(inside.topLeft(), inside.bottomLeft() + QPointF(inside.width() * 0.52, 0))
        each = (inside.height() - 10) / 3
        return view, [QRectF(view.right() + 7, inside.top() + (each + 5) * i, inside.right() - view.right() - 7, each) for i in range(3)]

    @classmethod
    def parts(cls, one: Beequip, wide: float, ratio: float) -> list[tuple[QPointF, QPixmap]]:
        drawn, p = paper(wide, cls.height(one, wide), ratio)
        write(p, one.name, wide / 2, TITLE / 2, 22, INK, room=wide - 20)
        view, rows = cls._about(wide)
        put_picture(p, picture("beequips", one.name), view.center(), min(view.height() - 8, view.width() - 14))
        for row, name, value in zip(rows, ("Level:", "Color:", "Limit:"), (one.level, one.color, one.limit)):
            write(p, name, row.left() + 7, row.center().y(), 15.5, INK, side="left")
            coloured = value in ("Red", "Blue")
            write(p, str(value), row.left() + 58, row.center().y(), 15.5, "white" if coloured else INK, side="left", edge=INK if coloured else "", thick=2.6)
        cls._draw_needs(p, one, wide, TITLE + GAP + VIEW + GAP + NEEDS / 2)
        for bonus, (row, lines) in zip(one.bonuses, cls._rows(one, wide)):
            cls._draw_bonus(p, bonus, row, lines)
        p.end()
        return [(QPointF(0, 0), drawn)]

    @staticmethod
    def _draw_needs(p: QPainter, one: Beequip, wide: float, y: float) -> None:
        """Which bees can wear it."""
        left, right = EDGE + 10, wide - EDGE - 10
        if not one.bees:
            words = one.needs or ("bee" if one.color == "Any" else f"{one.color.lower()} bee")
            if words.endswith("bee"):  # and not "Bee must be Gifted"
                words = f"For every {words}"
            write(p, words, left, y, 14.5, INK, side="left", room=right - left)
            return
        gifted = one.needs == "Bee must be Gifted"
        label = "Only Gifted:" if gifted else "Only For:"
        write(p, label, left, y, 15, INK, side="left")
        left += wide_of(label, 15) + 7
        for bee in one.bees:
            put_picture(p, picture("faces", bee), QPointF(left + FACE / 2, y), FACE)
            left += FACE + 4
        if one.needs and not gifted:
            write(p, one.needs, right, y, 14.5, INK, side="right", room=right - left)

    @staticmethod
    def _draw_bonus(p: QPainter, bonus: Bonus, row: QRectF, lines: list[str]) -> None:
        right, y = row.right() - 8, row.center().y()
        if not bonus.chance[1]:
            put_picture(p, picture("rewards", "Caustic Wax" if bonus.caustic else "Soft Wax"), QPointF(right - 9, y), 19)
        elif bonus.chance[0] < 100:
            write(p, f"{between(*bonus.chance)}%", right, y, 15, "white", "bold", "right", edge="#4A555C", thick=2.4)
        colour, edge = ink(bonus)
        for i, text in enumerate(lines):
            down = 19 * (i - (len(lines) - 1) / 2)
            write(p, text, row.left() + 9, y + down, 16.5, colour, "bold", "left", room=row.width() - 17 - _at_the_right(bonus), edge=edge, thick=2.6)


class Beequips(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self._yours: set[str] = set()
        self.search = Search("Search a beequip or a bee")
        self.search.changed.connect(self._refresh)
        self.grid = Grid(Cards, theme.SLATE)
        self.panel = Panel(self.grid, 14, theme.SLATE)
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.addWidget(self.panel)

    def put(self, cells: dict) -> None:
        """The ones that your bees wear are at the top."""
        yours = {bee["Beequip"] for bee in cells.values() if bee.get("Beequip") in BEEQUIPS}
        if yours != self._yours or not self.grid.items:
            self._yours = yours
            self._refresh()

    @staticmethod
    def _fits(one: Beequip, words: list[str]) -> bool:
        about = [one.name, one.color, *one.bees, one.needs, "Beesmas" * one.beesmas]
        everything = " ".join([*about, *(bonus.text() + " Caustic Wax" * bonus.caustic for bonus in one.bonuses)]).lower()
        return all(word in everything for word in words)

    def _refresh(self, _=None) -> None:
        """The ones that you use and then the others, both from the lowest level to the highest one."""
        words = self.search.entry.text().lower().split()
        found = sorted((one for one in BEEQUIPS.values() if self._fits(one, words)), key=lambda one: (one.level, one.name))
        groups = []
        for name, used in (("Used", True), ("Not used", False)):
            for tag, beesmas in (("Non-event", False), ("Beesmas", True)):
                those = [one for one in found if (one.name in self._yours) == used and one.beesmas == beesmas]
                groups.append(Group(name, those, used, tag))
        self.grid.put(groups, f"Nothing found for \u201c{' '.join(words)}\u201d.")
