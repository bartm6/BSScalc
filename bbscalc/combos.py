"""Hive combos, in the tab Collectables: a card for every combo like the ones in the game, and a field to search in them.

All combos are in combos.json: their name, the bees that make them, the mutation that those need, what they do, and
what you get for discovering them. Their icons are in pictures/combos, and those of the rewards in pictures/rewards.
"""
from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass
from difflib import get_close_matches
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPixmap
from PySide6.QtWidgets import QScrollArea, QVBoxLayout, QWidget

from . import theme
from .draw import PICTURES, lines_of, picture, put_picture, write
from .hive import COMBO_COLOUR, PITCH, POINT, Combo, group_picture
from .widgets import Panel, Search

LIST = Path(__file__).with_name("combos.json")
BACK, CARD, BAR, BOX = "#C4C8CB", "#E2E4E5", "#F8F8F9", "#BCC4C9"  # behind the cards, a card, and its boxes
WIDE, GAP, ROOM = 270, 10, 8  # the smallest width of a card, the room between two cards and inside a card
TOP, ICON, SIDE = 10, 94, 68  # above the icon, how high it is, and how wide the part with the reward is
NAME, LINE = 24, 22  # the height of the bar with the name, and of a line of text
KEPT = 80  # so many drawn cards stay in memory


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
    known = []
    for one in json.loads(LIST.read_text(encoding="utf-8")):
        bees = tuple(one["bees"])
        cells = tuple((*place, bee.removeprefix("Gifted ")) for place, bee in zip(one.get("places", ()), bees))
        known.append(Entry(one["name"], tuple(one["does"]), bees, one.get("mutation", ""), one["reward"], one["amount"], cells))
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


class _Grid(QWidget):
    """The cards, as many next to each other as there is room for. Draws only the ones that you can see."""

    def __init__(self) -> None:
        super().__init__()
        self.entries: list[Entry] = []
        self.words = ""  # what it says when there are no cards
        self._places: list[QRectF] = []
        self._drawn: dict[tuple, QPixmap] = {}

    def put(self, entries: list[Entry]) -> None:
        self.entries = entries
        self._arrange()

    def resizeEvent(self, _) -> None:
        self._arrange()

    def _arrange(self) -> None:
        """Every next card goes where there is room first, so that there are no holes between long and short ones."""
        across = max(1, int((self.width() + GAP) // (WIDE + GAP)))
        wide = (self.width() - GAP * (across - 1)) / across
        lowest = [0.0] * across
        self._places = []
        for entry in self.entries:
            column = lowest.index(min(lowest))
            high = self._height(entry, wide)
            self._places.append(QRectF(column * (wide + GAP), lowest[column], wide, high))
            lowest[column] += high + GAP
        self.setMinimumHeight(math.ceil(max(0, max(lowest) - GAP)))
        self.update()

    @staticmethod
    def _boxes(entry: Entry, wide: float) -> list[list[str]]:
        return [lines_of(f"[Hive Bonus] {text}", 18, wide - 2 * ROOM - 14) for text in entry.texts]

    def _height(self, entry: Entry, wide: float) -> float:
        return TOP + ICON + 3 + NAME + sum(4 + 8 + LINE * len(box) for box in self._boxes(entry, wide)) + ROOM

    def paintEvent(self, event) -> None:
        p, ratio = QPainter(self), self.devicePixelRatioF()
        if not self.entries:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            write(p, self.words, self.width() / 2, self.height() / 2, 21, theme.SOFT, room=self.width() - 20)
        for entry, place in zip(self.entries, self._places):
            if place.intersects(QRectF(event.rect())):
                size = (round(place.width() * ratio), round(place.height() * ratio))
                if (entry, size) not in self._drawn:
                    while len(self._drawn) >= KEPT:
                        del self._drawn[next(iter(self._drawn))]
                    self._drawn[entry, size] = self._card(entry, place.width(), place.height(), size, ratio)
                p.drawPixmap(place.topLeft(), self._drawn[entry, size])

    def _card(self, entry: Entry, wide: float, high: float, size: tuple[int, int], ratio: float) -> QPixmap:
        drawn = QPixmap(*size)
        drawn.setDevicePixelRatio(ratio)
        drawn.fill(Qt.GlobalColor.transparent)
        p = QPainter(drawn)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        self._box(p, QRectF(0, 0, wide, high), CARD, 6)
        self._draw_icon(p, entry, QPointF(wide / 2, TOP + ICON / 2), wide - 2 * SIDE - 8, ratio)
        if entry.reward:
            self._draw_reward(p, entry, wide - SIDE / 2 - 5)

        y = TOP + ICON + 3
        self._box(p, QRectF(ROOM, y, wide - 2 * ROOM, NAME), BAR)
        write(p, f'"{entry.name}"', wide / 2, y + NAME / 2 + 0.5, 18, theme.INK, room=wide - 2 * ROOM - 12)
        y += NAME
        for lines in self._boxes(entry, wide):
            y += 4
            box = QRectF(ROOM, y, wide - 2 * ROOM, 8 + LINE * len(lines))
            self._box(p, box, BOX)
            for i, text in enumerate(lines):
                write(p, text, wide / 2, y + 4 + LINE * (i + 0.5), 18, "#FFEC89", "bold", room=box.width() - 8, edge="#7E7445", thick=2.2)
            y += box.height()
        p.end()
        return drawn

    @staticmethod
    def _box(p: QPainter, place: QRectF, colour: str, round_by: float = 4) -> None:
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(colour))
        p.drawRoundedRect(place, round_by, round_by)

    @staticmethod
    def _draw_icon(p: QPainter, entry: Entry, middle: QPointF, room: float, ratio: float) -> None:
        icon = QPixmap(str(PICTURES / "combos" / f"{file_name(entry.name)}.png"))  # not kept, because the whole card is
        if not icon.isNull():
            put_picture(p, icon, middle, min(room, ICON * icon.width() / icon.height()))
        elif entry.cells:  # its own bees will have to do
            cells = {(c, r): {"Bee": bee} for c, r, bee in entry.cells}
            columns, rows = [c for c, _ in cells], [r - 0.5 * (c % 2) for c, r in cells]
            cell = min(ICON / (max(rows) - min(rows) + 1.05), room / (PITCH * (max(columns) - min(columns) + 1) + POINT))
            bees = group_picture(Combo(entry.name, entry.texts, entry.colour, frozenset(cells)), cells, cell, ratio)
            shown = bees.deviceIndependentSize()
            p.drawPixmap(middle - QPointF(shown.width() / 2, shown.height() / 2), bees)

    @classmethod
    def _draw_reward(cls, p: QPainter, entry: Entry, x: float) -> None:
        """What you get for discovering it. As long as there is no icon of it, its name is below the box."""
        for y, word in ((14, "Discovery"), (28.5, "Reward")):
            write(p, word, x, y, 13.5, theme.INK)
        box = QRectF(x - 22, 39.5, 44, 44)
        cls._box(p, box, BOX, 5)
        icon = picture("rewards", file_name(entry.reward))
        if icon:
            put_picture(p, icon, box.center(), min(38, 38 * icon.width() / icon.height()))
            write(p, f"x{entry.amount}", box.right() - 3, box.bottom() - 8, 13.5, "white", "bold", side="right", edge=theme.INK, thick=2.6)
        else:
            write(p, f"x{entry.amount}", box.center().x(), box.center().y(), 19, "white", "bold", room=38, edge=theme.INK, thick=3)
            for i, text in enumerate(lines_of(entry.reward, 11, SIDE - 4)):
                write(p, text, x, box.bottom() + 7 + 10.5 * i, 11, theme.SOFT, "bold", room=SIDE - 2)


class Combos(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.known = all_known()
        self._yours: list[Entry] = []
        self.search = Search("Search a combo or a bee")
        self.search.changed.connect(self._refresh)
        self.grid = _Grid()
        scroll = QScrollArea(widgetResizable=True)
        scroll.setWidget(self.grid)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.addWidget(Panel(scroll, 14, BACK))
        self._scroll = scroll

    def put(self, combos: list[Combo], cells: dict) -> None:
        """The combos of your own hive come first."""
        yours = of_your_hive(combos, cells, self.known)
        if yours != self._yours or not self.grid.entries:
            self._yours = yours
            self._refresh()

    @property
    def everything(self) -> list[Entry]:
        names = {entry.name for entry in self._yours}
        return self._yours + [entry for entry in self.known if entry.name not in names]

    def _refresh(self, _=None) -> None:
        words = self.search.entry.text().lower().split()
        self.grid.words = f"Nothing found for \u201c{' '.join(words)}\u201d."
        self.grid.put([entry for entry in self.everything if entry.fits(words)])
        self._scroll.verticalScrollBar().setValue(0)
