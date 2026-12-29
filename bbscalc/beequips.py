"""Beequips, in the tab Collectables: a card for every beequip with all that it can have, and a field to search in them.

The cards look like the screen of a beequip in the game, only with what every bonus can be. Behind the bonuses that you only
get with a Caustic Wax is the icon of that. Every size here is measured on that screen, with 150% display scaling.
"""
from __future__ import annotations

from functools import lru_cache
from typing import NamedTuple

from PySide6.QtCore import QPointF, QRectF
from PySide6.QtGui import QPainter, QPixmap
from PySide6.QtWidgets import QVBoxLayout, QWidget

from . import theme
from .cards import INK, LIGHT, blend, draw_caustic, fill_box, framed, row_about, written
from .draw import draw_tag, lines_of, paper, picture, put_picture, write
from .facts import BEEQUIPS, Beequip, Bonus
from .grid import Grid, Group
from .widgets import Panel, Search, wide_of

WIDTH = 461  # of the screen in the game
VIEW = QRectF(33, 99, 210, 121)  # the picture
NEEDS, FACE = 58, 39  # how high the box with the bees that can wear it is, and one of those bees


class Row(NamedTuple):
    """A bonus."""

    box: QRectF
    lines: list[str]
    size: float  # of the letters
    step: float  # from line to line
    colour: str
    edge: str


class Cards:
    WIDE, GAP = 290, 12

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
    def height(cls, one: Beequip, wide: float) -> float:
        return (cls._rows(one)[-1].box.bottom() + 14 + 18 + 3) * wide / WIDTH

    @classmethod
    def boxes(cls, p: QPainter, one: Beequip, place: QRectF, _) -> None:
        """Only the ones that get higher when another card in the same row is higher. The others are on the picture of parts()."""
        k, top = place.width() / WIDTH, cls._tops(one)[1]
        high = place.height() / k
        p.save()
        p.translate(place.topLeft())
        p.scale(k, k)
        framed(p, QRectF(0, 0, WIDTH, high), "#86939C", "#A8B8C3")
        fill_box(p, QRectF(20, top, 421, high - 21 - top), LIGHT, 18)
        p.restore()

    @classmethod
    def parts(cls, one: Beequip, wide: float, ratio: float) -> list[tuple[QPointF, QPixmap]]:
        k, needs = wide / WIDTH, cls._tops(one)[0]
        drawn, p = paper(wide, cls.height(one, wide), ratio)
        p.scale(k, k)
        fill_box(p, QRectF(3, 3, WIDTH - 6, 65), LIGHT)
        write(p, one.name, WIDTH / 2, 36, 38.6, INK, room=WIDTH - 40)
        fill_box(p, QRectF(20, 86, 421, needs - 18 - 86), LIGHT, 18)
        fill_box(p, VIEW, blend(VIEW, "#75808C", "#8B98A0", down=True), 10)
        put_picture(p, picture("beequips", one.name), VIEW.center(), 116)
        for i, (name, value) in enumerate((("Level", one.level), ("Color", one.color), ("Limit", one.limit))):
            row_about(p, QRectF(260, VIEW.top() + 43.4 * i, 166, 34), name, str(value))
        if one.beesmas:
            draw_tag(p, QPointF(32, VIEW.bottom() + 10), "Beesmas")
        fill_box(p, QRectF(20, needs, 421, NEEDS), "#8F9DA5", 18)
        cls._draw_needs(p, one, needs + NEEDS / 2)
        rows = cls._rows(one)
        for i, row in enumerate(rows):
            if i:
                fill_box(p, QRectF(42, row.box.top() - 8, 377, 10), "#96A5AD")
            fill_box(p, row.box, "#96A5AD", 7)
        for bonus, row in zip(one.bonuses, rows):
            middle = row.box.center().y()
            for i, text in enumerate(row.lines):
                y = middle + row.step * (i - (len(row.lines) - 1) / 2)
                write(p, text, 46, y, row.size, row.colour, "bold", "left", room=cls._room(bonus), edge=row.edge, thick=3)
            if bonus.only_caustic:
                draw_caustic(p, QPointF(406, middle), 28)
        p.end()
        return [(QPointF(0, 0), drawn)]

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


class Beequips(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.search = Search("Search a beequip or a bee")
        self.search.changed.connect(self._refresh)
        self.grid = Grid(Cards, theme.SLATE)
        self.panel = Panel(self.grid, 14, theme.SLATE)
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.addWidget(self.panel)

    def show_cards(self) -> None:
        """The first time that you look at them."""
        if not self.grid.items:
            self._refresh()

    @staticmethod
    def _fits(one: Beequip, words: list[str]) -> bool:
        about = [one.name, one.color, *one.bees, one.needs, "Beesmas" if one.beesmas else "Non-event"]
        everything = " ".join([*about, *(bonus.text() + " Caustic Wax" * bonus.only_caustic for bonus in one.bonuses)]).lower()
        return all(word in everything for word in words)

    def _refresh(self, _=None) -> None:
        """First the ones that you can always get and then those of Beesmas, both from the lowest level to the highest one."""
        words = self.search.entry.text().lower().split()
        found = sorted((one for one in BEEQUIPS.values() if self._fits(one, words)), key=lambda one: (one.level, one.name))
        groups = [Group([one for one in found if one.beesmas == beesmas], name) for name, beesmas in (("Non-event", False), ("Beesmas", True))]
        self.grid.put(groups, f"Nothing found for \u201c{' '.join(words)}\u201d.")
