"""Hive combos, in the tab Collectables: a card for every combo like the ones in the game, and a field to search in them.

All combos are in combos.json. Their icons are in pictures/combos, and those of the rewards in pictures/rewards. On every
icon a bee is equally big, and all cards are equally big too.
"""
from __future__ import annotations

import re
from functools import lru_cache
from typing import NamedTuple

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QPainter, QPixmap
from PySide6.QtWidgets import QVBoxLayout, QWidget

from .cards import fill_box
from .draw import PICTURES, lines_of, paper, picture, put_picture, write
from .facts import HiveCombo, hive_combos
from .grid import Grid, Group, around
from .theme import INK, SOFT
from .widgets import Panel, Search

BACK, CARD, NAME, BOX = "#C4C8CB", "#E2E4E5", "#F8F8F9", "#BCC4C9"  # behind the cards, a card, and the parts of that
BEE, ON_ICON = 28, 64  # how high one bee is on a card, and in the files with the icons
HIGH, BEES, EDGE = 152, 142, 9  # how high a card is, how wide the part with the bees is, and the room around the boxes
BAR, REWARD = 32, 34  # how high the bar with the name is, and the reward in it


def in_order() -> list[HiveCombo]:
    """All of them: first the ones with the fewest bees, and those by their name."""
    return sorted(hive_combos(), key=lambda combo: (len(combo.bees), re.sub("[^a-z0-9 ]", "", combo.name.lower())))


def file_name(name: str) -> str:
    """The name of its icon, without what can't be in the name of a file."""
    return re.sub(" +", " ", re.sub("[^A-Za-z0-9 -]", "", name)).strip()


def _fits(combo: HiveCombo, words: list[str]) -> bool:
    everything = " ".join([combo.name, *combo.does, *combo.bees, combo.mutation and f"{combo.mutation} mutation", combo.reward]).lower()
    return all(word in everything for word in words)


# ---------------------------------------------------------- the parts of a card


@lru_cache(maxsize=300)
def _icon(combo: HiveCombo, ratio: float) -> QPixmap | None:
    icon = QPixmap(str(PICTURES / "combos" / f"{file_name(combo.name)}.png"))
    if icon.isNull():
        return None
    size = icon.size() * (BEE / ON_ICON * ratio)
    icon = icon.scaled(size, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
    icon.setDevicePixelRatio(ratio)
    return icon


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

    WIDE, GAP = 400, 10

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
    def _lay(cls, combo: HiveCombo, wide: float) -> tuple[QRectF, QPointF, float, list[Bonus]]:
        """Where the bar with its name is, and the corner of the bonuses with the size of their letters."""
        name = QRectF(BEES, EDGE, wide - BEES - EDGE, BAR)
        corner = QPointF(BEES, name.bottom() + 5)
        return name, corner, *cls._bonuses(combo.does, name.width(), cls.height(combo, wide) - EDGE - corner.y())

    @staticmethod
    def height(combo: HiveCombo, wide: float) -> float:
        icon = _icon(combo, 1.0)
        return max(HIGH, icon.height() + 6 if icon else 0)

    @staticmethod
    def boxes(p: QPainter, _, place: QRectF, __) -> None:
        fill_box(p, place, CARD, 8)

    @classmethod
    def parts(cls, combo: HiveCombo, wide: float, ratio: float) -> list[tuple[QPointF, QPixmap]]:
        high = cls.height(combo, wide)
        name, corner, size, bonuses = cls._lay(combo, wide)
        drawn, p = paper(name.width(), high, ratio)
        p.translate(-name.left(), 0)
        fill_box(p, name, NAME, 5)
        write(p, f'"{combo.name}"', name.left() + 9, name.center().y(), 17.5, INK, side="left", room=name.width() - 16 - REWARD)
        for box, lines in bonuses:
            fill_box(p, box.translated(corner), BOX, 5)
            middle = box.center() + corner
            for i, text in enumerate(lines):
                y = middle.y() + (i - (len(lines) - 1) / 2) * size * 1.24
                write(p, text, middle.x(), y, size, "#FFEC89", "bold", room=box.width() - 10, edge="#7E7445", thick=2.4)
        p.end()
        reward = around(QPointF(name.right() - REWARD / 2 - 3, name.center().y() + 1), _reward(combo.reward, combo.amount, ratio))
        parts, icon = [(name.topLeft() - QPointF(0, EDGE), drawn), reward], _icon(combo, ratio)
        return [*parts, around(QPointF(BEES / 2, high / 2), icon)] if icon else parts


# ---------------------------------------------------------- the page


class Combos(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.search = Search("Search a combo or a bee")
        self.search.changed.connect(self._refresh)
        self.grid = Grid(Cards, BACK)
        self.panel = Panel(self.grid, 14, BACK)
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.addWidget(self.panel)

    def show_cards(self) -> None:
        """The first time that you look at them."""
        if not self.grid.items:
            self._refresh()

    def _refresh(self, _=None) -> None:
        words = self.search.entry.text().lower().split()
        self.grid.put([Group([combo for combo in in_order() if _fits(combo, words)])], f"Nothing found for \u201c{' '.join(words)}\u201d.")
