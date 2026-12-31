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

from .cards import fill_box
from .draw import PICTURES, lines_of, picture, put_picture, put_sharp, write
from .facts import HiveCombo, hive_combos, mutation_colour
from .grid import Grid, Group, Page
from .theme import INK, SOFT
from .widgets import wide_of

CARD, NAME, BOX = "#EEF3F6", "#FFFFFF", "#B9C4CB"  # a card, and the parts of that
BEE, ON_ICON = 28, 64  # how high one bee is on a card, and in the files with the icons
HIGH, BEES, EDGE = 152, 142, 9  # how high a card is, how wide the part with the bees is, and the room around the boxes
BAR, REWARD = 32, 34  # how high the bar with the name is, and the reward in it


def in_order() -> list[HiveCombo]:
    """All of them: first the ones with the fewest bees, and those by their name."""
    return sorted(hive_combos(), key=lambda combo: (len(combo.bees), re.sub("[^a-z0-9 ]", "", combo.name.lower())))


def file_name(name: str) -> str:
    """The name of its icon, without what can't be in the name of a file."""
    return re.sub(" +", " ", re.sub("[^A-Za-z0-9 -]", "", name)).strip()


def needs(combo: HiveCombo) -> list[str]:
    """What it says when all bees need a mutation, like in the game. The mutation is between two *."""
    return [f"Requires *{combo.mutation}* Mutations"] if combo.mutation else []


def _fits(combo: HiveCombo, words: list[str]) -> bool:
    everything = " ".join([combo.name, *needs(combo), *combo.does, *combo.bees, combo.reward]).lower().replace("*", "")
    return all(word in everything for word in words)


# ---------------------------------------------------------- the parts of a card


def _icon(combo: HiveCombo, ratio: float) -> QPixmap | None:
    icon = QPixmap(str(PICTURES / "combos" / f"{file_name(combo.name)}.png"))
    if icon.isNull():
        return None
    size = icon.size() * (BEE / ON_ICON * ratio)
    icon = icon.scaled(size, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
    icon.setDevicePixelRatio(ratio)
    return icon


def _draw_reward(p: QPainter, spot: QRectF, combo: HiveCombo) -> None:
    """What you get for discovering it. As long as there is no icon of it, that is its name."""
    middle, icon = spot.center(), picture("rewards", file_name(combo.reward))
    if icon:
        put_picture(p, icon, middle - QPointF(0, 1), min(28, 28 * icon.width() / icon.height()))
    else:
        write(p, combo.reward, middle.x(), spot.top() + 12, 11, SOFT, "bold", room=REWARD)
    write(p, f"x{combo.amount}", spot.right() - 1, spot.bottom() - 6, 11, "white", "bold", side="right", edge=INK, thick=2.2)


def _draw_needs(p: QPainter, text: str, middle: QPointF, size: float, room: float) -> None:
    """The line about the mutation, with that one in its own colour."""
    wide = wide_of(text.replace("*", ""), size)
    size, x = size * min(1, room / wide), middle.x() - min(wide, room) / 2
    for i, part in enumerate(text.split("*")):
        write(p, part, x, middle.y(), size, mutation_colour(part) if i == 1 else INK, side="left", edge=INK if i == 1 else "", thick=size * 0.15)
        x += wide_of(part, size)


class Bonus(NamedTuple):
    """One of the things that a combo does, on its card. Or above those, what the bees need."""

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
        around, between = (1, 2) if len(texts) == 5 else (2, 3)  # above and below the lines, and between the boxes
        for size in (16.5 - 0.5 * i for i in range(13)):
            found = [[text] if "*" in text else lines_of(text, size, wide - 14) for text in texts]
            line = Cards._line(size, len(texts))
            left = high - around * len(texts) - between * (len(texts) - 1) - line * sum(map(len, found))
            if left >= 0:
                break
        boxes, y = [], 0.0
        for lines in found:
            each = line * len(lines) + around + left / len(texts)
            boxes.append(Bonus(QRectF(0, y, wide, each), lines))
            y += each + between
        return size, boxes

    @staticmethod
    def _line(size: float, boxes: int) -> float:
        """How high a line is. Five boxes only fit when everything is a bit closer together."""
        return size * (1.16 if boxes == 5 else 1.24)

    @staticmethod
    def height(_, __) -> float:
        return HIGH

    @staticmethod
    def size(_, wide: float) -> tuple[float, float]:
        return wide, HIGH

    @classmethod
    def _lay(cls, combo: HiveCombo, wide: float, high: float) -> tuple[QRectF, QPointF, float, list[Bonus]]:
        """Where the bar with its name is, and the corner of the bonuses with the size of their letters."""
        name = QRectF(BEES, EDGE, wide - BEES - EDGE, BAR)
        corner = QPointF(BEES, name.bottom() + 5)
        return name, corner, *cls._bonuses((*needs(combo), *combo.does), name.width(), high - EDGE - corner.y())

    @classmethod
    def draw(cls, p: QPainter, combo: HiveCombo, wide: float, high: float, _) -> None:
        name, corner, size, bonuses = cls._lay(combo, wide, high)
        fill_box(p, QRectF(0, 0, wide, high), CARD, 8)
        fill_box(p, name, NAME, 5)
        write(p, f'"{combo.name}"', name.left() + 9, name.center().y(), 17.5, INK, side="left", room=name.width() - 16 - REWARD)
        _draw_reward(p, QRectF(name.right() - REWARD - 3, name.center().y() + 1 - REWARD / 2, REWARD, REWARD), combo)
        for box, lines in bonuses:
            fill_box(p, box.translated(corner), BOX, 5)
            middle = box.center() + corner
            for i, text in enumerate(lines):
                y = middle.y() + (i - (len(lines) - 1) / 2) * cls._line(size, len(bonuses))
                if "*" in text:
                    _draw_needs(p, text, middle, size, box.width() - 10)
                else:
                    write(p, text, middle.x(), y, size, "#FFEC89", "bold", room=box.width() - 10, edge="#7E7445", thick=2.4)
        icon = _icon(combo, p.device().devicePixelRatioF())
        if icon:
            put_sharp(p, icon, QPointF(BEES / 2, high / 2))


# ---------------------------------------------------------- the page


class Combos(Page):
    def __init__(self, fill: str) -> None:
        super().__init__("Search a combo or a bee", Grid(Cards), fill)

    def groups(self, words: list[str]) -> list[Group]:
        return [Group([combo for combo in in_order() if _fits(combo, words)])]
