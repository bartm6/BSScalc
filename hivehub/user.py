"""The tab User: the beequips and stickers that Collect data found in your own game.

It looks the same as in the tab Collectables, only with what yours have: their own bonuses and waxes, and how many you have. On
their cards is a button to sell them in the Market.
"""
from __future__ import annotations

from typing import NamedTuple

from PySide6.QtCore import QPointF
from PySide6.QtGui import QPainter

from .beequips import Beequips, Pictures, by_event
from .cards import BeequipCard
from .draw import picture, put_picture
from .facts import BEEQUIPS, stickers
from .grid import Group
from .market import Stall, same_beequip
from .stickers import Album, Icon, Stickers

SELL, SOLD = "Sell", "In the Market"  # what it says on that button

# ---------------------------------------------------------- your beequips


class Worn(NamedTuple):
    """A beequip that one of your bees wears."""

    name: str
    level: int
    beesmas: bool
    bee: str
    cell: tuple[int, int]  # where that one is in the hive, because two of them can wear exactly the same
    about: tuple[tuple[str, object], ...]  # what is on its card

    SOLD = "Potential", "Modifiers", "Waxes", "WaxKinds"  # what other people see of that in the Market

    @property
    def sold(self) -> dict:
        return {name: value for name, value in self.about if name in self.SOLD}

    @property
    def stars(self) -> int:
        return int((dict(self.about).get("Potential") or "0")[0])


class _Pictures(Pictures):
    """With the bee in the corner."""

    @classmethod
    def draw(cls, p: QPainter, one: Worn, wide: float, high: float, over: str) -> None:
        super().draw(p, one, wide, high, over)
        put_picture(p, picture("faces", one.bee), QPointF(wide - 19, high - cls.NAME - 15), 22)


class YourBeequips(Beequips):
    NOTHING = "Press Collect data to see the beequips of your bees here."
    SHOWN = "Beequip", "BeequipLevel", "BeequipColor", "BeequipLimit", "BeequipTag", "Potential", "Modifiers", "Waxes", "WaxKinds"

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
        same = [other for other in self.worn() if other.name == one.name and same_beequip(other.sold, one.sold)]
        for_sale = [offer for offer in self._stall.yours if not offer.buying and offer.item == one.name and same_beequip(dict(offer.about), one.sold)]
        return max(0, len(same) - len(for_sale))

    def worn(self) -> list[Worn]:
        found = []
        for cell, bee in sorted(self._bees.items()):
            known = BEEQUIPS.get(bee.get("Beequip"))
            if known:
                about = {"BeequipLevel": known.level, "BeequipColor": known.color, "BeequipLimit": known.limit, "WornBy": bee["Bee"]}
                about |= {name: tuple(bee[name]) if isinstance(bee[name], list) else bee[name] for name in self.SHOWN if name in bee}
                found.append(Worn(known.name, known.level, known.beesmas, bee["Bee"], cell, tuple(about.items())))
        return found

    def groups(self, words: list[str]) -> list[Group]:
        everything = lambda one: " ".join(["Beesmas" if one.beesmas else "Non-event", *map(str, dict(one.about).values())]).lower()
        return by_event([one for one in self.worn() if all(word in everything(one) for word in words)])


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
