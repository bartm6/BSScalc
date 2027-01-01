"""What is really yours: the hive, the Sticker Book, the Sticker Stack, the other beequips and what you wear, as Inspect hive found them
the last time.

It's on this computer, and when you are logged in it's in your account too (cloud.py).
"""
from __future__ import annotations

import json
import logging
import time
from typing import TYPE_CHECKING, Iterable, NamedTuple

from . import files
from .facts import BEEQUIPS
from .gear import Gear
from .hive import NOTHING, Contents
from .stickers import Album

if TYPE_CHECKING:
    from .market import About, Part

log = logging.getLogger(__name__)
KEPT = {"Case": "Beequip Case", "Storage": "Beequip Storage"}  # where the beequips are that no bee wears: for the macro, and in the game


class Yours(NamedTuple):
    """One of your own beequips."""

    name: str
    level: int
    beesmas: bool
    bee: str  # who wears it, or nothing
    where: str  # "Rad Bee" or "Beequip Case"
    place: tuple[int, int]  # the column and row of that bee, as the macro counts them, or 0 and a number. Two of them can be exactly the same
    about: tuple[tuple[str, object], ...]  # what is on its card

    SHOWN = "Beequip", "BeequipLevel", "BeequipColor", "BeequipLimit", "BeequipTag", "Potential", "Modifiers", "Waxes", "WaxKinds"
    SOLD = "Potential", "Modifiers", "Waxes", "WaxKinds"  # what other people see of that in the Market

    @property
    def sold(self) -> About:
        return tuple((name, value) for name, value in self.about if name in self.SOLD)


def beequips_of(bees: dict[tuple[int, int], dict], kept: dict[str, list[dict]]) -> list[Yours]:
    """The ones that these bees wear, and after those the ones that you keep. Their numbers are the same as in worker/market.js."""
    all_ = [(one, one["Bee"], f"{one['Bee']} Bee", (column + 1, row + 1)) for (column, row), one in sorted(bees.items())]
    loose = [(one, where) for name, where in KEPT.items() for one in kept.get(name, ())]
    all_ += [(one, "", where, (0, i)) for i, (one, where) in enumerate(loose, 1)]
    found = []
    for one, bee, where, place in all_:
        known = BEEQUIPS.get(one.get("Beequip"))
        if known:
            about = {"BeequipLevel": known.level, "BeequipColor": known.color, "BeequipLimit": known.limit, "WornBy": bee, "KeptIn": "" if bee else where}
            about |= {name: tuple(one[name]) if isinstance(one[name], list) else one[name] for name in Yours.SHOWN if name in one}
            found.append(Yours(known.name, known.level, known.beesmas, bee, where, place, tuple(about.items())))
    return found


def _only_shown(all_: list) -> list[dict]:
    """These beequips, with nothing on them that isn't on their cards."""
    return [{name: one[name] for name in Yours.SHOWN if name in one} for one in all_ if isinstance(one, dict) and one.get("Beequip") in BEEQUIPS]


def is_sign(name: str) -> bool:
    return name.endswith(" Star Sign")


class Having:
    """What you have to sell, or to give for something. That is what Inspect hive found the last time."""

    def __init__(self, book: dict[str, int] | None, beequips: list[Yours]) -> None:
        self.known = book is not None  # whether it ever looked in your Sticker Book
        self.book, self.beequips = book or {}, beequips

    @property
    def signs(self) -> int:
        return sum(amount for name, amount in self.book.items() if is_sign(name))

    def signs_with(self, wants: Iterable[Part]) -> int:
        """How many Star Signs are left when you give these items too."""
        return self.signs - sum(part.amount for part in wants if is_sign(part.name))

    def fitting(self, need: Part) -> list[Yours]:
        """Your beequips that are what this asks for."""
        return [one for one in self.beequips if one.name == need.name and BEEQUIPS[one.name].meets(dict(need.about), dict(one.sold))]

    def _enough(self, needs: list[Part], used: tuple[Yours, ...] = ()) -> bool:
        """Whether there is another beequip for each of these, without the ones that are used already."""
        if not needs:
            return True
        fits = [one for one in self.fitting(needs[0]) if one not in used]
        return needs.count(needs[0]) <= len(fits) and any(self._enough(needs[1:], (*used, one)) for one in fits)

    def choices(self, needs: list[Part], chosen: tuple[Yours, ...] = ()) -> list[Yours]:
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
        self.kept: dict[str, list[dict]] = {}  # the beequips that no bee wears, for every place in KEPT where it looked
        self.album = Album()
        self.gear = Gear()  # what is in the tab Equipment
        self.owner = ""  # the number of who was logged in when it was collected, or nothing when that was nobody
        self.when = 0.0  # when it was collected, by the clock of this computer. 0 when nothing was collected yet
        self.saved = 0  # the same by the clock of your account. 0 when it isn't in there yet
        self._seen: tuple[tuple, Having] | None = None  # what it looked at the last time, and what that is

    def found(self, owner: str) -> None:
        """Some of it was collected just now."""
        self.owner, self.when, self.saved = owner, time.time(), 0

    def keep(self, values: dict) -> bool:
        """The macro looked in your Beequip Case or in the Beequip Storage, or at what you wear. Gives whether something changed."""
        kept = self.kept | {name: _only_shown(values[name]) for name in KEPT if isinstance(values.get(name), list)}
        gear = self.gear.with_({name.lower(): value for name, value in values.items()})
        if (kept, gear) == (self.kept, self.gear):
            return False
        self.kept, self.gear = self.kept if kept == self.kept else kept, gear
        return True

    # ---------------------------------------------------------- and your account

    def is_of(self, person: str) -> bool:
        """When nobody was logged in, it's of who logs in first."""
        return self.owner in ("", person)

    def having(self) -> Having:
        """It only has to look again when something else was collected."""
        now = self.hive, self.kept, self.album.book
        if not self._seen or any(one is not other for one, other in zip(self._seen[0], now)):
            self._seen = now, Having(self.album.book, beequips_of(self.hive.cells, self.kept))
        return self._seen[1]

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
        gear = self.gear if self.is_of(person) else Gear()
        self._put(things or {})  # without something newer, what is here is from somebody else
        self.gear = gear.with_(things or {})  # an app before 0.41 doesn't know about that, and then it stays like it was
        self.owner, self.when, self.saved = person, time.time() if things else 0.0, collected
        return True

    # ---------------------------------------------------------- on this computer

    def _things(self) -> dict:
        kept = {name.lower(): self.kept.get(name) for name in KEPT}
        return {"hive": self.hive.bees(), "book": self.album.book, "stack": self.album.stack, **kept, **self.gear.things()}

    def _put(self, things: dict) -> None:
        self.hive = Contents.of(things.get("hive") or [])
        self.kept, self.gear = {}, Gear().with_(things)
        self.keep({name: things.get(name.lower()) for name in KEPT})
        self.album.book = self.album.stack = None
        self.album.put({"Book": things.get("book"), "Stack": things.get("stack")})

    def text(self) -> str:
        """To save it."""
        return json.dumps({"owner": self.owner, "when": self.when, "saved": self.saved, **self._things()}, ensure_ascii=False)

    def load(self) -> None:
        text = files.saved("mine")
        if text is None:  # nothing was collected yet
            return
        try:
            found = json.loads(text)
            self._put(found)
            self.owner, self.when, self.saved = str(found["owner"]), float(found["when"]), int(found["saved"])
        except (ValueError, LookupError, TypeError, AttributeError):
            log.exception("What you collected couldn't be read")
