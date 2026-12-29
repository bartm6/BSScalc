"""Beequips, in the tab Collectables: a card for every beequip with everything it can have, and a field to search in them.

They look like the beequip screen of the game. Every size here is measured on that screen, with 150% display scaling.
"""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF
from PySide6.QtGui import QFontMetricsF, QPainter, QPixmap, QTransform
from PySide6.QtWidgets import QVBoxLayout, QWidget

from . import theme
from .cards import INK, LIGHT, BeequipCard, blend, fill_box, row_about
from .draw import lines_of, picture, put_picture, write
from .facts import BEEQUIPS, Beequip, Bonus
from .grid import Grid, paper
from .theme import game_font
from .widgets import Panel, Search

BODY = "#A8B8C3"
SCREEN = 461  # how wide the screen in the game is
LEFT, WIDE, GAP = 20, 421, 22  # the boxes on it, and the room between them
SAYS, STEP = 21.5, 29  # the size of what the game says about it, and from line to line
FACES, FACE = 6, 48.6  # so many next to each other, and from one to the next
BONUS, STRIPE = 25, 39  # the size of a bonus, and how high its stripe is


def colours_of(bonus: Bonus) -> tuple[str, str]:
    """The colour of a bonus and the edge around it: yellow for all bees, green for only this one, and red when it costs something."""
    if "-" in bonus.before:
        return "#FFC4BC", "#6E2C26"
    return ("#FFEC89", "#6F6640") if "Hive" in bonus.before else ("#C5FFCA", "#2D503B")


class Cards:
    WIDE = 279

    @staticmethod
    def _says(one: Beequip) -> list[str]:
        return lines_of(f"\u201c{one.says}\u201d", SAYS, WIDE - 40, "plain") if one.says else []

    @staticmethod
    def _bonuses(one: Beequip) -> list[tuple[Bonus, list[str], float]]:
        """Every bonus with its text in lines, and how high its stripe is."""
        found = [(bonus, lines_of(bonus.name, BONUS, WIDE - 52)) for bonus in one.bonuses]
        return [(bonus, lines, STRIPE + 30 * (len(lines) - 1)) for bonus, lines in found]

    @classmethod
    def _tops(cls, one: Beequip) -> dict[str, float]:
        """Where each box starts. A box without anything to show isn't there."""
        says = cls._says(one)
        tops, y = {}, 68 + GAP
        tops["about"], y = y, y + 193 + (len(says) * STEP + 8 if says else 0) + (46 if one.beesmas else 0) + GAP
        if one.bees:
            tops["only"], y = y, y + 64 + FACE * ((len(one.bees) - 1) // FACES) + GAP
        if one.needs:
            tops["needs"], y = y, y + 52 + GAP
        tops["bonuses"], y = y, y + 21 + sum(high + 6.4 for _, _, high in cls._bonuses(one)) + 20
        tops["end"] = y
        return tops

    @classmethod
    def height(cls, one: Beequip, wide: float) -> float:
        return cls._tops(one)["end"] * wide / SCREEN

    @staticmethod
    def boxes(p: QPainter, one: Beequip, place: QRectF) -> None:
        """All of it is one picture."""

    @classmethod
    def parts(cls, one: Beequip, wide: float, ratio: float) -> list[tuple[QPointF, QPixmap]]:
        tops, k = cls._tops(one), wide / SCREEN
        drawn, p = paper(wide, tops["end"] * k, ratio)
        p.scale(k, k)
        fill_box(p, QRectF(0, 0, SCREEN, tops["end"]), BODY, 10)
        p.save()
        p.setClipRect(QRectF(0, 0, SCREEN, 68))
        fill_box(p, QRectF(0, 0, SCREEN, 90), LIGHT, 10)
        p.restore()
        write(p, one.name, SCREEN / 2, 35, 38.6, INK, room=SCREEN - 40)
        cls._draw_about(p, tops["about"], one)
        if one.bees:
            y = tops["only"]
            fill_box(p, QRectF(LEFT, y, WIDE, 64 + FACE * ((len(one.bees) - 1) // FACES)), "#8F9DA5", 18)
            write(p, "Only For:", 35, y + 32, 22.2, INK, side="left")
            for i, bee in enumerate(one.bees):
                put_picture(p, picture("faces", bee), QPointF(159.5 + FACE * (i % FACES), y + 32 + FACE * (i // FACES)), 39)
        if one.needs:
            y = tops["needs"]
            fill_box(p, QRectF(LEFT, y, WIDE, 52), "#8F9DA5", 18)
            write(p, f"\u2022 {one.needs}", 35, y + 26, 22.2, INK, side="left", room=WIDE - 30)
        cls._draw_bonuses(p, tops["bonuses"], one)
        p.end()
        return [(QPointF(0, 0), drawn)]

    @classmethod
    def _draw_about(cls, p: QPainter, y: float, one: Beequip) -> None:
        says = cls._says(one)
        high = 193 + (len(says) * STEP + 8 if says else 0) + (46 if one.beesmas else 0)
        fill_box(p, QRectF(LEFT, y, WIDE, high), LIGHT, 18)
        view = QRectF(33, y + 13, 210, 167)
        fill_box(p, view, blend(view, "#75808C", "#8B98A0", down=True), 10)
        put_picture(p, picture("beequips", one.name), view.center(), 146)
        for i, (name, value) in enumerate((("Level", one.level), ("Color", one.color), ("Limit", one.limit))):
            row_about(p, QRectF(253, y + 13 + 57.5 * i, 175, 52), name, str(value))
        y += 193
        slanted, metrics = QTransform(1, 0, -0.2, 1, 0, 0), QFontMetricsF(game_font("plain", 100))
        for i, line in enumerate(says):  # the font has no slanted letters of its own
            p.save()
            p.translate(LEFT + WIDE / 2 - metrics.horizontalAdvance(line) * SAYS / 200, y + STEP * (i + 0.5))
            p.setTransform(slanted, True)
            write(p, line, 0, 0, SAYS, INK, "plain", "left")
            p.restore()
        if one.beesmas:
            BeequipCard.draw_tag(p, y + (len(says) * STEP + 8 if says else 0), "Beesmas")

    @classmethod
    def _draw_bonuses(cls, p: QPainter, y: float, one: Beequip) -> None:
        rows = cls._bonuses(one)
        fill_box(p, QRectF(LEFT, y, WIDE, 21 + sum(high + 6.4 for _, _, high in rows)), LIGHT, 18)
        top = y + 14
        for i, (bonus, lines, high) in enumerate(rows):
            if i:
                fill_box(p, QRectF(42, top - 8, 377, 10), "#96A5AD")
            fill_box(p, QRectF(35, top, 391, high), "#96A5AD", 7)
            colour, edge = colours_of(bonus)
            for j, text in enumerate(lines):
                write(p, text, 47, top + STRIPE / 2 + 30 * j, BONUS, colour, "bold", "left", room=WIDE - 52, edge=edge, thick=3.2)
            top += high + 6.4


class Beequips(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self._yours: list[str] = []
        self.search = Search("Search a beequip or a bee")
        self.search.changed.connect(self._refresh)
        self.grid = Grid(Cards, theme.SLATE)
        self.panel = Panel(self.grid, 14, theme.SLATE)
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.addWidget(self.panel)

    def put(self, cells: dict) -> None:
        """The ones that your bees wear are at the top, apart from the others."""
        yours = sorted({bee["Beequip"] for bee in cells.values() if bee.get("Beequip") in BEEQUIPS})
        if yours != self._yours or not self.grid.items:
            self._yours = yours
            self._refresh()

    @staticmethod
    def _fits(one: Beequip, words: list[str]) -> bool:
        about = [one.name, one.color, *one.bees, one.needs, one.says, "Beesmas" * one.beesmas, *(bonus.before + bonus.name for bonus in one.bonuses)]
        return all(word in " ".join(about).lower() for word in words)

    def _refresh(self, _=None) -> None:
        words = self.search.entry.text().lower().split()
        groups = [name for name in BEEQUIPS if name in self._yours], [name for name in BEEQUIPS if name not in self._yours]
        self.grid.put([[BEEQUIPS[name] for name in group if self._fits(BEEQUIPS[name], words)] for group in groups], f"Nothing found for \u201c{' '.join(words)}\u201d.")
