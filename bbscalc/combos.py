"""Hive combos, in the tab Collectables: a card for every combo like the ones in the game, and a field to search in them.

All combos are in combos.json: their name, the bees that make them, the mutation that those need, what they do, and
what you get for discovering them. Their icons are in pictures/combos, and those of the rewards in pictures/rewards.
On every icon a bee is equally big.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from difflib import get_close_matches
from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPixmap
from PySide6.QtWidgets import QVBoxLayout, QWidget

from . import theme
from .draw import PICTURES, lines_of, picture, put_picture, write
from .grid import BACK, Grid
from .hive import COMBO_COLOUR, PITCH, POINT, Combo, group_picture
from .widgets import Panel, Search, wide_of

LIST = Path(__file__).with_name("combos.json")
CARD, BAR, BOX = "#E2E4E5", "#F8F8F9", "#BCC4C9"  # a card, the bar with its name, and the other boxes on it
BEE, ON_ICON = 28, 64  # how high one bee is on a card, and in the files with the icons
TOP, ICON = 6, 146  # above the icon, and the room for it. The highest has five bees above each other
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


def file_name(name: str) -> str:
    """The name of its icon, without what can't be in the name of a file."""
    return re.sub(" +", " ", re.sub("[^A-Za-z0-9 -]", "", name)).strip()


def all_known() -> list[Entry]:
    """The list that comes with the program."""
    known = [
        Entry(one["name"], tuple(one["does"]), tuple(one["bees"]), one.get("mutation", ""), one["reward"], one["amount"])
        for one in json.loads(LIST.read_text(encoding="utf-8"))
    ]
    return sorted(known, key=lambda entry: entry.name.lower())


def of_your_hive(combos: list[Combo], cells: dict, known: list[Entry]) -> list[Entry]:
    """The combos in your hive. A letter of the name can be misread."""
    letters = lambda name: re.sub("[^a-z0-9]", "", name.lower())
    names = {letters(entry.name): entry for entry in known}
    found = {}
    for combo in combos:
        close = get_close_matches(letters(combo.title), names, 1, 0.8)
        if close:
            entry = names[close[0]]
        else:  # a new one, so it can only show what the macro read
            texts = tuple(text.removeprefix("[Hive Bonus]").strip() for text in combo.texts)
            places = tuple((*cell, str(cells[cell].get("Bee", ""))) for cell in sorted(combo.cells))
            entry = Entry(combo.title, texts, tuple(bee for _, _, bee in places), cells=places, colour=combo.colour)
        found.setdefault(entry.name, entry)
    return sorted(found.values(), key=lambda entry: entry.name.lower())


# ---------------------------------------------------------- the parts of a card


def _paper(wide: float, high: float, ratio: float, colour: str | Qt.GlobalColor = Qt.GlobalColor.transparent) -> tuple[QPixmap, QPainter]:
    """Something to draw on. `ratio` is the display scaling."""
    drawn = QPixmap(round(wide * ratio), round(high * ratio))
    drawn.setDevicePixelRatio(ratio)
    drawn.fill(QColor(colour))
    p = QPainter(drawn)
    p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
    return drawn, p


def _box(p: QPainter, place: QRectF, colour: str, round_by: float = 4) -> None:
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(colour))
    p.drawRoundedRect(place, round_by, round_by)


def _reward_box(wide: float) -> QRectF:
    return QRectF(wide - SIDE / 2 - 27, TOP + ICON / 2 - 6, 44, 44)


def _draw_boxes(p: QPainter, wide: float, reward: bool) -> None:
    """What is the same on every card."""
    _box(p, QRectF(ROOM, TOP + ICON + 4, wide - 2 * ROOM, NAME), BAR)
    if reward:
        box = _reward_box(wide)
        write(p, "Discovery", box.center().x(), box.top() - 25.5, 13.5, theme.INK)
        write(p, "Reward", box.center().x(), box.top() - 11, 13.5, theme.INK)
        _box(p, box, BOX, 5)


@lru_cache(maxsize=4)
def _blank(wide: float, reward: bool, ratio: float) -> QPixmap:
    drawn, p = _paper(wide, Cards.HIGH, ratio, BACK)
    _box(p, QRectF(0, 0, wide, Cards.HIGH), CARD, 6)
    _draw_boxes(p, wide, reward)
    p.end()
    return drawn


@lru_cache(maxsize=300)
def _icon(entry: Entry, ratio: float) -> QPixmap | None:
    icon = QPixmap(str(PICTURES / "combos" / f"{file_name(entry.name)}.png"))
    if not icon.isNull():
        size = icon.size() * (BEE / ON_ICON * ratio)
        icon = icon.scaled(size, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
        icon.setDevicePixelRatio(ratio)
    elif entry.cells:  # its own bees will have to do
        cells = {(c, r): {"Bee": bee} for c, r, bee in entry.cells}
        columns, rows = [c for c, _ in cells], [r - 0.5 * (c % 2) for c, r in cells]
        room = Cards.WIDE - 2 * SIDE - ROOM
        high = min(BEE, ICON / (max(rows) - min(rows) + 1.1), room / (PITCH * (max(columns) - min(columns) + 1) + POINT))
        icon = group_picture(Combo(entry.name, entry.texts, entry.colour, frozenset(cells)), cells, high, ratio)
    return None if icon.isNull() else icon


@lru_cache(maxsize=100)
def _reward(name: str, amount: int, ratio: float) -> QPixmap:
    """What is in the box. As long as there is no icon of it, that is its name."""
    drawn, p = _paper(44, 44, ratio)
    icon = picture("rewards", file_name(name))
    if icon:
        put_picture(p, icon, QPointF(22, 22), min(38, 38 * icon.width() / icon.height()))
    else:
        lines = lines_of(name, 11, 42)
        for i, text in enumerate(lines):
            write(p, text, 22, 14 + 11 * (i - (len(lines) - 1) / 2), 11, theme.SOFT, "bold", room=42)
    write(p, f"x{amount}", 41, 36, 13.5, "white", "bold", side="right", edge=theme.INK, thick=2.6)
    p.end()
    return drawn


@lru_cache(maxsize=300)
def _name(name: str, wide: float, ratio: float) -> QPixmap:
    drawn, p = _paper(wide, NAME, ratio)
    write(p, f'"{name}"', wide / 2, NAME / 2 + 0.5, 18, theme.INK, room=wide)
    p.end()
    return drawn


@lru_cache(maxsize=60)
def _opened(entry: Entry, wide: float, ratio: float) -> QPixmap:
    drawn, p = _paper(wide, Cards.height(entry, wide), ratio)
    _box(p, QRectF(0, 0, wide, Cards.height(entry, wide)), theme.EDGE, 7)
    _box(p, QRectF(2, 2, wide - 4, Cards.height(entry, wide) - 4), CARD, 5)
    _draw_boxes(p, wide, bool(entry.reward))
    for at, part in Cards.parts(entry, wide, ratio)[1:]:
        p.drawPixmap(at, part)
    y = Cards.HIGH - ROOM
    for lines in Cards.boxes(entry, wide):
        y += 4
        box = QRectF(ROOM, y, wide - 2 * ROOM, 8 + LINE * len(lines))
        _box(p, box, BOX)
        for i, text in enumerate(lines):
            write(p, text, wide / 2, y + 4 + LINE * (i + 0.5), 18, "#FFEC89", "bold", room=box.width() - 8, edge="#7E7445", thick=2.2)
        y += box.height()
    p.end()
    return drawn


class Cards:
    """How the card of a combo looks. Closed it shows the icon, the reward and the name, and open also what it does."""

    WIDE = 279  # the widest icon has five bees next to each other
    HIGH = TOP + ICON + 4 + NAME + ROOM

    @staticmethod
    @lru_cache(maxsize=300)
    def boxes(entry: Entry, wide: float) -> list[list[str]]:
        """The lines of every bonus."""
        return [lines_of(f"[Hive Bonus] {text}", 18, wide - 2 * ROOM - 14) for text in entry.texts]

    @classmethod
    def height(cls, entry: Entry, wide: float) -> float:
        return cls.HIGH + sum(4 + 8 + LINE * len(box) for box in cls.boxes(entry, wide))

    @staticmethod
    def parts(entry: Entry, wide: float, ratio: float) -> list[tuple[QPointF, QPixmap]]:
        def around(middle: QPointF, part: QPixmap) -> tuple[QPointF, QPixmap]:
            corner = middle * ratio - QPointF(part.width() / 2, part.height() / 2)
            return QPointF(round(corner.x()) / ratio, round(corner.y()) / ratio), part

        parts = [(QPointF(0, 0), _blank(wide, bool(entry.reward), ratio))]
        icon = _icon(entry, ratio)
        if icon:
            parts.append(around(QPointF(wide / 2, TOP + ICON / 2), icon))
        if entry.reward:
            parts.append(around(_reward_box(wide).center(), _reward(entry.reward, entry.amount, ratio)))
        room = min(round(wide_of(f'"{entry.name}"', 18)) + 4, wide - 2 * ROOM - 12)
        parts.append(around(QPointF(wide / 2, TOP + ICON + 4 + NAME / 2), _name(entry.name, room, ratio)))
        return parts

    @staticmethod
    def opened(entry: Entry, wide: float, ratio: float) -> QPixmap:
        return _opened(entry, wide, ratio)


# ---------------------------------------------------------- the page


class Combos(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.known = all_known()
        self._yours: list[Entry] = []
        self.search = Search("Search a combo or a bee")
        self.search.changed.connect(self._refresh)
        self.grid = Grid(Cards)
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.addWidget(Panel(self.grid, 14, BACK))

    def put(self, combos: list[Combo], cells: dict) -> None:
        """The combos of your own hive are at the top, apart from the others."""
        yours = of_your_hive(combos, cells, self.known)
        if yours != self._yours or not self.grid.items:
            self._yours = yours
            self._refresh()

    def _refresh(self, _=None) -> None:
        words, yours = self.search.entry.text().lower().split(), {entry.name for entry in self._yours}
        groups = self._yours, [entry for entry in self.known if entry.name not in yours]
        self.grid.put([[entry for entry in group if entry.fits(words)] for group in groups], f"Nothing found for \u201c{' '.join(words)}\u201d.")
