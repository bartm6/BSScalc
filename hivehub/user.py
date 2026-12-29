"""The tab User: the beequips and stickers that Collect data found in your own game.

They look the same as in the tab Collectables, only with what yours have: their own bonuses and waxes, and how many you have.
"""
from __future__ import annotations

from typing import NamedTuple

from PySide6.QtGui import QPainter

from . import theme
from .beequips import Cards, by_event
from .cards import BeequipCard
from .facts import BEEQUIPS, stickers
from .grid import Grid, Group, Page
from .stickers import Icon, Stickers


# ---------------------------------------------------------- your beequips


class Worn(NamedTuple):
    """A beequip that one of your bees wears."""

    name: str
    level: int
    beesmas: bool
    about: tuple[tuple[str, object], ...]  # what is on its card
    high: float  # and how high that is


class _Cards:
    """The card of the tab Hive, but smaller."""

    WIDE, GAP, SIZE = Cards.WIDE, Cards.GAP, Cards.SIZE

    def __init__(self, card: BeequipCard) -> None:
        self._card = card

    def height(self, one: Worn, _) -> float:
        return one.high * self.SIZE + 34

    def size(self, one: Worn, _) -> tuple[float, float]:
        return BeequipCard.WIDTH * self.SIZE, one.high * self.SIZE

    def draw(self, p: QPainter, one: Worn, *_) -> None:
        p.scale(self.SIZE, self.SIZE)
        self._card.put(dict(one.about))
        self._card.draw(p)


class YourBeequips(Page):
    NOTHING = "Press Collect data to see the beequips of your bees here."
    SHOWN = "Beequip", "BeequipLevel", "BeequipColor", "BeequipLimit", "BeequipTag", "Potential", "Modifiers", "Waxes", "WaxKinds"

    def __init__(self) -> None:
        card = BeequipCard(None)  # nobody sees this one, it only draws
        super().__init__("Search a beequip or a bee", Grid(_Cards(card), theme.SLATE), theme.SLATE)
        card.setParent(self)
        self._card, self._bees = card, {}

    def put(self, bees: dict[tuple[int, int], dict]) -> None:
        """The bees that are in the hive now."""
        self._bees = bees
        self.renew()

    def _worn(self) -> list[Worn]:
        found = []
        for _, bee in sorted(self._bees.items()):
            known = BEEQUIPS.get(bee.get("Beequip"))
            if known:
                about = {"BeequipLevel": known.level, "BeequipColor": known.color, "BeequipLimit": known.limit, "WornBy": bee["Bee"]}
                about |= {name: tuple(bee[name]) if isinstance(bee[name], list) else bee[name] for name in self.SHOWN if name in bee}
                self._card.put(about)
                found.append(Worn(known.name, known.level, known.beesmas, tuple(about.items()), self._card.room()[1]))
        return found

    def groups(self, words: list[str]) -> list[Group]:
        everything = lambda one: " ".join(["Beesmas" if one.beesmas else "Non-event", *map(str, dict(one.about).values())]).lower()
        return by_event([one for one in self._worn() if all(word in everything(one) for word in words)])


# ---------------------------------------------------------- your stickers


class YourStickers(Stickers):
    """Your Sticker Book. What is in your Sticker Stack has a check in the tab Collectables."""

    NOTHING = "Press Collect data to see your stickers here."

    def about(self, one: Icon) -> dict:
        return super().about(one) | {"Yours": (f"In Book: {one.amount}",)}

    def groups(self, words: list[str]) -> list[Group]:
        """In the order of the game."""
        book = self.album.book or {}
        return [Group([Icon(one, book[one.name]) for one in stickers() if one.name in book and self.fits(one, words)], "Sticker Book")]
