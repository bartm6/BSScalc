"""The tab Market: what everybody sells, and what they want for it. All of that comes from Cloudflare, see worker/market.js.

A price is a number of Star Signs and a few items. What is for sale looks the same as in the tabs Collectables and User, only
with its price below it. A green dot says that the seller has HiveHub open. On the card is who that is, and the button to buy
it, see trades.py. What you sell yourself is in a tab of its own.
"""
from __future__ import annotations

import logging
import math
import re
import time
from typing import Callable, NamedTuple

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF

from . import theme
from .beequips import Pictures, by_event
from .cards import INK, LIGHT, BeequipCard, Card, fill_box
from .draw import draw_star, picture, put_picture, write
from .facts import BEEQUIPS, Beequip, Sticker, stickers_by_name
from .grid import Group
from .shelf import Icons
from .stickers import BOX, CELL, GROUPS, OVER, StickerCard, put_icon
from .widgets import wide_of

log = logging.getLogger(__name__)
LOOKING = "Looking what is for sale\u2026"
CLOSED = "The Market can't be reached now."
TESTING = True  # you can buy something from yourself, to try how that works. TESTING in wrangler.jsonc has to be the same
THERE, AWAY = "#2FBF62", "#8B98A0"  # the dot of somebody who has HiveHub open, and of who hasn't


class Offer(NamedTuple):
    """Something that somebody sells."""

    number: int
    item: str
    about: tuple[tuple[str, object], ...]  # what is on it, when it's a beequip
    amount: int
    signs: int  # the price: so many Star Signs
    wants: tuple[tuple[str, int], ...]  # and these items
    seller: str  # their number at Roblox
    name: str
    username: str
    online: bool = False  # whether they have HiveHub open. Not for your own

    @property
    def beequip(self) -> Beequip | None:
        return BEEQUIPS.get(self.item)

    @property
    def sticker(self) -> Sticker | None:
        return stickers_by_name().get(self.item)

    @property
    def beesmas(self) -> bool:
        return self.beequip.beesmas

    @property
    def level(self) -> int:
        return self.beequip.level

    @property
    def potential(self) -> str:
        """How many stars this beequip has."""
        return str(dict(self.about).get("Potential") or "")[:1]

    @property
    def words(self) -> str:
        """Everything that you can search for."""
        about = [str(one) for _, value in self.about for one in (value if isinstance(value, tuple) else [value])]
        if self.beequip:
            about += ["beequip", *self.beequip.bees, self.beequip.needs, "Beesmas" if self.beesmas else "Non-event"]
        else:
            about += [self.sticker.kind, self.sticker.event, self.sticker.boost, self.sticker.reward]
        return "\n".join([self.item, self.name, self.username, *(name for name, _ in self.wants), *["Star Sign"] * bool(self.signs), *about]).lower()


def _frozen(value):
    """Lists can't be compared as fast, and can't be the name of a picture that was drawn already."""
    return tuple(map(_frozen, value)) if isinstance(value, list) else value


def read_offer(said: dict) -> Offer | None:
    """What Cloudflare says about it, or None when this version of the app doesn't know something in it."""
    try:
        wants = tuple((str(name), int(amount)) for name, amount in said["wants"])
        about = tuple((str(name), _frozen(value)) for name, value in (said["about"] or {}).items())
        offer = Offer(
            int(said["id"]), str(said["item"]), about, int(said["amount"]), int(said["signs"]), wants, str(said["seller"]), str(said["name"]), str(said["username"])
        )  # fmt: skip
    except (LookupError, TypeError, ValueError, AttributeError):
        log.warning("There is an offer that can't be read: %.200s", said)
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
    """Everything that is for sale, as far as the app knows."""

    def __init__(self) -> None:
        self.version = 0  # of what it knows, by the number of Cloudflare
        self.offers: list[Offer] = []
        self.me = ""  # your number at Roblox, as long as you are logged in
        self.buying: Callable[[Offer], object | None] = lambda offer: None  # gives your trade when you want to buy this
        self._online: set[str] = set()  # who has HiveHub open
        self.words = LOOKING  # why there is nothing to see, or nothing when that is because nobody sells something
        self._since: dict[int, float] = {}  # when everything was offered

    def put(self, version: int, offers: list | None, online: set[str] = frozenset()) -> bool:
        """What Cloudflare said. Gives whether there is something new."""
        before, self.words, self._online = (self.offers, self.words), "", set(online)
        if offers is not None:
            self.version, self.offers = version, [offer for one in offers if (offer := read_offer(one))]
            self._since = {one["id"]: time.time() - one["age"] for one in offers if isinstance(one.get("age"), (int, float))}
        self.look_who_is_there()
        return before != (self.offers, self.words)

    def look_who_is_there(self) -> None:
        self.offers = [one._replace(online=one.seller in self._online and one.seller != self.me) for one in self.offers]

    def close(self) -> bool:
        """It can't be reached. What was there the last time stays."""
        before, self.words = self.words, self.words and CLOSED
        return before != self.words

    @property
    def yours(self) -> list[Offer]:
        return [one for one in self.offers if self.me and one.seller == self.me]

    def for_sale(self, item: str, about: tuple = ()) -> int:
        """How many of this you sell already."""
        return sum(one.amount for one in self.yours if (one.item, one.about) == (item, about))

    def ago(self, offer: Offer) -> str:
        """How long it's for sale."""
        seconds = time.time() - self._since.get(offer.number, time.time())
        for size, name in ((24 * 3600, "day"), (3600, "hour"), (60, "minute")):
            if seconds >= size:
                many = int(seconds / size)
                return f"{many} {name}{'s' * (many > 1)} ago"
        return "Just now"


# ---------------------------------------------------------- how a price looks


def draw_dot(p: QPainter, middle: QPointF, online: bool, r: float) -> None:
    p.setPen(QPen(QColor(INK), r * 0.32))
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


def _draw_price(p: QPainter, box: QRectF, offer: Offer) -> None:
    """In the middle of a small strip. What doesn't fit is only a number."""
    size, gap = box.height() * 0.92, 5
    parts = [(name, str(amount) if amount > 1 or not name else "") for name, amount in parts_of(offer.signs, offer.wants)]
    wide = lambda found, left: sum(size + (wide_of(text, 16, "bold") + 1) * bool(text) + gap for _, text in found) - gap + left * 24
    shown = len(parts)
    while shown > 1 and wide(parts[:shown], shown < len(parts)) > box.width() - 4:
        shown -= 1
    x = box.center().x() - wide(parts[:shown], shown < len(parts)) / 2
    look = dict(font="bold", side="left", edge=theme.INK, thick=3)
    for name, text in parts[:shown]:
        draw_thing(p, name, QPointF(x + size / 2, box.center().y()), size)
        x += size + 1
        if text:
            write(p, text, x, box.center().y() + 0.5, 16, "white", **look)
            x += wide_of(text, 16, "bold")
        x += gap
    if shown < len(parts):
        write(p, f"+{len(parts) - shown}", x, box.center().y() + 0.5, 15, "white", **look)


class Tiles(Pictures):
    """What is for sale, with the price below it. A sticker looks like in the Sticker Book, and a beequip like everywhere else,
    only with its potential in the corner, because no two of them are the same."""

    PRICE = 27  # how high the strip with the price is

    @classmethod
    def height(cls, one: Offer, wide: float) -> float:
        return cls.PRICE + (super().height(one, wide) if one.beequip else round(wide * 0.72))

    @classmethod
    def draw(cls, p: QPainter, one: Offer, wide: float, high: float, over: bool) -> None:
        strip, colour = QRectF(0, high - cls.PRICE, wide, cls.PRICE), "#5F6E79" if one.beequip else "#8C842B"
        fill_box(p, QRectF(0, 0, wide, high), colour, 7)
        if one.beequip:
            super().draw(p, one.beequip, wide, high - cls.PRICE, over)
            if one.potential:
                corner = QRectF(wide - 39, high - cls.PRICE - cls.NAME - 21, 32, 18)
                fill_box(p, corner, "#EAF5FC" if over else LIGHT, 5)
                write(p, one.potential, corner.left() + 10, corner.center().y() + 0.5, 15.5, INK)
                draw_star(p, QPointF(corner.right() - 10.5, corner.center().y() + 0.3), 7, INK)
        else:
            fill_box(p, QRectF(0, 0, wide, high - cls.PRICE), OVER if over else CELL, 7)
            put_icon(p, "stickers", one.item, QPointF(wide / 2, (high - cls.PRICE) / 2 + 1), (high - cls.PRICE) * 0.92)
            if one.amount > 1:
                write(p, f"x{one.amount}", wide - 6, high - cls.PRICE - 11, 17, "white", "bold", "right", edge=theme.INK, thick=3.4)
        _draw_price(p, strip.adjusted(3, 2, -3, -3), one)
        if one.online:
            draw_dot(p, QPointF(12.5, 12.5), True, 5.5)


# ---------------------------------------------------------- the cards


class Deal:
    """The price of something and who sells it. That is the same on both kinds of cards. On every card it's 321 wide."""

    WIDE, LINE, HEAD, SELLER, BUTTON = 321, 34, 40, 66, 44
    OWN = (("change", "Change price", "green"), ("out", "Take it out", "red"))
    BUY = (("buy", "Buy", "green"), ("profile", "Roblox profile", "light"))
    ASKED = (("", "Waiting for a yes", "light"), ("stop", "Stop", "red"))
    MEET = (("go", "Go to the server", "green"), ("stop", "Stop", "red"))
    TRY = (("buy", "Buy it yourself, to test", "light"),)

    def __init__(self, card: Card, fill: str) -> None:
        self._card, self._fill = card, fill

    @property
    def _offer(self) -> Offer:
        return self._card.values["Offer"]

    def _price(self) -> float:
        return self.HEAD + self.LINE * len(price_in_words(self._offer.signs, self._offer.wants)) + 8

    def _rows(self) -> list[tuple]:
        """The buttons: for every one what it does, what is on it and how it looks. One without the first doesn't work."""
        trade = {"asked": self.ASKED, "yes": self.MEET, "meeting": self.MEET}.get(self._card.values.get("Trade"))
        if not self._card.values.get("Own"):
            return [trade or self.BUY]
        return [self.OWN, *([trade or self.TRY] if TESTING else [])]

    def high(self) -> float:
        return self._price() + 10 + self.SELLER + (10 + self.BUTTON) * len(self._rows())

    def draw(self, p: QPainter) -> None:
        offer, card = self._offer, self._card
        box = QRectF(0, 0, self.WIDE, self._price())
        fill_box(p, box, self._fill, 9)
        write(p, f"Price for these {offer.amount}:" if offer.amount > 1 else "Price:", 12, 21, 20.5, INK, side="left")
        parts = zip(parts_of(offer.signs, offer.wants), price_in_words(offer.signs, offer.wants))
        for i, ((name, _), words) in enumerate(parts):
            y = self.HEAD + self.LINE * (i + 0.5)
            draw_thing(p, name, QPointF(30, y), 30)
            write(p, words, 54, y, 19, INK, side="left", room=self.WIDE - 66)
        y = box.bottom() + 10
        box = QRectF(0, y, self.WIDE, self.SELLER)
        fill_box(p, box, self._fill, 9)
        write(p, "Sold by:", 12, y + 21, 18, INK, side="left")
        write(p, card.get("Ago"), self.WIDE - 12, y + 21, 15, INK, side="right")
        if card.values.get("Own"):
            write(p, "You", 12, y + 47, 19, INK, side="left")
        else:
            draw_dot(p, QPointF(19, y + 47), offer.online, 6)
            name = offer.name if offer.name.lower() == offer.username.lower() else f"{offer.name} (@{offer.username})"
            write(p, name, 34, y + 47, 19, INK, side="left", room=self.WIDE - 46)
        for row in self._rows():
            y = (box.bottom() if row is self._rows()[0] else y + self.BUTTON) + 10
            wide = (self.WIDE - 10 * (len(row) - 1)) / len(row)
            for i, (part, text, look) in enumerate(row):
                card.deep_button(p, QRectF((wide + 10) * i, y, wide, self.BUTTON), part, text, 18, look, bool(part))


class StickerOffer(StickerCard):
    """A sticker that is for sale."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._deal = Deal(self, BOX)

    def _high(self) -> float:
        return self._top() + self._deal.high() + 13

    def draw(self, p: QPainter) -> None:
        self._draw_top(p)
        p.save()
        p.translate(self.LEFT, self._top())
        self._deal.draw(p)
        p.restore()


class BeequipOffer(BeequipCard):
    """A beequip that is for sale, with everything that is on it."""

    K = 421 / Deal.WIDE  # this card is wider

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._deal = Deal(self, LIGHT)

    def _tops(self) -> dict[str, float]:
        tops = super()._tops()
        tops["deal"], tops["end"] = tops["end"], tops["end"] + self._deal.high() * self.K + 20
        return tops

    def draw(self, p: QPainter) -> None:
        super().draw(p)
        p.save()
        p.translate(20, self._tops()["deal"])
        p.scale(self.K, self.K)
        self._deal.draw(p)
        p.restore()


# ---------------------------------------------------------- the pages


class ForSale(Icons):
    """What everybody sells."""

    HINT, NOBODY = "", ""  # what is in the field to search in, and what it says when there is nothing

    def __init__(self, stall: Stall, fill: str, back: str) -> None:
        self._on_stickers, self._on_beequips = StickerOffer(), BeequipOffer()
        super().__init__(self.HINT, Tiles, self._on_stickers, fill, back, "Click something to see its card.", self._on_beequips)
        self.stall = stall

    def card_for(self, one: Offer) -> Card:
        return self._on_beequips if one.beequip else self._on_stickers

    def about(self, one: Offer) -> dict:
        trade = self.stall.buying(one)
        about, known = {"Offer": one, "Ago": self.stall.ago(one), "Own": one in self.stall.yours, "Trade": trade.state if trade else ""}, one.beequip
        if not known:
            return about | {"Sticker": one.sticker, "Yours": (f"For sale: {one.amount}",)}
        about |= {"Beequip": known.name, "BeequipLevel": known.level, "BeequipColor": known.color, "BeequipLimit": known.limit}
        return about | {"BeequipTag": "Beesmas" * known.beesmas, "OnlyFor": list(known.bees), "Needs": known.needs} | dict(one.about)

    def again(self, one: Offer | None) -> Offer | None:
        """With another price it's still the same offer."""
        return next((other for other in self.grid.items if one and other.number == one.number), None)

    def offers(self) -> list[Offer]:
        """The ones that belong on this page."""
        raise NotImplementedError

    def _groups(self, offers: list[Offer]) -> list[Group]:
        raise NotImplementedError

    @property
    def NOTHING(self) -> str:
        return self.stall.words or self.NOBODY

    def groups(self, words: list[str]) -> list[Group]:
        return self._groups([one for one in self.offers() if all(word in one.words for word in words)])


def _cheapest_first(offers: list[Offer]) -> list[Offer]:
    """The same things next to each other, in the order of the game."""
    order = {name: i for i, name in enumerate(stickers_by_name())}
    return sorted(offers, key=lambda one: (order.get(one.item, 0), one.item, one.signs, len(one.wants), -one.number))


class StickersForSale(ForSale):
    HINT, NOBODY = "Search a sticker or player", "Nobody sells a sticker now."

    def offers(self) -> list[Offer]:
        return _cheapest_first([one for one in self.stall.offers if one.sticker])

    def _groups(self, offers: list[Offer]) -> list[Group]:
        return [Group([one for one in offers if one.sticker.kind == kind], name) for name, kind in GROUPS.items()]


class BeequipsForSale(ForSale):
    HINT, NOBODY = "Search a beequip or player", "Nobody sells a beequip now."

    def offers(self) -> list[Offer]:
        return [one for one in self.stall.offers if one.beequip]

    def _groups(self, offers: list[Offer]) -> list[Group]:
        return [Group(_cheapest_first(group.items), group.name) for group in by_event(offers)]


class YourOffers(ForSale):
    HINT, NOBODY = "Search in what you sell", "Click Sell on the card of a sticker or beequip in the tab User."

    @property
    def NOTHING(self) -> str:
        return super().NOTHING if self.stall.me else "Log in to sell your stickers and beequips."

    def offers(self) -> list[Offer]:
        return self.stall.yours

    def _groups(self, offers: list[Offer]) -> list[Group]:
        return [Group(_cheapest_first([one for one in offers if one.beequip]), "Beequips"), Group(_cheapest_first([one for one in offers if one.sticker]), "Stickers")]
