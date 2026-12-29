"""Hive combos, in the tab Collectables: a card for every combo like the ones in the game, and a field to search in them.

All combos are in combos.json. Their icons are in pictures/combos, and those of the rewards in pictures/rewards. On every
icon a bee is equally big, and all cards are equally big too.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from typing import NamedTuple

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QPainter, QPixmap
from PySide6.QtWidgets import QVBoxLayout, QWidget

from .cards import fill_box
from .draw import PICTURES, lines_of, picture, put_picture, write
from .facts import HiveCombo, combo_named, hive_combos
from .grid import Grid, Group, around, paper
from .hive import COMBO_COLOUR, PITCH, POINT, Combo, group_picture
from .theme import INK, SOFT
from .widgets import Panel, Search

BACK = "#C4C8CB"  # behind the cards
CARD, NAME, BOX = ("#E2E4E5", "#E9CE6E"), ("#F8F8F9", "#FFF3C2"), ("#BCC4C9", "#AE9B57")  # the second colour is for the ones that you use
BEE, ON_ICON = 28, 64  # how high one bee is on a card, and in the files with the icons
HIGH, BEES, EDGE = 152, 142, 9  # how high a card is, how wide the part with the bees is, and the room around the boxes
BAR, REWARD = 32, 34  # how high the bar with the name is, and the reward in it


@dataclass(frozen=True)
class Entry:
    """One card."""

    name: str
    texts: tuple[str, ...]
    bees: tuple[str, ...] = ()
    mutation: str = ""
    reward: str = ""
    amount: int = 0
    cells: tuple[tuple[int, int, str], ...] = ()  # column, row and bee, for when there is no icon
    colour: str = COMBO_COLOUR

    def fits(self, words: list[str]) -> bool:
        everything = " ".join([self.name, *self.texts, *self.bees, self.mutation and f"{self.mutation} mutation", self.reward]).lower()
        return all(word in everything for word in words)

    @property
    def order(self) -> tuple[int, str]:
        """First the ones with the fewest bees, and those by their name."""
        return len(self.bees), re.sub("[^a-z0-9 ]", "", self.name.lower())


def file_name(name: str) -> str:
    """The name of its icon, without what can't be in the name of a file."""
    return re.sub(" +", " ", re.sub("[^A-Za-z0-9 -]", "", name)).strip()


def all_known() -> list[Entry]:
    """The list that comes with the program."""
    return sorted(map(_entry, hive_combos()), key=lambda entry: entry.order)


@lru_cache(maxsize=None)
def _entry(combo: HiveCombo) -> Entry:
    return Entry(combo.name, combo.does, combo.bees, combo.mutation, combo.reward, combo.amount)


def of_your_hive(combos: list[Combo], cells: dict) -> list[Entry]:
    """The combos in your hive. A letter of the name can be misread."""
    found = {}
    for combo in combos:
        known = combo_named(combo.title)
        if known:
            entry = _entry(known)
        else:  # a new one, so it can only show what the macro read
            texts = tuple(text.removeprefix("[Hive Bonus]").strip() for text in combo.texts)
            places = tuple((*cell, str(cells[cell].get("Bee", ""))) for cell in sorted(combo.cells))
            entry = Entry(combo.title, texts, tuple(bee for _, _, bee in places), cells=places, colour=combo.colour)
        found.setdefault(entry.name, entry)
    return sorted(found.values(), key=lambda entry: entry.order)


# ---------------------------------------------------------- the parts of a card


@lru_cache(maxsize=300)
def _icon(entry: Entry, ratio: float) -> QPixmap | None:
    icon = QPixmap(str(PICTURES / "combos" / f"{file_name(entry.name)}.png"))
    if not icon.isNull():
        size = icon.size() * (BEE / ON_ICON * ratio)
        icon = icon.scaled(size, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
        icon.setDevicePixelRatio(ratio)
    elif entry.cells:  # its own bees will have to do
        cells = {(c, r): {"Bee": bee} for c, r, bee in entry.cells}
        columns = [c for c, _ in cells]
        high = min(BEE, (BEES - 12) / (PITCH * (max(columns) - min(columns) + 1) + POINT))
        icon = group_picture(Combo(entry.name, entry.texts, entry.colour, frozenset(cells)), cells, high, ratio)
    return None if icon.isNull() else icon


@lru_cache(maxsize=100)
def _reward(name: str, amount: int, ratio: float) -> QPixmap:
    """What you get for discovering it. As long as there is no icon of it, that is its name."""
    drawn, p = paper(REWARD, REWARD, ratio)
    icon = picture("rewards", file_name(name))
    if icon:
        put_picture(p, icon, QPointF(REWARD / 2, REWARD / 2 - 1), min(28, 28 * icon.width() / icon.height()))
    else:
        write(p, name, REWARD / 2, 12, 11, SOFT, "bold", room=REWARD)
    write(p, f"x{amount}", REWARD - 1, REWARD - 6, 11, "white", "bold", side="right", edge=INK, thick=2.2)
    p.end()
    return drawn


class Bonus(NamedTuple):
    """One of the things that a combo does, on its card."""

    box: QRectF
    lines: list[str]


class Cards:
    """A lying card in the look of the game: the bees, and next to them the name with the reward and everything that it does."""

    WIDE = 400

    @staticmethod
    @lru_cache(maxsize=1000)
    def _bonuses(texts: tuple[str, ...], wide: float, high: float) -> tuple[float, list[Bonus]]:
        """The size of the letters, and where everything is that it does. The boxes always fill the same room, so that all cards
        look the same. The letters are as big as they can be."""
        if len(texts) > 5:  # these are all short, so there are two next to each other
            rows, half = (len(texts) + 1) // 2, (wide - 4) / 2
            each = (high - 3 * (rows - 1)) / rows
            return 13, [Bonus(QRectF((half + 4) * (i % 2), (each + 3) * (i // 2), half, each), [text]) for i, text in enumerate(texts)]
        for size in (16.5 - 0.5 * i for i in range(13)):
            found = [lines_of(text, size, wide - 14) for text in texts]
            line, more = size * 1.24, 2 * len(texts) + 3 * (len(texts) - 1)  # above and below the lines, and between the boxes
            left = high - more - line * sum(map(len, found))
            if left >= 0:
                break
        boxes, y = [], 0.0
        for lines in found:
            each = line * len(lines) + 2 + left / len(texts)
            boxes.append(Bonus(QRectF(0, y, wide, each), lines))
            y += each + 3
        return size, boxes

    @classmethod
    def _lay(cls, entry: Entry, wide: float) -> tuple[QRectF, QPointF, float, list[Bonus]]:
        """Where the bar with its name is, and the corner of the bonuses with the size of their letters."""
        name = QRectF(BEES, EDGE, wide - BEES - EDGE, BAR)
        corner = QPointF(BEES, name.bottom() + 5)
        return name, corner, *cls._bonuses(entry.texts, name.width(), cls.height(entry, wide) - EDGE - corner.y())

    @staticmethod
    def height(entry: Entry, wide: float) -> float:
        icon = _icon(entry, 1.0)
        return max(HIGH, icon.height() + 6 if icon else 0)

    @classmethod
    def boxes(cls, p: QPainter, entry: Entry, place: QRectF, yours: bool) -> None:
        name, corner, _, bonuses = cls._lay(entry, place.width())
        fill_box(p, place, CARD[yours], 8)
        fill_box(p, name.translated(place.topLeft()), NAME[yours], 5)
        for bonus in bonuses:
            fill_box(p, bonus.box.translated(place.topLeft() + corner), BOX[yours], 5)

    @classmethod
    def parts(cls, entry: Entry, wide: float, ratio: float) -> list[tuple[QPointF, QPixmap]]:
        high = cls.height(entry, wide)
        name, corner, size, bonuses = cls._lay(entry, wide)
        drawn, p = paper(name.width(), high, ratio)
        p.translate(-name.left(), 0)
        write(p, f'"{entry.name}"', name.left() + 9, name.center().y(), 17.5, INK, side="left", room=name.width() - 16 - (REWARD if entry.reward else 0))
        for box, lines in bonuses:
            middle = box.center() + corner
            for i, text in enumerate(lines):
                y = middle.y() + (i - (len(lines) - 1) / 2) * size * 1.24
                write(p, text, middle.x(), y, size, "#FFEC89", "bold", room=box.width() - 10, edge="#7E7445", thick=2.4)
        p.end()
        parts, icon = [(name.topLeft() - QPointF(0, EDGE), drawn)], _icon(entry, ratio)
        if icon:
            parts.append(around(QPointF(BEES / 2, high / 2), icon))
        if entry.reward:
            parts.append(around(QPointF(name.right() - REWARD / 2 - 3, name.center().y() + 1), _reward(entry.reward, entry.amount, ratio)))
        return parts


# ---------------------------------------------------------- the page


class Combos(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.known = all_known()
        self._yours: list[Entry] = []
        self.search = Search("Search a combo or a bee")
        self.search.changed.connect(self._refresh)
        self.grid = Grid(Cards, BACK)
        self.panel = Panel(self.grid, 14, BACK)
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.addWidget(self.panel)

    def put(self, combos: list[Combo], cells: dict) -> None:
        """The ones that you use are at the top, apart from the others."""
        yours = of_your_hive(combos, cells)
        if yours != self._yours or not self.grid.items:
            self._yours = yours
            self._refresh()

    def _refresh(self, _=None) -> None:
        words, yours = self.search.entry.text().lower().split(), {entry.name for entry in self._yours}
        groups = [Group("Used", [entry for entry in self._yours if entry.fits(words)], True)]
        others = [entry for entry in self.known if entry.name not in yours and entry.fits(words)]
        for many in sorted({len(entry.bees) for entry in others}):
            groups.append(Group("Not used", [entry for entry in others if len(entry.bees) == many], tag=f"{many} bees"))
        self.grid.put(groups, f"Nothing found for \u201c{' '.join(words)}\u201d.")
