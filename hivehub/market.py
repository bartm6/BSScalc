"""What is in the Market: what people want to sell and what they want to buy. All of that comes from Cloudflare, see
worker/market.js.

A price is a number of Star Signs and a few items. How the Market looks is in listings.py, and what you can do there in shop.py.
"""
from __future__ import annotations

import logging
import math
import re
import time
from typing import Callable, NamedTuple

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF

from . import theme
from .cards import INK
from .draw import picture, put_picture
from .facts import BEEQUIPS, Beequip, Sticker, stickers_by_name

log = logging.getLogger(__name__)
LOOKING = "Looking what is in the Market\u2026"
CLOSED = "The Market can't be reached now."
TESTING = True  # you can trade with yourself, to try how that works. TESTING in wrangler.jsonc has to be the same
THERE, AWAY = "#3FA0FF", "#A9B4BB"  # the dot of somebody who has HiveHub open, and of who hasn't


class Offer(NamedTuple):
    """A listing: something that somebody wants to sell, or wants to buy."""

    number: int
    item: str
    about: tuple[tuple[str, object], ...]  # what is on it, when it's a beequip. Of what somebody wants, only how many stars it needs
    amount: int
    signs: int  # the price: so many Star Signs
    wants: tuple[tuple[str, int], ...]  # and these items
    seller: str  # the number at Roblox of who put it there
    name: str
    username: str
    online: bool = False  # whether they have HiveHub open
    rep: int = 0  # how many different people they sold something to
    buying: bool = False  # they want to have it, and the price is what they give for it

    @property
    def beequip(self) -> Beequip | None:
        return BEEQUIPS.get(self.item)

    @property
    def sticker(self) -> Sticker | None:
        return stickers_by_name().get(self.item)

    @property
    def potential(self) -> str:
        """How many stars this beequip has."""
        return str(dict(self.about).get("Potential") or "")[:1]

    @property
    def bonuses(self) -> tuple[str, ...]:
        return dict(self.about).get("Modifiers", ())

    @property
    def waxes(self) -> tuple[str, ...]:
        """The waxes that were used on it, such as "Soft Wax" or "Hard Wax, failed"."""
        return dict(self.about).get("WaxKinds", ())

    @property
    def words(self) -> str:
        """Everything that you can search for."""
        about = [self.sticker.kind, self.sticker.event] if self.sticker else [*self.beequip.bees, self.beequip.needs, *self.bonuses, *self.waxes]
        return "\n".join([self.item, self.name, self.username, *(name for name, _ in self.wants), *["Star Sign"] * bool(self.signs), *about]).lower()


def _frozen(value):
    """Lists can't be compared as fast, and can't be the name of a picture that was drawn already."""
    return tuple(map(_frozen, value)) if isinstance(value, list) else value


def read_offer(said: dict) -> Offer | None:
    """What Cloudflare says about it, or None when this version of the app doesn't know something in it."""
    try:
        wants = tuple((str(name), int(amount)) for name, amount in said["wants"])
        about = tuple((str(name), _frozen(value)) for name, value in (said["about"] or {}).items())
        price = int(said["amount"]), int(said["signs"]), wants
        who = str(said["seller"]), str(said["name"]), str(said["username"])
        offer = Offer(int(said["id"]), str(said["item"]), about, *price, *who, rep=int(said.get("rep") or 0), buying=bool(said.get("buying")))
    except (LookupError, TypeError, ValueError, AttributeError):
        log.warning("There is a listing that can't be read: %.200s", said)
        return None
    known = all(name in BEEQUIPS or name in stickers_by_name() for name in (offer.item, *(name for name, _ in wants)))
    return offer if known else None


def same_beequip(one: dict, other: dict) -> bool:
    """Whether these are the same, by what is on them. Cloudflare writes a bonus with the words of the list, and the app can have
    misread a letter of it. So only the amounts have to be the same."""
    amounts = lambda about: [re.findall(r"\d[\d,.]*", text) for text in about.get("Modifiers", ())]
    rest = lambda about: (about.get("Potential") or "", about.get("Waxes") or 0)
    return rest(one) == rest(other) and amounts(one) == amounts(other)


class Stall:
    """Everything that is in the Market, as far as the app knows."""

    def __init__(self) -> None:
        self.version = 0  # of what it knows, by the number of Cloudflare
        self.offers: list[Offer] = []  # the newest first
        self.me = ""  # your number at Roblox, as long as you are logged in
        self.asking: Callable[[Offer], object | None] = lambda offer: None  # gives your trade when you answered this listing
        self._online: set[str] = set()  # who has HiveHub open
        self.words = LOOKING  # why there is nothing to see, or nothing when that is because there are no listings
        self._since: dict[int, float] = {}  # when everything was put there

    def put(self, version: int, offers: list | None, online: set[str] = frozenset()) -> bool:
        """What Cloudflare said. Gives whether there is something new."""
        before, self.words, self._online = (self.offers, self.words), "", set(online)
        if offers is not None:
            self.version, self.offers = version, [offer for one in offers if (offer := read_offer(one))]
            self._since = {one["id"]: time.time() - one["age"] for one in offers if isinstance(one.get("age"), (int, float))}
        self.look_who_is_there()
        return before != (self.offers, self.words)

    def look_who_is_there(self) -> None:
        self.offers = [one._replace(online=one.seller in self._online or one.seller == self.me) for one in self.offers]

    def close(self) -> bool:
        """It can't be reached. What was there the last time stays."""
        before, self.words = self.words, self.words and CLOSED
        return before != self.words

    @property
    def yours(self) -> list[Offer]:
        return [one for one in self.offers if self.me and one.seller == self.me]

    def for_sale(self, item: str, about: tuple = ()) -> int:
        """How many of this you sell already."""
        return sum(one.amount for one in self.yours if not one.buying and (one.item, one.about) == (item, about))

    def ago(self, offer: Offer) -> str:
        """How long it's there."""
        seconds = time.time() - self._since.get(offer.number, time.time())
        for size, name in ((24 * 3600, "day"), (3600, "hour"), (60, "minute")):
            if seconds >= size:
                many = int(seconds / size)
                return f"{many} {name}{'s' * (many > 1)} ago"
        return "Just now"


# ---------------------------------------------------------- how a price looks


def draw_dot(p: QPainter, middle: QPointF, online: bool, r: float) -> None:
    """Blue when somebody has HiveHub open, and otherwise gray."""
    p.setPen(QPen(QColor(theme.INK), r * 0.34))
    p.setBrush(QColor(THERE if online else AWAY))
    p.drawEllipse(middle, r, r)


def draw_sign(p: QPainter, middle: QPointF, size: float) -> None:
    """For any Star Sign: a yellow star with a dark line around it and white around that, like the stickers in the game."""
    points = [middle + QPointF(math.sin(i * math.pi / 5 + 0.1), 0.05 - math.cos(i * math.pi / 5 + 0.1)) * size / 2 * (0.94 if i % 2 == 0 else 0.5) for i in range(10)]
    for colour, thick in (("white", 0.23), (INK, 0.13)):
        p.setPen(QPen(QColor(colour), size * thick, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.setBrush(QColor("#FFD83A"))
        p.drawPolygon(QPolygonF(points))


def draw_thing(p: QPainter, name: str, middle: QPointF, size: float) -> None:
    """A sticker or a beequip in a price. Without a name it's any Star Sign."""
    if not name:
        draw_sign(p, middle, size)
        return
    kind = "beequips" if name in BEEQUIPS else "stickers"
    found = picture(kind, name)
    if found:
        put_picture(p, found, middle, size * min(1, found.width() / found.height()))


def parts_of(signs: int, wants: tuple[tuple[str, int], ...]) -> list[tuple[str, int]]:
    """A price as the things in it and how many. A Star Sign has no name."""
    return [("", signs)] * bool(signs) + list(wants)


def price_in_words(signs: int, wants: tuple[tuple[str, int], ...]) -> list[str]:
    signs_ = [f"{signs} Star Sign{'s' * (signs > 1)}"] if signs else []
    return signs_ + [name if amount == 1 else f"{amount}x {name}" for name, amount in wants]
