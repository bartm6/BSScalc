"""Stickers, in the tab Collectables: small icons like in the Sticker Index of the game, and a field to search in them. A click
on one of them shows its card next to them, with what it gives and where it's from. Your own ones are in the tab User.
"""
from __future__ import annotations

import math
from functools import lru_cache

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QPainter, QPixmap
from PySide6.QtWidgets import QWidget

from . import theme
from .cards import Card, blend, fill_box
from .draw import PICTURES, lines_of, picture, put_picture, put_sharp, write
from .facts import Sticker, stickers
from .grid import Grid, Group, Page

CELL, OVER = "#B5AB38", "#C6BC3F"  # behind an icon, and with the mouse on it
BAR, BODY, BOX, INK = "#FFF940", "#EBD844", "#D8C441", "#26272B"
EVENT = {"Beesmas": "#D9555A", "Limited": "#8A6BD1"}
GROUPS = {"Cub Skins": "Cub Skin", "Hive Skins": "Hive Skin", "Vouchers": "Voucher", "Stickers": "Sticker"}  # like in the Index


class Icons:
    """The small icons, like in the Index."""

    WIDE, GAP = 64, 5

    @staticmethod
    def height(_, wide: float) -> float:
        return wide

    @staticmethod
    def size(_, wide: float) -> tuple[float, float]:
        return wide, wide

    @staticmethod
    def draw(p: QPainter, one: Sticker, wide: float, high: float, over: bool) -> None:
        fill_box(p, QRectF(0, 0, wide, high), OVER if over else CELL, 5)
        ratio, icon = p.device().devicePixelRatioF(), QPixmap(str(PICTURES / "stickers" / f"{one.name}.png"))
        size = round(wide * 0.92 * ratio)
        icon = icon.scaled(size, size, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        icon.setDevicePixelRatio(ratio)
        put_sharp(p, icon, QPointF(wide / 2, high / 2))


class StickerCard(Card):
    """What the game says about a sticker. Every size here is measured on that card, with 150% display scaling."""

    WIDE = 345
    LEFT, INSIDE = 12, 321  # where everything on it starts, and how wide that is
    PICTURE = QRectF(12, 66, 166, 139)
    SIZE, BIG, LINE = 18, 20.5, 24  # the sizes of the texts below the picture, and from line to line

    @classmethod
    @lru_cache(maxsize=50)
    def _texts(cls, one: Sticker) -> tuple[list[str], list[tuple[bool, str]]]:
        """What it gives, and where it's from: every line, with whether it's the first one of a way."""
        gives = [line for text in (f"Stack Boost: {one.boost}", f"Stack Reward: {one.reward}") for line in lines_of(text, cls.SIZE, cls.INSIDE, "title")]
        ways = [
            (not i, line) for way in one.ways or ("Nobody knows yet",) for i, line in enumerate(lines_of(way, cls.SIZE, cls.INSIDE - 40, "title"))
        ]  # fmt: skip
        return gives, ways

    def _where(self) -> QRectF:
        """The box with where it's from."""
        gives, ways = self._texts(self.values["Sticker"])
        return QRectF(self.LEFT, self.PICTURE.bottom() + 12 + self.LINE * len(gives) + 8, self.INSIDE, 40 + self.LINE * len(ways) + 8)

    def room(self, most: float = math.inf) -> tuple[float, float]:
        return self.WIDE, self._where().bottom() + 13

    def draw(self, p: QPainter) -> None:
        one, box = self.values["Sticker"], self._where()
        fill_box(p, QRectF(0, 0, self.WIDE, box.bottom() + 13), BODY, 8)
        p.save()
        p.setClipRect(QRectF(0, 0, self.WIDE, 54), Qt.ClipOperation.IntersectClip)
        fill_box(p, QRectF(0, 0, self.WIDE, 80), BAR, 8)
        p.restore()
        write(p, one.name, (self.WIDE - 44) / 2, 28, 29, INK, room=self.WIDE - 44 - 26)
        self.cross(p, self.WIDE - 47, 6, 42)

        fill_box(p, self.PICTURE, blend(self.PICTURE, "#997B0D", "#CAB226", down=True), 8)
        put_picture(p, picture("stickers", one.name), self.PICTURE.center(), 128)
        row, icon = QRectF(186, 66, 147, 30), picture("kinds", one.kind)
        for text in (one.kind, *self.values.get("Yours", ()), one.event):
            if text:
                left, middle, colour = row.left() + (36 if icon and text == one.kind else 9), row.center().y(), EVENT.get(text)
                fill_box(p, row, colour or BOX, 4)
                write(p, text, left, middle, 20, "white" if colour else INK, side="left", room=row.right() - left - 7)
                row.translate(0, 36.3)
        put_picture(p, icon, QPointF(204, 81), 25)

        gives, ways = self._texts(one)
        y = self.PICTURE.bottom() + 12 + self.LINE / 2
        for text in gives:
            write(p, text, self.LEFT + 2, y, self.SIZE, INK, side="left", room=self.INSIDE)
            y += self.LINE
        fill_box(p, box, BOX, 9)
        write(p, "Where it's from:", box.left() + 12, box.top() + 21, self.BIG, INK, side="left")
        y = box.top() + 40 + self.LINE / 2
        for first, text in ways:
            if first:
                write(p, "\u2022", box.left() + 13, y, 24, INK, side="left")
            write(p, text, box.left() + 28, y, self.SIZE, INK, side="left", room=self.INSIDE - 38)
            y += self.LINE


class _Shelf(QWidget):
    """The icons, and at the right the card of the one that you clicked, just like in the tab Hive."""

    ROOM = 16  # between the two

    def __init__(self, icons) -> None:
        super().__init__()
        self.grid = Grid(icons, theme.ALBUM, choosing=True)
        self.grid.setParent(self)
        self.card = StickerCard(self)

    def open(self, one, about: dict) -> None:
        """Show the card of one of them with this on it, or nothing."""
        self.grid.choose(one)
        if one:
            self.card.put(about)
            self._arrange()
        self.card.setVisible(one is not None)
        self.update()

    def resizeEvent(self, _) -> None:
        self.grid.setGeometry(0, 0, self.width() - StickerCard.WIDE - self.ROOM, self.height())
        self._arrange()

    def _arrange(self) -> None:
        if self.grid.chosen:
            self.card.fit(min(1, (self.height() - 1) / self.card.room()[1]), self.width() - StickerCard.WIDE, 0)

    def paintEvent(self, _) -> None:
        if self.grid.items and not self.grid.chosen:
            p = QPainter(self)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            write(p, "Click a sticker to see its card.", self.width() - StickerCard.WIDE / 2, self.height() / 2, 20, theme.INK, room=StickerCard.WIDE)


class Stickers(Page):
    ICONS = Icons

    def __init__(self) -> None:
        shelf = _Shelf(self.ICONS)
        super().__init__("Search a sticker", shelf.grid, theme.ALBUM, shelf)
        self.shelf, self.card = shelf, shelf.card
        self.grid.picked.connect(self.open)
        self.card.clicked.connect(lambda part: part == "close" and self.open(None))

    def about(self, one) -> dict:
        """What is on the card of one of the icons."""
        return {"Sticker": one}

    def open(self, one) -> None:
        self.shelf.open(one, self.about(one) if one else {})

    def refresh(self) -> None:
        super().refresh()
        if self.grid.chosen not in self.grid.items:
            self.open(None)
        self.shelf.update()

    @staticmethod
    def fits(one: Sticker, words: list[str]) -> bool:
        everything = "\n".join([one.name, one.kind, one.event, one.boost, one.reward, *one.ways]).lower()
        return all(word in everything for word in words)

    def groups(self, words: list[str]) -> list[Group]:
        """In the order of the game."""
        found = [one for one in stickers() if self.fits(one, words)]
        return [Group([one for one in found if one.kind == kind], name) for name, kind in GROUPS.items()]
