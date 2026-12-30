"""What is really yours: the hive, the Sticker Book and the Sticker Stack that Inspect hive found the last time.

It's on this computer, and when you are logged in it's in your account too (cloud.py).
"""
from __future__ import annotations

import json
import logging
import time
from typing import TYPE_CHECKING, Iterable, NamedTuple

from . import files
from .facts import BEEQUIPS, stars_in
from .hive import NOTHING, Contents
from .stickers import Album

if TYPE_CHECKING:
    from .market import About, Part

log = logging.getLogger(__name__)


class Worn(NamedTuple):
    """A beequip that one of your bees wears."""

    name: str
    level: int
    beesmas: bool
    bee: str
    cell: tuple[int, int]  # where that one is in the hive, because two of them can wear exactly the same
    about: tuple[tuple[str, object], ...]  # what is on its card

    SHOWN = "Beequip", "BeequipLevel", "BeequipColor", "BeequipLimit", "BeequipTag", "Potential", "Modifiers", "Waxes", "WaxKinds"
    SOLD = "Potential", "Modifiers", "Waxes", "WaxKinds"  # what other people see of that in the Market

    @property
    def sold(self) -> About:
        return tuple((name, value) for name, value in self.about if name in self.SOLD)

    @property
    def stars(self) -> int:
        return stars_in(dict(self.about))

    @property
    def place(self) -> tuple[int, int]:
        """The column and row of who wears it, as the macro counts them."""
        return self.cell[0] + 1, self.cell[1] + 1


def worn(cells: dict[tuple[int, int], dict]) -> list[Worn]:
    """The beequips of these bees."""
    found = []
    for cell, bee in sorted(cells.items()):
        known = BEEQUIPS.get(bee.get("Beequip"))
        if known:
            about = {"BeequipLevel": known.level, "BeequipColor": known.color, "BeequipLimit": known.limit, "WornBy": bee["Bee"]}
            about |= {name: tuple(bee[name]) if isinstance(bee[name], list) else bee[name] for name in Worn.SHOWN if name in bee}
            found.append(Worn(known.name, known.level, known.beesmas, bee["Bee"], cell, tuple(about.items())))
    return found


def is_sign(name: str) -> bool:
    return name.endswith(" Star Sign")


class Having:
    """What you have to sell, or to give for something. That is what Inspect hive found the last time."""

    def __init__(self, book: dict[str, int] | None, beequips: list[Worn]) -> None:
        self.known = book is not None  # whether it ever looked in your Sticker Book
        self.book, self.beequips = book or {}, beequips

    @property
    def signs(self) -> int:
        return sum(amount for name, amount in self.book.items() if is_sign(name))

    def signs_with(self, wants: Iterable[Part]) -> int:
        """How many Star Signs are left when you give these items too."""
        return self.signs - sum(part.amount for part in wants if is_sign(part.name))

    def fitting(self, need: Part) -> list[Worn]:
        """Your beequips that are what this asks for."""
        return [one for one in self.beequips if one.name == need.name and BEEQUIPS[one.name].meets(dict(need.about), dict(one.sold))]

    def _enough(self, needs: list[Part], used: tuple[Worn, ...] = ()) -> bool:
        """Whether there is another beequip for each of these, without the ones that are used already."""
        if not needs:
            return True
        fits = [one for one in self.fitting(needs[0]) if one not in used]
        return needs.count(needs[0]) <= len(fits) and any(self._enough(needs[1:], (*used, one)) for one in fits)

    def choices(self, needs: list[Part], chosen: tuple[Worn, ...] = ()) -> list[Worn]:
        """The ones that you can choose for the next one of these, so that there is one left for all of the others too."""
        fits = [one for one in self.fitting(needs[len(chosen)]) if one not in chosen]
        return [one for one in fits if self._enough(needs[len(chosen) + 1 :], (*chosen, one))]

    def lacks(self, price: list[Part]) -> tuple[int, ...]:
        """The numbers of the parts of this price that you don't have, or not enough of."""
        found, needs, signs = [], [], self.signs_with(price)
        for i, part in enumerate(price):
            if part.beequip:
                more = [*needs, *[part] * part.amount]
                if self._enough(more):
                    needs = more
                else:
                    found.append(i)
            elif self.known and part.amount > (self.book.get(part.name, 0) if part.name else signs):
                found.append(i)
        return tuple(found)


class Mine:
    def __init__(self) -> None:
        self.hive = NOTHING  # without what you changed in it after that
        self.album = Album()
        self.owner = ""  # the number of who was logged in when it was collected, or nothing when that was nobody
        self.when = 0.0  # when it was collected, by the clock of this computer. 0 when nothing was collected yet
        self.saved = 0  # the same by the clock of your account. 0 when it isn't in there yet
        self._seen: tuple[Contents, dict | None, Having] | None = None  # what it looked at the last time, and what that is

    def found(self, owner: str) -> None:
        """Some of it was collected just now."""
        self.owner, self.when, self.saved = owner, time.time(), 0

    # ---------------------------------------------------------- and your account

    def is_of(self, person: str) -> bool:
        """When nobody was logged in, it's of who logs in first."""
        return self.owner in ("", person)

    def having(self) -> Having:
        """It only has to look again when something else was collected."""
        if not self._seen or self._seen[0] is not self.hive or self._seen[1] is not self.album.book:
            self._seen = self.hive, self.album.book, Having(self.album.book, worn(self.hive.cells))
        return self._seen[2]

    def is_new_for(self, person: str) -> bool:
        """Whether it still has to go to the account of this person."""
        return bool(self.when) and not self.saved and self.is_of(person)

    def letter(self) -> dict:
        return {"age": max(0.0, time.time() - self.when), **self._things()}

    def take(self, person: str, collected: int, things: dict | None) -> bool:
        """What the account of this person says. `things` is something newer than what is here. Gives whether that took its place."""
        if things is None and self.is_of(person):
            self.owner, self.saved = person, collected
            return False
        self._put(things or {})  # without something newer, what is here is from somebody else
        self.owner, self.when, self.saved = person, time.time() if things else 0.0, collected
        return True

    # ---------------------------------------------------------- on this computer

    def _things(self) -> dict:
        return {"hive": self.hive.bees(), "book": self.album.book, "stack": self.album.stack}

    def _put(self, things: dict) -> None:
        self.hive = Contents.of(things.get("hive") or [])
        self.album.book = self.album.stack = None
        self.album.put({"Book": things.get("book"), "Stack": things.get("stack")})

    def text(self) -> str:
        """To save it."""
        return json.dumps({"owner": self.owner, "when": self.when, "saved": self.saved, **self._things()}, ensure_ascii=False)

    def load(self) -> None:
        text = files.saved("mine")
        try:
            if text is None:
                return self._load_from_before()
            found = json.loads(text)
            self._put(found)
            self.owner, self.when, self.saved = str(found["owner"]), float(found["when"]), int(found["saved"])
        except (ValueError, LookupError, TypeError, AttributeError):
            log.exception("What you collected couldn't be read")

    def _load_from_before(self) -> None:
        """Until version 0.14 it was in two files. And until version 0.12 the hive that you collected was the only one."""
        name = "hive" if files.saved("collected") is None else "collected"
        hive = Contents.read(files.saved(name))
        if name == "collected" or any("Bond" in bee for bee in hive.cells.values()):  # only the macro reads that
            self.hive = hive
        self.album.load(files.saved("stickers"))
        if self.hive.cells or self.album.book or self.album.stack:
            self.when = max(files.saved_at(name), files.saved_at("stickers"))
