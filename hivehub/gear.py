"""What you wear, your vouchers, the buffs that stay, your badges and your stats: what Inspect hive found about your character the last
time. The tab Equipment shows it (equipment.py).

It's saved, and kept in your account, in the same way as the macro gives it: lists with only texts and numbers in them.
"""
from __future__ import annotations

from typing import NamedTuple

from .facts import gear_names, part_of

RANKS = "Junior", "Cadet", "Hotshot", "Ace", "Master", "Grandmaster"  # of a badge
MOST = 250  # so many there are at most of anything, for when it comes from somewhere else


class Item(NamedTuple):
    """Something that you wear, or a voucher."""

    name: str
    gives: tuple[str, ...]  # every line that the game says about it


class Badge(NamedTuple):
    name: str
    rank: int  # 0 when you don't have it yet, and 5 is the highest
    gives: str  # "Convert Rate"
    amount: str  # how much of that you get now: "x2.5"
    goal: str  # how far you are: "1,263 / 5,000 Quests"
    part: float  # the same from 0 to 1

    @property
    def done(self) -> bool:
        return self.rank == len(RANKS) - 1


class Stat(NamedTuple):
    name: str
    value: str


def _texts(one: object, least: int) -> list[str]:
    """A row with only texts, or nothing when it isn't that."""
    right = isinstance(one, (list, tuple)) and len(one) >= least and all(isinstance(text, str) for text in one) and one[0]
    return [text[:200] for text in one[:40]] if right else []


def _items(all_: list) -> tuple[Item, ...]:
    return tuple(Item(one[0], tuple(one[1:])) for row in all_ if (one := _texts(row, 1)))


def _stats(all_: list) -> tuple[Stat, ...]:
    return tuple(Stat(*one[:2]) for row in all_ if (one := _texts(row, 2)))


def _badges(all_: list) -> tuple[Badge, ...]:
    found = []
    for row in all_:
        if isinstance(row, (list, tuple)) and len(row) == 6 and row[0] and isinstance(row[1], int) and isinstance(row[5], (int, float)):
            name, _, gives, amount, goal, part = row
            if _texts([name, gives, amount, goal], 4):
                rank, exact = min(max(0, row[1]), len(RANKS) - 1), part_of(goal)
                part = 1 if rank == len(RANKS) - 1 else min(1, max(0, part)) if exact is None else exact
                found.append(Badge(name, rank, gives, amount, goal, round(part, 4)))
    return tuple(found)


class Gear(NamedTuple):
    """Everything about your character. None for what it never found."""

    buffs: dict[str, int] | None = None  # {"Science Enhancement": 31}
    items: tuple[Item, ...] | None = None
    vouchers: tuple[Item, ...] | None = None
    badges: tuple[Badge, ...] | None = None
    stats: tuple[Stat, ...] | None = None

    def with_(self, things: dict) -> Gear:
        """The same with what is in there. What isn't, stays like it was."""
        found = {name: read(things[name][:MOST]) for name, read in _LISTS.items() if isinstance(things.get(name), list)}
        if isinstance(things.get("buffs"), dict):
            found["buffs"] = {name: things["buffs"][name] for name in gear_names().buffs if isinstance(things["buffs"].get(name), int)}
        return self._replace(**found)

    def things(self) -> dict:
        """To save it, and for your account."""
        return {name: [_row(one) for one in all_] if isinstance(all_, tuple) else all_ for name, all_ in self._asdict().items()}


_LISTS = {"items": _items, "vouchers": _items, "badges": _badges, "stats": _stats}


def _row(one: Item | Badge | Stat) -> list:
    return [one.name, *one.gives] if isinstance(one, Item) else list(one)


def sections(stats: tuple[Stat, ...]) -> dict[str, list[Stat]]:
    """These stats below the names that the game has above them. One that isn't known yet stays with the one before it."""
    above = {name: section for section, names in gear_names().stats.items() for name in names}
    found: dict[str, list[Stat]] = {}
    now = next(iter(gear_names().stats))
    for one in stats:
        now = above.get(one.name, now)
        found.setdefault(now, []).append(one)
    return found
