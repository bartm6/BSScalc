"""Stickers, in the tab Collectables: small icons like in the Sticker Index of the game, and a field to search in them. The ones
in your Sticker Stack have a green check. A click on one of them shows its card next to them, with what it gives and where it's
from. Your Sticker Book is in the tab User.
"""
from __future__ import annotations

import json
import logging
import math
from functools import lru_cache
from typing import NamedTuple

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QPainter, QPixmap

from . import theme
from .cards import Card, blend, fill_box
from .draw import PICTURES, lines_of, picture, put_picture, put_sharp, round_pen, write
from .facts import Sticker, stickers
from .grid import Group
from .shelf import Icons

log = logging.getLogger(__name__)

CELL, OVER, CHECK = "#B5AB38", "#C6BC3F", "#77B255"  # behind an icon, and with the mouse on it, and behind the check
BAR, BODY, BOX, INK = "#FFF940", "#EBD844", "#D8C441", "#26272B"
EVENT = {"Beesmas": "#D9555A", "Limited": "#8A6BD1"}
GROUPS = {"Cub Skins": "Cub Skin", "Hive Skins": "Hive Skin", "Vouchers": "Voucher", "Stickers": "Sticker"}  # like in the Index


class Album:
    """Your own stickers. They come from your game, see collect_stickers() in the macro."""

    def __init__(self) -> None:
        self.book: dict[str, int] | None = None  # how many you have of each in your Sticker Book
        self.stack: dict[str, bool] | None = None  # whether each of them is in your Sticker Stack

    def put(self, values: dict) -> bool:
        """What the macro found. Gives whether something changed."""
        before = self.book, self.stack
        known = {one.name for one in stickers()}
        if isinstance(values.get("Book"), dict):
            self.book = {name: amount for name, amount in values["Book"].items() if name in known and isinstance(amount, int) and amount > 0}
        if isinstance(values.get("Stack"), dict):  # it can have missed some, and those stay as they were
            self.stack = (self.stack or {}) | {name: bool(there) for name, there in values["Stack"].items() if name in known}
        return before != (self.book, self.stack)

    def saved(self) -> str:
        return json.dumps({"Book": self.book, "Stack": self.stack}, ensure_ascii=False)

    def load(self, text: str | None) -> None:
        try:
            self.put(json.loads(text or "{}"))
        except (ValueError, AttributeError):
            log.exception("The saved stickers couldn't be read")


class Icon(NamedTuple):
    sticker: Sticker
    amount: int = 1  # it says how many when there are more
    check: bool = False


def put_icon(p: QPainter, kind: str, name: str, middle: QPointF, size: float) -> None:
    """A small picture that is as sharp as it can be. For things that are only drawn once."""
    ratio, icon = p.device().devicePixelRatioF(), QPixmap(str(PICTURES / kind / f"{name}.png"))
    if not icon.isNull():
        icon = icon.scaled(round(size * ratio), round(size * ratio), Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        icon.setDevicePixelRatio(ratio)
        put_sharp(p, icon, middle)


class _Pictures:
    """The small icons, like in the Index."""

    WIDE, GAP = 64, 5

    @staticmethod
    def height(_, wide: float) -> float:
        return wide

    @staticmethod
    def size(_, wide: float) -> tuple[float, float]:
        return wide, wide

    @staticmethod
    def draw(p: QPainter, one: Icon, wide: float, high: float, over: bool) -> None:
        fill_box(p, QRectF(0, 0, wide, high), OVER if over else CELL, 5)
        put_icon(p, "stickers", one.sticker.name, QPointF(wide / 2, high / 2), wide * 0.92)
        if one.amount > 1:
            write(p, f"x{one.amount}", wide - 5, high - 11, 17, "white", "bold", "right", edge=theme.INK, thick=3.4)
        if one.check:
            side = wide * 0.27
            p.translate(wide - side - 2, high - side - 2)
            fill_box(p, QRectF(0, 0, side, side), CHECK, side * 0.16)
            p.setPen(round_pen("white", side * 0.15))
            p.drawPolyline([QPointF(side * 0.22, side * 0.54), QPointF(side * 0.42, side * 0.74), QPointF(side * 0.79, side * 0.27)])


class StickerCard(Card):
    """What the game says about a sticker. Every size here is measured on that card, with 150% display scaling."""

    WIDE = 345
    LEFT, INSIDE = 12, 321  # where everything on it starts, and how wide that is
    PICTURE = QRectF(12, 66, 166, 139)
    SIZE, BIG, LINE = 18, 20.5, 24  # the sizes of the texts below the picture, and from line to line
    SELL = 46  # how high the button to sell it is

    @classmethod
    @lru_cache(maxsize=50)
    def _gives(cls, one: Sticker) -> list[str]:
        """What it gives, line by line."""
        return [line for text in (f"Stack Boost: {one.boost}", f"Stack Reward: {one.reward}") for line in lines_of(text, cls.SIZE, cls.INSIDE, "title")]

    @classmethod
    @lru_cache(maxsize=50)
    def _ways(cls, one: Sticker) -> list[tuple[bool, str]]:
        """Where it's from: every line, with whether it's the first one of a way."""
        ways = one.ways or ("Nobody knows yet",)
        return [(not i, line) for way in ways for i, line in enumerate(lines_of(way, cls.SIZE, cls.INSIDE - 40, "title"))]

    def _top(self) -> float:
        """Where the boxes start, below what it gives."""
        return self.PICTURE.bottom() + 12 + self.LINE * len(self._gives(self.values["Sticker"])) + 8

    def _where(self) -> QRectF:
        """The box with where it's from."""
        return QRectF(self.LEFT, self._top(), self.INSIDE, 40 + self.LINE * len(self._ways(self.values["Sticker"])) + 8)

    def _high(self) -> float:
        return self._where().bottom() + 13 + (self.SELL + 11 if self.values.get("Sell") else 0)

    def room(self, most: float = math.inf) -> tuple[float, float]:
        return self.WIDE, self._high()

    def draw(self, p: QPainter) -> None:
        self._draw_top(p)
        self._draw_ways(p)
        if self.values.get("Sell"):
            self.deep_button(p, QRectF(self.LEFT, self._high() - 13 - self.SELL, self.INSIDE, self.SELL), "sell", self.values["Sell"])

    def _draw_top(self, p: QPainter) -> None:
        one = self.values["Sticker"]
        fill_box(p, QRectF(0, 0, self.WIDE, self._high()), BODY, 8)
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

        y = self.PICTURE.bottom() + 12 + self.LINE / 2
        for text in self._gives(one):
            write(p, text, self.LEFT + 2, y, self.SIZE, INK, side="left", room=self.INSIDE)
            y += self.LINE

    def _draw_ways(self, p: QPainter) -> None:
        box = self._where()
        fill_box(p, box, BOX, 9)
        write(p, "Where it's from:", box.left() + 12, box.top() + 21, self.BIG, INK, side="left")
        y = box.top() + 40 + self.LINE / 2
        for first, text in self._ways(self.values["Sticker"]):
            if first:
                write(p, "\u2022", box.left() + 13, y, 24, INK, side="left")
            write(p, text, box.left() + 28, y, self.SIZE, INK, side="left", room=self.INSIDE - 38)
            y += self.LINE


class Stickers(Icons):
    def __init__(self, album: Album, fill: str) -> None:
        super().__init__("Search a sticker", _Pictures, StickerCard(None), fill, theme.ALBUM, "Click a sticker to see its card.")
        self.album = album

    def about(self, one: Icon) -> dict:
        return {"Sticker": one.sticker}

    @staticmethod
    def fits(one: Sticker, words: list[str]) -> bool:
        everything = "\n".join([one.name, one.kind, one.event, one.boost, one.reward, *one.ways]).lower()
        return all(word in everything for word in words)

    def icons(self) -> list[Icon]:
        """All of them, in the order of the game."""
        stack = self.album.stack or {}
        return [Icon(one, check=stack.get(one.name, False)) for one in stickers()]

    def groups(self, words: list[str]) -> list[Group]:
        found = [one for one in self.icons() if self.fits(one.sticker, words)]
        return [Group([one for one in found if one.sticker.kind == kind], name) for name, kind in GROUPS.items()]
