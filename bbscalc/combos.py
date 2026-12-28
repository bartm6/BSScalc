"""The tab Hive combos: a small card for every combo, and a field to search in them.

All combos are in combos.json: their name, what they do and which bees make them. The combos of your own hive that
aren't in that list come from what the macro read.
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QScrollArea, QVBoxLayout, QWidget

from . import theme
from .draw import lines_of, write
from .hive import COMBO_COLOUR, PITCH, POINT, Combo, group_picture
from .widgets import Panel, Search

LIST = Path(__file__).with_name("combos.json")
WIDE, GAP, ROOM = 252, 10, 12  # the smallest width of a card, the room between two cards and inside a card
PICTURE, CELL = 122, 42  # the room for the bees, and how high one of them is at most
NAME, LINE = 36, 21  # the height of the bar with the name, and of a line of text
KEPT = 80  # so many drawn cards stay in memory


@dataclass(frozen=True)
class Entry:
    """One card. `bees` are (column, row, name), and the other values only change what a bee looks like."""

    name: str
    texts: tuple[str, ...]
    colour: str
    bees: tuple[tuple[int, int, str, str, bool], ...]  # column, row, name, level and whether it is gifted
    yours: bool = False  # whether it is in your hive

    def fits(self, words: list[str]) -> bool:
        everything = " ".join([self.name, *self.texts, *(bee[2] for bee in self.bees)]).lower()
        return all(word in everything for word in words)


def all_known() -> list[Entry]:
    """The list that comes with the program."""
    return [
        Entry(one["name"], tuple(one["does"]), one.get("colour", COMBO_COLOUR), tuple((c, r, bee, "", False) for c, r, bee in one["bees"]))
        for one in json.loads(LIST.read_text(encoding="utf-8"))
    ]


def of_your_hive(combos: list[Combo], cells: dict) -> list[Entry]:
    found = {}
    for combo in combos:
        bees = tuple((*cell, str(cells[cell].get("Bee", "")), str(cells[cell].get("Level", "")), bool(cells[cell].get("Gifted"))) for cell in sorted(combo.cells))
        found.setdefault(combo.title, Entry(combo.title, combo.texts, combo.colour, bees, True))
    return list(found.values())


class _Grid(QWidget):
    """Draws only the cards that you can see."""

    def __init__(self) -> None:
        super().__init__()
        self.entries: list[Entry] = []
        self._places: list[QRectF] = []
        self._drawn: dict[tuple, QPixmap] = {}

    def put(self, entries: list[Entry]) -> None:
        self.entries = entries
        self._arrange()

    def resizeEvent(self, _) -> None:
        self._arrange()

    def _arrange(self) -> None:
        across = max(1, int((self.width() + GAP) // (WIDE + GAP)))
        wide = (self.width() - GAP * (across - 1)) / across
        self._places, y = [], 0.0
        for start in range(0, len(self.entries), across):
            row = self.entries[start : start + across]
            high = max(self._height(entry, wide) for entry in row)
            self._places += [QRectF(i * (wide + GAP), y, wide, high) for i in range(len(row))]
            y += high + GAP
        self.setMinimumHeight(math.ceil(max(0, y - GAP)))
        self.update()

    @staticmethod
    def _blocks(entry: Entry, wide: float) -> list[list[str]]:
        return [lines_of(text, 17, wide - 2 * ROOM - 18) for text in entry.texts]

    def _height(self, entry: Entry, wide: float) -> float:
        return ROOM + PICTURE + 12 + NAME + (24 if entry.yours else 0) + sum(8 + 12 + LINE * len(block) for block in self._blocks(entry, wide)) + ROOM

    def paintEvent(self, event) -> None:
        p, ratio = QPainter(self), self.devicePixelRatioF()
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
        p.setPen(QPen(QColor(theme.EDGE), 2))
        p.setBrush(QColor("#E4E6E9"))
        p.drawRoundedRect(QRectF(1, 1, wide - 2, high - 2), 6, 6)

        cells = {(c, r): {"Bee": bee, "Level": level, "Gifted": gifted} for c, r, bee, level, gifted in entry.bees}
        columns, rows = [c for c, _ in cells], [r - 0.5 * (c % 2) for c, r in cells]
        cell = min(CELL, PICTURE / (max(rows) - min(rows) + 1.05), (wide - 40) / (PITCH * (max(columns) - min(columns) + 1) + POINT))
        bees = group_picture(Combo(entry.name, entry.texts, entry.colour, frozenset(cells)), cells, cell, ratio)
        shown = bees.deviceIndependentSize()
        p.drawPixmap(QPointF((wide - shown.width()) / 2, ROOM + (PICTURE - shown.height()) / 2), bees)

        y = ROOM + PICTURE + 12
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#343E48" if entry.yours else "#F8F9FA"))
        p.drawRoundedRect(QRectF(ROOM, y, wide - 2 * ROOM, NAME), 5, 5)
        write(p, f'"{entry.name}"', wide / 2, y + NAME / 2 + 0.5, 19, "#FFEA7A" if entry.yours else "#5B666E", "title", room=wide - 2 * ROOM - 16)
        y += NAME
        if entry.yours:
            write(p, "(In your hive)", wide / 2, y + 14, 15, "#5B666E", "title")
            y += 24
        for block in self._blocks(entry, wide):
            y += 8
            box = QRectF(ROOM, y, wide - 2 * ROOM, 12 + LINE * len(block))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#A9B7C0"))
            p.drawRoundedRect(box, 5, 5)
            for i, text in enumerate(block):
                write(p, text, wide / 2, y + 6 + LINE * (i + 0.5), 17, "#FFEE8C", "bold", room=box.width() - 12, edge="#6E6330", thick=2.6)
            y += box.height()
        p.end()
        return drawn


class Combos(QWidget):
    told = Signal()  # the words above it have to change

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
        box.addWidget(Panel(scroll, 14))
        self._scroll = scroll

    def put(self, combos: list[Combo], cells: dict) -> None:
        """Your own combos come first."""
        yours = of_your_hive(combos, cells)
        if yours != self._yours or not self.grid.entries:
            self._yours = yours
            self._refresh()

    @property
    def everything(self) -> list[Entry]:
        names = {entry.name for entry in self._yours}
        return sorted(self._yours, key=lambda e: e.name) + sorted((e for e in self.known if e.name not in names), key=lambda e: e.name)

    @property
    def about(self) -> str:
        words, found, count, yours = self.search.entry.text().strip(), len(self.grid.entries), len(self.everything), len(self._yours)
        many = lambda number: f"{number} combo{'' if number == 1 else 's'}"
        if words:
            return f"{found} of {many(count)}." if found else f"Nothing found for \u201c{words}\u201d."
        if not count:
            return "Press Grab hive to read the combos of your hive."
        return f"{many(count)}, {yours or 'none'} of them in your hive." if count > yours else f"{many(yours)} in your hive."

    def _refresh(self, _=None) -> None:
        words = self.search.entry.text().lower().split()
        self.grid.put([entry for entry in self.everything if entry.fits(words)])
        self._scroll.verticalScrollBar().setValue(0)
        self.told.emit()
