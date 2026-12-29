"""The tab User: the beequips and stickers that Collect data found in your own game.

They look the same as in the tab Collectables, only with what yours have: their own bonuses and waxes, and how many you have.
"""
from __future__ import annotations

import json
import logging
from typing import NamedTuple

from PySide6.QtGui import QPainter

from . import theme
from .beequips import Cards, by_event
from .cards import BeequipCard
from .draw import write
from .facts import BEEQUIPS, Sticker, stickers
from .grid import Grid, Group, Page
from .stickers import Icons, Stickers

log = logging.getLogger(__name__)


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


class Yours(NamedTuple):
    """A sticker in your Sticker Book, or one in your Sticker Stack. Of those you can have only one."""

    sticker: Sticker
    amount: int = 0  # in the book


class _Icons(Icons):
    @staticmethod
    def draw(p: QPainter, one: Yours, wide: float, high: float, over: bool) -> None:
        Icons.draw(p, one.sticker, wide, high, over)
        if one.amount > 1:
            write(p, f"x{one.amount}", wide - 5, high - 11, 17, "white", "bold", "right", edge=theme.INK, thick=3.4)


class YourStickers(Stickers):
    """What you have comes from your own game, see collect_stickers() in the macro."""

    NOTHING = "Press Collect data to see your stickers here."
    ICONS = _Icons

    def __init__(self) -> None:
        super().__init__()
        self.book: dict[str, int] | None = None  # how many you have of each
        self.stack: dict[str, bool] | None = None  # whether each of them is in your Sticker Stack

    def put(self, values: dict) -> bool:
        """What the macro found. Gives whether something changed."""
        before = self.book, self.stack
        known = {one.name for one in stickers()}
        if isinstance(values.get("Book"), dict):
            self.book = {name: amount for name, amount in values["Book"].items() if name in known and isinstance(amount, int) and amount > 0}
        if isinstance(values.get("Stack"), dict):  # it can have missed some, and those stay as they were
            self.stack = (self.stack or {}) | {name: bool(there) for name, there in values["Stack"].items() if name in known}
        if before == (self.book, self.stack):
            return False
        self.renew()
        return True

    def saved(self) -> str:
        return json.dumps({"Book": self.book, "Stack": self.stack}, ensure_ascii=False)

    def load(self, text: str | None) -> None:
        try:
            self.put(json.loads(text or "{}"))
        except (ValueError, AttributeError):
            log.exception("The saved stickers couldn't be read")

    def about(self, one: Yours) -> dict:
        name, book, stack = one.sticker.name, self.book or {}, self.stack or {}
        return {"Sticker": one.sticker, "Yours": (f"In Book: {book.get(name, 0)}", f"In Stack: {'Yes' if stack.get(name) else 'No'}")}

    def groups(self, words: list[str]) -> list[Group]:
        """In the order of the game."""
        found, book, stack = [one for one in stickers() if self.fits(one, words)], self.book or {}, self.stack or {}
        return [
            Group([Yours(one, book[one.name]) for one in found if one.name in book], "Sticker Book"),
            Group([Yours(one) for one in found if stack.get(one.name)], "Sticker Stack"),
        ]
