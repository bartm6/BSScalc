"""What you see when you put something in the Market, when you change that, or when you offer something to a seller.

At the right is a card with what you sell or want to buy, and what you want or give for it. At the left is everything that you
can click for that. Of a beequip that you want, you can also say what it needs to have (wish.py). And everything that you sell or
give has to be yours: then only what Collect data found is there to click.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, replace
from typing import Callable, NamedTuple

from PySide6.QtCore import QPointF, QRectF, Signal
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QWidget

from . import theme
from .cards import INK, LIGHT, Card, blend, fill_box, framed, written
from .draw import draw_stars, lines_of, picture, put_picture, write
from .facts import BEEQUIPS, stars_in, stickers
from .grid import Grid, Group
from .listings import OwnRows
from .market import About, Offer, Part, draw_potential, draw_thing, potential_wide
from .mine import Having, Worn
from .shelf import show
from .stickers import CELL, GROUPS, OVER, put_icon
from .widgets import Button
from .wish import WishCard, stars_or_more

ITEMS, EACH, SIGNS = 4, 99, 9999  # in one price: different items, of each of them, and Star Signs. Cloudflare says no to more
MANY = 999  # of a sticker, that you can want to buy


@dataclass(frozen=True)
class Sale:
    """What you are selling, and what you want for it so far. Or what you want to buy and what you give for that. Or what you offer
    for something that somebody else sells."""

    item: str = ""  # nothing as long as you didn't choose it
    most: int = 1  # so many of it you can sell or buy
    bee: tuple[int, int] | None = None  # who wears it, as the column and row of the macro, when you sell a beequip
    about: About = ()  # what is on that beequip, or what the one that you want to buy needs to have
    number: int = 0  # of the listing that you change
    amount: int = 1
    signs: int = 0
    wants: tuple[Part, ...] = ()
    buying: bool = False
    offer: Offer | None = None  # what somebody else sells

    @property
    def beequip(self) -> bool:
        return self.item in BEEQUIPS

    @property
    def needs(self) -> list[str]:
        """The bonuses of a beequip that you want to buy: what it needs to have, together with what every one has."""
        return BEEQUIPS[self.item].at_least(dict(self.about).get("Modifiers", ())) if self.buying and self.beequip else []

    @property
    def giving(self) -> bool:
        """Whether you pay the price yourself, so everything in it has to be yours."""
        return self.buying or self.offer is not None

    @property
    def complete(self) -> bool:
        return bool(self.item and (self.signs or self.wants))

    @property
    def price(self) -> dict:
        """For Cloudflare."""
        return {"signs": self.signs, "wants": [part.letter() for part in self.wants]}

    def letter(self) -> dict:
        """For Cloudflare, to put it in the Market."""
        about = Part(self.item, 1, self.about).letter()[2:]
        what = {"buying": True, "about": about[0] if about else None} if self.buying else {"bee": self.bee and list(self.bee)}
        return {"item": self.item, "amount": self.amount, **self.price, "instead": self.number or None, **what}

    def more(self, name: str, step: int = 1, most: int = EACH) -> Sale:
        """With one more or less of a sticker in the price."""
        wants = list(self.wants)
        at = next((i for i, part in enumerate(wants) if part.name == name), len(wants))
        if at == len(wants) and len(wants) < ITEMS:
            wants.append(Part(name, 0))
        if at < len(wants):
            wants[at] = Part(name, min(EACH, most, wants[at].amount + step))
        return replace(self, wants=tuple(part for part in wants if part.amount > 0))


# ---------------------------------------------------------- what you can click


class Thing(NamedTuple):
    """Something that you can click."""

    name: str
    chosen: int = 0  # so many of it are in the price now
    have: int = 0  # so many you have, when it has to be yours


class _Things:
    """All of them as small icons, in colours that fit the page."""

    WIDE, GAP = 64, 5

    def __init__(self, back: str) -> None:
        self._colours = {theme.SLATE: ("#A9BAC6", "#BCCBD5"), theme.MOSS: ("#A8B797", "#B9C6AA")}.get(back, (CELL, OVER))

    @staticmethod
    def height(_, wide: float) -> float:
        return wide

    @staticmethod
    def size(_, wide: float) -> tuple[float, float]:
        return wide, wide

    def draw(self, p: QPainter, one: Thing, wide: float, high: float, over: str) -> None:
        fill_box(p, QRectF(0, 0, wide, high), "#7BE3B3" if one.chosen else self._colours[bool(over)], 5)
        put_icon(p, "beequips" if one.name in BEEQUIPS else "stickers", one.name, QPointF(wide / 2, high / 2), wide * 0.9)
        words = f"{one.chosen}/{one.have}" if one.chosen and one.have > 1 else f"x{one.chosen or one.have}"
        if one.chosen or one.have > 1:
            write(p, words, wide - 5, high - 11, 17, "white", "bold", "right", edge=theme.INK, thick=3.4)


# ---------------------------------------------------------- the card


class PriceCard(Card):
    """What you sell or want to buy, and for how much. It looks like the lists to choose a bee or a beequip from."""

    WIDE = 461
    WHAT, PRICE = 150, 236  # how high those two boxes are, without what is in them about beequips
    SLOT = 86, 78  # of an item in the price
    BONUS, LINE = 29, 22  # from bonus to bonus, and from line to line

    @property
    def _sale(self) -> Sale:
        return self.values["Sale"]

    # ---------------------------------------------------------- where everything is

    def _more_about_it(self) -> list[str]:
        """What the seller asks, when you offer something else for it."""
        offer = self._sale.offer
        return lines_of(f"{offer.name} asks: {', '.join(part.words for part in offer.price)}", 19, 390, "title") if offer else []

    def _more_about_the_price(self) -> list[str]:
        """What is on the beequips in the price, or what they need to have."""
        found = []
        for part in self._sale.wants:
            if part.name in BEEQUIPS:
                stars = int(part.potential or 0)
                many = f"{stars} star{'s' * (stars != 1)}" if self._sale.giving else stars_or_more(stars)
                words = [many] * bool(stars or self._sale.giving or not part.bonuses) + list(part.bonuses)
                found += lines_of(f"{part.name}: {', '.join(words)}", 17.5, 390, "title")
        return found

    def _tops(self) -> dict[str, float]:
        """Where everything starts. As long as there is no item, there is no price."""
        sale, tops, y = self._sale, {}, 86.0
        if not sale.number and not sale.offer:
            tops["kinds"], y = y, y + 46 + 14
        wishes = len(sale.needs)
        tops["what"], y = y, y + self.WHAT + (self.BONUS * wishes + 9) * bool(wishes) + (self.LINE * len(self._more_about_it()) + 8) * bool(sale.offer) + 18
        if sale.item:
            more = self._more_about_the_price()
            tops["price"], y = y, y + self.PRICE + (self.LINE * len(more) + 6) * bool(more) + 18
            tops["button"], y = y, y + 58 + 42
        return tops | {"end": y}

    def room(self, most: float = math.inf) -> tuple[float, float]:
        return self.WIDE, self._tops()["end"]

    # ---------------------------------------------------------- drawing

    def draw(self, p: QPainter) -> None:
        sale, tops, busy = self._sale, self._tops(), self.values.get("Busy")
        framed(p, QRectF(0, 0, self.WIDE, tops["end"]), "#86939C", "#A8B8C3")
        fill_box(p, QRectF(3, 3, self.WIDE - 6, 65), LIGHT)
        write(p, "Make an offer" if sale.offer else "Change your offer" if sale.number else "New offer", 199, 36, 38.6, INK, room=370)
        self.cross(p, 400)
        if "kinds" in tops:
            self._draw_kinds(p, tops["kinds"], sale.buying)
        self._draw_what(p, tops["what"], (tops["price"] if sale.item else tops["end"]) - 18 - tops["what"], sale)
        if not sale.item:
            return
        self._draw_price(p, tops["price"], tops["button"] - 18 - tops["price"], sale)
        words = "One moment\u2026" if busy else "Send your offer" if sale.offer else "Save it" if sale.number else "Put it in the Market"
        self.deep_button(p, QRectF(20, tops["button"], 421, 58), "sell", words, 28, works=sale.complete and not busy)
        words = f"{sale.offer.name} gets a message, and says yes or no." if sale.offer else "Everybody can see your Roblox name with it."
        write(p, words, self.WIDE / 2, tops["button"] + 58 + 20, 18.5, INK, room=421)

    def _draw_kinds(self, p: QPainter, y: float, buying: bool) -> None:
        """Whether you sell something or want to buy it."""
        for i, words in enumerate(("I want to sell", "I want to buy")):
            box, on = QRectF(20 + 210.5 * i, y, 210.5, 46), i == buying
            over = self.spot(p, f"kind:{i}", box)
            framed(p, box.adjusted(-1.5 * i, 0, 1.5 * (1 - i), 0), theme.EDGE, theme.YELLOW if on else "#A3964F" if over else theme.OLIVE)
            write(p, words, box.center().x(), box.center().y() + 1, 23, INK if on else "white", edge="" if on else theme.OLIVE_EDGE, thick=3)

    def _draw_what(self, p: QPainter, top: float, high: float, sale: Sale) -> None:
        fill_box(p, QRectF(20, top, 421, high), LIGHT, 18)
        view, x, room = QRectF(33, top + 12, 150, 126), 198, 232
        fill_box(p, view, blend(view, "#75808C", "#8B98A0", down=True), 10)
        if not sale.item:
            write(p, "?", view.center().x(), view.center().y(), 70, "#C9D6DF")
            for i, text in enumerate(("Click at the left", f"what you want to {'buy' if sale.buying else 'sell'}")):
                write(p, text, x, top + 62 + 28 * i, 22, INK, side="left", room=room)
            return
        found = picture("beequips" if sale.beequip else "stickers", sale.item)
        put_picture(p, found, view.center(), min(136, 112 * found.width() / found.height()))
        if not sale.number and not sale.offer:
            self._draw_less(p, view, "other", self.spot(p, "other", view))
        lines = lines_of(sale.item, 25, room, "title")[:2]
        for i, text in enumerate(lines):
            write(p, text, x, top + 38 + 26 * (i - (len(lines) - 1) / 2), 25, INK, side="left", room=room)
        if sale.beequip:
            self._draw_beequip(p, top, sale)
        elif sale.offer:
            write(p, f"{sale.amount} of them" if sale.amount > 1 else "One of them", x, top + 90, 21, INK, side="left")
        elif sale.most > 1:
            write(p, "How many?", x, top + 78, 20, INK, side="left")
            self.stepper(p, QRectF(x, top + 93, 230, 44), "amount", str(sale.amount))
        else:
            write(p, "The only one that you", x, top + 82, 20, INK, side="left", room=room)
            write(p, "can sell now.", x, top + 107, 20, INK, side="left", room=room)
        for i, text in enumerate(self._more_about_it()):
            write(p, text, 35, top + self.WHAT + 8 + self.LINE * i, 19, INK, side="left", room=391)

    def _draw_beequip(self, p: QPainter, top: float, sale: Sale) -> None:
        """What is on it, or what it needs to have."""
        x, about = 198, dict(sale.about)
        stars = stars_in(about)
        draw_stars(p, QPointF(x + 12, top + 83), 26, 11, stars)
        if sale.buying and stars < 5:
            write(p, "or more" if stars else "Any one", x + 138, top + 84, 20, INK, side="left", room=92)
        if not sale.buying:
            bonuses, waxes = len(about.get("Modifiers", ())), about.get("Waxes") or 0
            write(p, f"{bonuses} bonus{'es' * (bonuses != 1)}, {waxes} wax{'es' * (waxes != 1)} used", x, top + 117, 20, INK, side="left", room=232)
            return
        self.deep_button(p, QRectF(x, top + 103, 230, 36), "wish", "Change", 19, "light")
        for i, text in enumerate(sale.needs):
            strip, (colour, edge, *_) = QRectF(33, top + self.WHAT + self.BONUS * i, 395, self.BONUS - 3), written(text)
            fill_box(p, strip, "#96A5AD", 6)
            write(p, text, strip.left() + 10, strip.center().y(), 19, colour, "bold", "left", room=375, edge=edge, thick=2.8)

    def _draw_less(self, p: QPainter, box: QRectF, name: str, on: bool) -> None:
        """The red - in the corner of something, to take it out."""
        corner = QRectF(box.right() - 28, box.top() + 4, 24, 24)
        on = self.spot(p, name, corner) or on
        fill_box(p, corner, "#FF6355" if on else "#FC4B3C", 6)
        write(p, "\u2212", corner.center().x(), corner.center().y() - 0.5, 23, "white", "bold")

    def _draw_price(self, p: QPainter, top: float, high: float, sale: Sale) -> None:
        fill_box(p, QRectF(20, top, 421, high), LIGHT, 18)
        does, middle = "offer" if sale.offer else "give" if sale.buying else "want", self.WIDE / 2
        write(p, f"What do you {does} for {f'these {sale.amount}' if sale.amount > 1 else 'it'}?", middle, top + 27, 24, INK, room=400)
        y = top + 75
        draw_thing(p, "", QPointF(57, y), 46)
        write(p, "Star Signs:", 86, y - 9 * sale.giving, 23, INK, side="left")
        if sale.giving:
            write(p, f"You have {self.values['Signs']}", 86, y + 13, 16.5, INK, side="left", room=130)
        self.stepper(p, QRectF(222, y - 23, 206, 46), "signs", str(sale.signs))
        write(p, "Click an item at the left to add it:", middle, y + 46, 20, INK, room=395)
        (wide, tall), left = self.SLOT, middle - (ITEMS * self.SLOT[0] + (ITEMS - 1) * 12) / 2
        for i in range(ITEMS):
            self._draw_slot(p, QRectF(left + (wide + 12) * i, y + 67, wide, tall), i, sale)
        for i, text in enumerate(self._more_about_the_price()):
            write(p, text, 35, top + self.PRICE + 3 + self.LINE * i, 17.5, INK, side="left", room=391)

    def _draw_slot(self, p: QPainter, slot: QRectF, i: int, sale: Sale) -> None:
        """An item in the price. When you click on a beequip that you want, you can say what it needs to have."""
        part = sale.wants[i] if i < len(sale.wants) else None
        beequip = part is not None and part.name in BEEQUIPS
        on = part is not None and self.spot(p, f"{'wish' if beequip and not sale.giving else 'less'}:{i}", slot)
        fill_box(p, slot, blend(slot, "#8391A0" if on else "#75808C", "#9AA8B1" if on else "#8B98A0", down=True), 12)
        if not part:
            return
        draw_thing(p, part.name, slot.center(), 62)
        if beequip:
            p.save()
            p.translate(slot.right() - 5 - 1.3 * potential_wide(part.potential, not sale.giving), slot.bottom() - 17)
            p.scale(1.3, 1.3)
            draw_potential(p, 0, 0, part.potential, not sale.giving)
            p.restore()
        else:
            write(p, f"x{part.amount}", slot.right() - 6, slot.bottom() - 14, 22, "white", "bold", "right", edge=INK, thick=4)
        self._draw_less(p, slot, f"less:{i}", on and not (beequip and not sale.giving))


# ---------------------------------------------------------- the whole page


class Selling(QWidget):
    """The whole page while you are making or changing a listing."""

    ready = Signal(object)  # the price is right, and this is the sale
    closed = Signal()  # you changed your mind

    CARD, ROOM, HEAD = 345, 16, 48  # like on the page that it covers, and how high the part above what you can click is

    def __init__(self, back: str) -> None:
        super().__init__()
        self.grid, self.owns = Grid(_Things(back), back, choosing=True), Grid(OwnRows, back, choosing=True)
        self.wish, self.card = WishCard(None), PriceCard(None)
        self.back = Button("Back", "light", "undo", clicked=self.leave)
        for one in (self.grid, self.owns, self.wish, self.card, self.back):
            one.setParent(self)
        self.sale = Sale()
        self.busy = False
        self._have = self._unsold = Having(None, [])
        self._words: list[str] = []
        self._step = "things"  # what is at the left: "things", "owns" when you have more than one of a beequip, or "wish"
        self._all: list[Worn] = []  # those
        self._then: Callable[[Worn], None] = lambda one: None  # what to do with the one that you choose
        self._part = -1  # which beequip in the price the wish is about, or -1 when it's what you want to buy
        self.grid.picked.connect(self._on_thing)
        self.owns.pressed.connect(lambda own, _: (self._go("things"), self._then(own.one)))
        self.wish.wanted.connect(self._on_wish)
        self.wish.done.connect(lambda: self._go("things"))
        self.card.clicked.connect(self._on_card)
        self.card.typed.connect(self._on_typed)
        self.hide()

    def start(self, sale: Sale, have: Having, unsold: Having) -> None:
        """`unsold` is what you don't sell yet. With only an item in the sale, that still has to become the right one."""
        self.busy, self._have, self._unsold = False, have, unsold
        self.card.show()
        if sale.item and not (sale.number or sale.offer or sale.bee):
            self._turn(sale.buying, sale.item)
        else:
            self._change(sale)
            self._go("things")

    def follow(self, offers: list[Offer]) -> None:
        """What a seller asks can change while you're making an offer for it."""
        old = self.sale.offer
        new = next((one for one in offers if old and one.number == old.number), old)
        if new != old:
            self._change(replace(self.sale, offer=new, about=new.about, amount=new.amount))

    def wait(self, busy: bool) -> None:
        """As long as Cloudflare didn't answer."""
        self.busy = busy
        self._change(self.sale)

    def leave(self) -> None:
        """One step back."""
        if self._step == "things" or self.busy:
            self.closed.emit()
        else:
            self._go("things")

    # ---------------------------------------------------------- what is at the left

    @property
    def heading(self) -> str:
        sale = self.sale
        if self._step == "wish":
            return "What does it need at least?"
        if self._step == "owns":
            return "Which one do you give?" if sale.item else "Which one do you want to sell?"
        if not sale.item:
            return f"Click what you want to {'buy' if sale.buying else 'sell'}"
        return f"Click what you {'offer' if sale.offer else 'give' if sale.buying else 'want'} for it"

    def _go(self, step: str) -> None:
        self._step = step
        for name, one in (("things", self.grid), ("owns", self.owns), ("wish", self.wish), ("owns", self.back)):
            show(one, name == step, self)
        self._fill()
        self._arrange()
        self.update()

    def look_for(self, words: list[str]) -> None:
        """Only the items with these words."""
        self._words = words
        self._fill()
        self.grid.verticalScrollBar().setValue(0)

    def _fill(self) -> None:
        if self._step == "owns":
            self.owns.put([Group(OwnRows.with_words(self._all, self._words))], self._nothing)
            return
        far = self.grid.verticalScrollBar().value()
        self.grid.put(self._groups(), self._nothing)
        self.grid.verticalScrollBar().setValue(far)

    @property
    def _nothing(self) -> str:
        if self._words:
            return f"Nothing found for \u201c{' '.join(self._words)}\u201d."
        if self._have.book or self._have.beequips:
            return "Everything that you have is in the Market already."
        return "Press Collect data, so that HiveHub knows what you have."

    def _groups(self) -> list[Group]:
        sale, chosen = self.sale, {}
        for part in sale.wants if sale.item else ():
            chosen[part.name] = chosen.get(part.name, 0) + part.amount
        have = None  # when it can be everything
        if sale.giving if sale.item else not sale.buying:
            mine = self._have if sale.item else self._unsold
            have = dict(mine.book)
            for one in mine.beequips:
                have[one.name] = have.get(one.name, 0) + 1
        named = {"Beequips": sorted(BEEQUIPS)} | {name: [one.name for one in stickers() if one.kind == kind] for name, kind in GROUPS.items()}
        fits = lambda name, group: (have is None or name in have) and all(word in f"{name} {group}".lower() for word in self._words)
        thing = lambda name: Thing(name, chosen.get(name, 0), have[name] if have else 0)
        return [Group([thing(name) for name in names if fits(name, group)], group) for group, names in named.items()]

    # ---------------------------------------------------------- what you click there

    def _on_thing(self, one: Thing | None) -> None:
        if not one or self.busy:
            return
        if not self.sale.item:
            self._choose(one.name)
        elif one.name not in BEEQUIPS:
            self._change(self.sale.more(one.name, 1, one.have or EACH))
        elif len(self.sale.wants) < ITEMS:
            self._add_beequip(one.name)

    def _turn(self, buying: bool, item: str = "") -> None:
        """Sell something, or want to buy it."""
        self._change(Sale(buying=buying))
        self._go("things")
        if item and (buying or item in self._unsold.book or any(one.name == item for one in self._unsold.beequips)):
            self._choose(item)

    def _choose(self, item: str) -> None:
        """This is what you sell or want to buy."""
        beequip = item in BEEQUIPS
        if self.sale.buying:
            self._change(replace(self.sale, item=item, most=1 if beequip else MANY))
            if beequip:
                self._ask_wish(-1)
        elif beequip:
            sell = lambda one: (self._change(replace(self.sale, item=item, bee=one.place, about=one.sold)), self._go("things"))
            self._ask_which([one for one in self._unsold.beequips if one.name == item], sell)
        else:
            self._change(replace(self.sale, item=item, most=self._unsold.book[item]))
        self._fill()
        self.update()

    def _add_beequip(self, name: str) -> None:
        """To the price."""
        sale, add = self.sale, lambda part: self._change(replace(self.sale, wants=(*self.sale.wants, part)))
        if sale.giving:
            given = [part.bee for part in sale.wants]
            left = [one for one in self._have.beequips if one.name == name and one.place not in given]
            self._ask_which(left, lambda one: add(Part(name, 1, one.sold, one.place)))
        else:
            add(Part(name))
            self._ask_wish(len(sale.wants))

    def _ask_which(self, all_: list[Worn], then: Callable[[Worn], None]) -> None:
        """When you have only one of a beequip, it's that one."""
        if len(all_) == 1:
            then(all_[0])
        elif all_:
            self._all, self._then = all_, then
            self._go("owns")

    def _ask_wish(self, part: int) -> None:
        """What this beequip in the price needs to have, or with -1 the one that you want to buy."""
        self._part = part
        wanted = self.sale.wants[part] if part >= 0 else Part(self.sale.item, 1, self.sale.about)
        self.wish.start(wanted.name, wanted.about)
        self._go("wish")

    def _on_wish(self, about: About) -> None:
        sale, i = self.sale, self._part
        if i < 0:
            self._change(replace(sale, about=about))
        else:
            self._change(replace(sale, wants=(*sale.wants[:i], sale.wants[i]._replace(about=about), *sale.wants[i + 1 :])))
        self.wish.start((sale.wants[i].name if i >= 0 else sale.item), about)
        self._arrange()

    # ---------------------------------------------------------- the card

    def _change(self, sale: Sale) -> None:
        most = max(0, self._have.signs_with(sale.wants)) if sale.giving else SIGNS
        self.sale = sale = replace(sale, signs=most) if sale.signs > most else sale
        self.card.put({"Sale": sale, "Busy": self.busy, "Signs": self._have.signs})
        if self._step == "things":
            self._fill()
        self._arrange()

    def _on_card(self, part: str) -> None:
        sale, (name, _, rest) = self.sale, part.partition(":")
        if part == "close":
            self.card.stop_asking(False)
            self.closed.emit()
        elif self.busy:
            return
        elif part == "sell":
            self.card.stop_asking()
            self.ready.emit(self.sale)
        elif name == "kind":
            if bool(int(rest)) != sale.buying:
                self._turn(not sale.buying, sale.item)
        elif part == "other":
            self._turn(sale.buying)
        elif name == "wish":
            self._ask_wish(int(rest or -1))
        elif name == "less":
            i = int(rest)
            less = replace(sale, wants=(*sale.wants[:i], *sale.wants[i + 1 :]))
            self._change(less if sale.wants[i].name in BEEQUIPS else sale.more(sale.wants[i].name, -1))
            if self._step == "wish" and self._part >= 0:  # that can be about this one
                self._go("things")
        elif name == "type":
            self.card.ask(part, str(getattr(sale, rest)))
        elif part[0] in "+-":
            step = 1 if part[0] == "+" else -1
            self._on_typed(f"type:{part[1:]}", str(getattr(sale, part[1:]) + step))

    def _on_typed(self, part: str, text: str) -> None:
        if text.isdigit() and part == "type:signs":
            self._change(replace(self.sale, signs=min(SIGNS, int(text))))
        elif text.isdigit() and part == "type:amount":
            self._change(replace(self.sale, amount=min(self.sale.most, max(1, int(text)))))

    # ---------------------------------------------------------- places

    def resizeEvent(self, _) -> None:
        left, bar = self.width() - self.CARD - self.ROOM, self.grid.verticalScrollBar().sizeHint().width()
        for one in (self.grid, self.owns):
            one.setGeometry(0, self.HEAD, left, self.height() - self.HEAD)
        self.back.resize(self.back.sizeHint().width(), 40)
        self.back.move(left - self.back.width() - Grid.EDGE - bar, -2)
        self._arrange()

    def _arrange(self) -> None:
        wide, high = self.card.room() if self.card.values else (1, 1)
        self.card.fit(min(self.CARD / wide, (self.height() - 1) / high), self.width() - self.CARD, 0)
        if self.wish.values:
            (wide, high), left, below = self.wish.room(), self.width() - self.CARD - self.ROOM, self.height() - self.HEAD - 1
            self.wish.fit(min(self.CARD / PriceCard.WIDE, left / wide, below / high), 0, self.HEAD)

    def paintEvent(self, _) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        room = self.width() - self.CARD - self.ROOM - 2 * Grid.EDGE - (self.back.width() + 20) * (self._step == "owns")
        write(p, self.heading, Grid.EDGE + 2, 18.5, 22, theme.INK, side="left", room=room)
