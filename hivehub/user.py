"""The tab User: the beequips and stickers that Collect data found in your own game.

It looks the same as in the tab Collectables, only with what yours have: their own bonuses and waxes, and how many you have. On
their cards is a button to sell them in the Market.
"""
from __future__ import annotations

from PySide6.QtCore import QPointF
from PySide6.QtGui import QPainter

from .beequips import Beequips, Pictures, by_event
from .cards import BeequipCard
from .draw import picture, put_picture
from .facts import stickers
from .grid import Group
from .market import Stall
from .mine import Worn, worn
from .stickers import Album, Icon, Stickers

SELL, SOLD = "Sell", "In the Market"  # what it says on that button

# ---------------------------------------------------------- your beequips


class _Pictures(Pictures):
    """With the bee in the corner."""

    @classmethod
    def draw(cls, p: QPainter, one: Worn, wide: float, high: float, over: str) -> None:
        super().draw(p, one, wide, high, over)
        put_picture(p, picture("faces", one.bee), QPointF(wide - 19, high - cls.NAME - 15), 22)


class YourBeequips(Beequips):
    NOTHING = "Press Collect data to see the beequips of your bees here."

    def __init__(self, fill: str, stall: Stall) -> None:
        super().__init__(fill, _Pictures, BeequipCard)
        self._bees: dict[tuple[int, int], dict] = {}
        self._stall = stall

    def put(self, bees: dict[tuple[int, int], dict]) -> None:
        """The bees of the last time that you collected your data. What you change in the hive after that isn't yours."""
        self._bees = bees
        self.renew()

    def about(self, one: Worn) -> dict:
        return dict(one.about) | {"Sell": SELL if self.to_sell(one) else SOLD}

    def to_sell(self, one: Worn) -> int:
        """How many of exactly this one you don't sell yet."""
        return self._stall.left_of(one, worn(self._bees))

    def groups(self, words: list[str]) -> list[Group]:
        everything = lambda one: " ".join(["Beesmas" if one.beesmas else "Non-event", *map(str, dict(one.about).values())]).lower()
        return by_event([one for one in worn(self._bees) if all(word in everything(one) for word in words)])


# ---------------------------------------------------------- your stickers


class YourStickers(Stickers):
    """Your Sticker Book. What is in your Sticker Stack has a check in the tab Collectables."""

    NOTHING = "Press Collect data to see your stickers here."

    def __init__(self, album: Album, fill: str, stall: Stall) -> None:
        super().__init__(album, fill)
        self._stall = stall

    def about(self, one: Icon) -> dict:
        return super().about(one) | {"Yours": (f"In Book: {one.amount}",), "Sell": SELL if self.to_sell(one) else SOLD}

    def to_sell(self, one: Icon) -> int:
        """How many of them you don't sell yet."""
        return max(0, one.amount - self._stall.for_sale(one.sticker.name))

    def icons(self) -> list[Icon]:
        book = self.album.book or {}
        return [Icon(one, book[one.name]) for one in stickers() if one.name in book]
