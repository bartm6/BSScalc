"""Hive combos, in the tab Collectables: a card for every combo like the ones in the game, and a field to search in them.

All combos are in combos.json. Their icons are in pictures/combos, and those of the rewards in pictures/rewards. On every
icon a bee is equally big.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPixmap
from PySide6.QtWidgets import QVBoxLayout, QWidget

from . import theme
from .draw import PICTURES, lines_of, picture, put_picture, write
from .facts import HiveCombo, combo_named, hive_combos
from .grid import Grid, around, paper
from .hive import COMBO_COLOUR, PITCH, POINT, Combo, group_picture
from .widgets import Panel, Search, wide_of

BACK = "#C4C8CB"  # behind the cards
CARD, BAR, BOX = "#E2E4E5", "#F8F8F9", "#BCC4C9"  # a card, the bar with its name, and the other boxes on it
BEE, ON_ICON = 28, 64  # how high one bee is on a card, and in the files with the icons
TOP, ICON = 10, 94  # above the icon, and the least room for it
SIDE, ROOM = 68, 8  # how wide the part with the reward is, and the room at the sides of a card
NAME, LINE = 24, 22  # the height of the bar with the name, and of a line of text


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
        high = min(BEE, (Cards.WIDE - 2 * SIDE - ROOM) / (PITCH * (max(columns) - min(columns) + 1) + POINT))
        icon = group_picture(Combo(entry.name, entry.texts, entry.colour, frozenset(cells)), cells, high, ratio)
    return None if icon.isNull() else icon


@lru_cache(maxsize=100)
def _reward(name: str, amount: int, ratio: float) -> QPixmap:
    """What you get for discovering it. As long as there is no icon of it, that is its name."""
    drawn, p = paper(60, 80, ratio)
    write(p, "Discovery", 30, 9, 13.5, theme.INK)
    write(p, "Reward", 30, 23.5, 13.5, theme.INK)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(BOX))
    p.drawRoundedRect(QRectF(8, 34.5, 44, 44), 5, 5)
    icon = picture("rewards", file_name(name))
    if icon:
        put_picture(p, icon, QPointF(30, 56.5), min(38, 38 * icon.width() / icon.height()))
    else:
        lines = lines_of(name, 11, 42)
        for i, text in enumerate(lines):
            write(p, text, 30, 48.5 + 11 * (i - (len(lines) - 1) / 2), 11, theme.SOFT, "bold", room=42)
    write(p, f"x{amount}", 49, 70.5, 13.5, "white", "bold", side="right", edge=theme.INK, thick=2.6)
    p.end()
    return drawn


@lru_cache(maxsize=300)
def _name(name: str, room: float, ratio: float) -> QPixmap:
    wide = min(round(wide_of(f'"{name}"', 18)) + 4, room)
    drawn, p = paper(wide, NAME, ratio)
    write(p, f'"{name}"', wide / 2, NAME / 2 + 0.5, 18, theme.INK, room=wide)
    p.end()
    return drawn


@lru_cache(maxsize=800)
def _bonus(lines: tuple[str, ...], ratio: float) -> QPixmap:
    wide = max(wide_of(text, 18, "bold") for text in lines) + 8
    drawn, p = paper(wide, LINE * len(lines), ratio)
    for i, text in enumerate(lines):
        write(p, text, wide / 2, LINE * (i + 0.5), 18, "#FFEC89", "bold", edge="#7E7445", thick=2.2)
    p.end()
    return drawn


class Cards:
    """How the card of a combo looks: its icon, the reward, its name and everything that it does."""

    WIDE = 279  # the widest icon has five bees next to each other

    @staticmethod
    @lru_cache(maxsize=300)
    def bonuses(entry: Entry, wide: float) -> list[tuple[str, ...]]:
        """The lines of every bonus."""
        return [tuple(lines_of(f"[Hive Bonus] {text}", 18, wide - 2 * ROOM - 14)) for text in entry.texts]

    @staticmethod
    @lru_cache(maxsize=300)
    def _for_icon(entry: Entry) -> float:
        """The room for the icon. Every bee is equally big, so more bees above each other need more of it."""
        icon = _icon(entry, 1.0)
        return max(ICON, icon.height()) if icon else ICON

    @classmethod
    def height(cls, entry: Entry, wide: float) -> float:
        return TOP + cls._for_icon(entry) + 3 + NAME + sum(12 + LINE * len(lines) for lines in cls.bonuses(entry, wide)) + ROOM

    @classmethod
    def boxes(cls, p: QPainter, entry: Entry, place: QRectF) -> None:
        def box(top: float, high: float, colour: str) -> None:
            p.setBrush(QColor(colour))
            p.drawRoundedRect(QRectF(place.left() + ROOM, place.top() + top, place.width() - 2 * ROOM, high), 4, 4)

        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(CARD))
        p.drawRoundedRect(place, 6, 6)
        y = TOP + cls._for_icon(entry) + 3
        box(y, NAME, BAR)
        y += NAME
        for lines in cls.bonuses(entry, place.width()):
            box(y + 4, 8 + LINE * len(lines), BOX)
            y += 12 + LINE * len(lines)

    @classmethod
    def parts(cls, entry: Entry, wide: float, ratio: float) -> list[tuple[QPointF, QPixmap]]:
        room = cls._for_icon(entry)
        parts, y = [], TOP + room + 3
        icon = _icon(entry, ratio)
        if icon:
            parts.append(around(QPointF(wide / 2, TOP + room / 2), icon))
        if entry.reward:
            parts.append(around(QPointF(wide - SIDE / 2 - 5, TOP + room / 2 - 2), _reward(entry.reward, entry.amount, ratio)))
        parts.append(around(QPointF(wide / 2, y + NAME / 2), _name(entry.name, wide - 2 * ROOM - 12, ratio)))
        y += NAME
        for lines in cls.bonuses(entry, wide):
            high = 8 + LINE * len(lines)
            parts.append(around(QPointF(wide / 2, y + 4 + high / 2), _bonus(lines, ratio)))
            y += 4 + high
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
        """The combos of your own hive are at the top, apart from the others."""
        yours = of_your_hive(combos, cells)
        if yours != self._yours or not self.grid.items:
            self._yours = yours
            self._refresh()

    def _refresh(self, _=None) -> None:
        words, yours = self.search.entry.text().lower().split(), {entry.name for entry in self._yours}
        groups = self._yours, [entry for entry in self.known if entry.name not in yours]
        self.grid.put([[entry for entry in group if entry.fits(words)] for group in groups], f"Nothing found for \u201c{' '.join(words)}\u201d.")
