"""How the Market looks. At the left is everything that exists, just like in the tab Collectables. At the right are the listings:
for every one a row with what it is, what is on it, its price and who that is. There are two kinds of them, in two tabs: what
people want to sell, and what they want to buy.
"""
from __future__ import annotations

from typing import NamedTuple

from PySide6.QtCore import QPointF, QRectF, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QWidget

from . import theme
from .beequips import Pictures, by_event
from .cards import INK, draw_button, draw_mark, fill_box, written
from .draw import lines_of, picture, put_picture, write
from .facts import BEEQUIPS, Beequip, Sticker, stickers
from .grid import Grid, Group
from .market import TESTING, Offer, Stall, draw_dot, draw_potential, draw_rep, draw_thing, potential_wide, rep_wide
from .mine import Worn
from .prices import PriceGraph
from .shelf import Covered, Inside
from .stickers import BODY, CELL, GROUPS, Icon, put_icon
from .stickers import Pictures as StickerPictures
from .widgets import Button, Choices, wide_of

KINDS = "Want to sell", "Want to buy"
BEHIND = {True: "#5F6E79", False: "#8C842B"}  # a row, by whether it's a beequip or a sticker


class Row(NamedTuple):
    """A listing, with everything that changes how it looks."""

    offer: Offer
    ago: str = ""  # how long it's there
    own: bool = False
    trade: str = ""  # the state of your trade when you answered it, see trades.py
    lacks: tuple[int, ...] = ()  # the parts of the price that you don't have. Or something, when you don't have what they want


class Rows:
    """How a listing looks: at the left the same picture as everywhere else, then what is on it, and at the right its price and
    who it is of."""

    WIDE, GAP = 520, 8
    ROOM, TILE, BETWEEN = 8, 100, 12  # around everything in a row, how big the picture with the name is, and what is next to that
    PRICE, SMALL, WHO, BONUS, BUTTON = 28, 19, 48, 27, 36  # how high is a part of the price, a bonus in it, who it is of, a bonus and a button

    SELL = (("sell", "Sell yours", "green"),)
    NOTHING = (("", "You don't have it", "green"),)
    ASKED = (("", "Waiting for a yes", "light"), ("stop", "Stop", "red"))
    MEET = (("go", "Go to the server", "green"), ("stop", "Stop", "red"))
    OWN = (("change", "Change", "light"), ("out", "Take it out", "red"))
    TRY = (("try", "Test Buy", "light"), ("offer", "Test an offer", "light"))  # with yourself
    TRY_SELLING = (("try", "Test Sell yours", "light"),)

    # ---------------------------------------------------------- where everything is

    @classmethod
    def buttons(cls, row: Row) -> list[tuple]:
        """From top to bottom, and of every one what it does, what is on it and how it looks. One that doesn't do anything can't
        be clicked."""
        trade = {"asked": cls.ASKED, "yes": cls.MEET, "meeting": cls.MEET}.get(row.trade)
        if row.own:
            return [cls.OWN, *([trade or (cls.TRY_SELLING if row.offer.buying else cls.TRY)] if TESTING else [])]
        if row.offer.buying:
            return [trade or (cls.NOTHING if row.lacks else cls.SELL)]
        return [trade or (("" if row.lacks else "buy", "Buy", "green"), ("offer", "Make an offer", "light"))]

    @classmethod
    def _price_high(cls, row: Row) -> float:
        return sum(cls.PRICE + cls.SMALL * len(part.bonuses) for part in row.offer.price)

    @classmethod
    def _right_high(cls, row: Row) -> float:
        return cls._price_high(row) + cls.WHO + len(cls.buttons(row)) * (cls.BUTTON + 6) - 6

    @classmethod
    def height(cls, row: Row, wide: float) -> float:
        offer = row.offer
        middle = len(offer.bonuses) * cls.BONUS - 3 + 30 * bool(offer.waxes) + 24 * (offer.buying and bool(offer.bonuses))
        return 2 * cls.ROOM + max(cls.TILE, middle, cls._right_high(row))

    @classmethod
    def size(cls, row: Row, wide: float) -> tuple[float, float]:
        return wide, cls.height(row, wide)

    @classmethod
    def _right(cls, row: Row, wide: float) -> QRectF:
        """Where the price starts, and how wide that part is. A sticker has nothing else next to its picture."""
        room = wide - 2 * cls.ROOM - cls.TILE - cls.BETWEEN
        part = max(186, min(280, room * 0.45)) if row.offer.beequip else room
        return QRectF(wide - cls.ROOM - part, cls.ROOM, part, 0)

    @classmethod
    def _places(cls, row: Row, wide: float, high: float) -> list[tuple[str, str, str, QRectF]]:
        """The buttons are at the bottom right."""
        found, right, rows = [], cls._right(row, wide), cls.buttons(row)
        y = high - cls.ROOM - len(rows) * (cls.BUTTON + 6) + 6
        for one in rows:
            shares, x = [wide_of(text, 16) + 26 for _, text, _ in one], right.left()
            for (part, text, look), share in zip(one, shares):
                each = (right.width() - 6 * (len(one) - 1)) * share / sum(shares)
                found.append((part, text, look, QRectF(x, y, each, cls.BUTTON)))
                x += each + 6
            y += cls.BUTTON + 6
        return found

    @classmethod
    def parts(cls, row: Row, wide: float, high: float) -> list[tuple[str, QRectF]]:
        """What you can click: the buttons, and the name of somebody else."""
        right = cls._right(row, wide)
        name = QRectF(right.left(), right.top() + cls._price_high(row), right.width() - 60, 26)
        return [(part, box) for part, _, _, box in cls._places(row, wide, high) if part] + [("profile", name)] * (not row.own)

    # ---------------------------------------------------------- drawing

    @classmethod
    def draw(cls, p: QPainter, row: Row, wide: float, high: float, over: str) -> None:
        offer, right = row.offer, cls._right(row, wide)
        fill_box(p, QRectF(0, 0, wide, high), BEHIND[bool(offer.beequip)], 9)
        p.save()
        p.translate(cls.ROOM, cls.ROOM)
        (cls._draw_beequip if offer.beequip else cls._draw_sticker)(p, offer)
        p.restore()
        if offer.beequip:
            left = cls.ROOM + cls.TILE + cls.BETWEEN
            cls._draw_bonuses(p, offer, QRectF(left, cls.ROOM, right.left() - cls.BETWEEN - left, high - 2 * cls.ROOM))
        cls._draw_right(p, row, right, over)
        for part, text, look, box in cls._places(row, wide, high):
            draw_button(p, box, text, 16, look, bool(part) and part == over.rstrip("!"), bool(part), bool(part) and over == f"{part}!")

    @classmethod
    def _draw_beequip(cls, p: QPainter, offer: Offer) -> None:
        """With its potential in the corner, because no two of them are the same."""
        side = cls.TILE
        Pictures.draw(p, offer.beequip, side, side, "")
        draw_potential(p, side - 7 - potential_wide(offer.potential, offer.buying), side - Pictures.NAME - 12, offer.potential, offer.buying)

    @classmethod
    def _draw_sticker(cls, p: QPainter, offer: Offer) -> None:
        """In the shape of a beequip, and in the colours of the Sticker Book."""
        side, name = cls.TILE, Pictures.NAME
        fill_box(p, QRectF(0, 0, side, side), BODY, 7)
        view = QRectF(4, 4, side - 8, side - name - 4)
        fill_box(p, view, CELL, 5)
        put_icon(p, "stickers", offer.item, view.center(), view.height() * 0.96)
        if offer.amount > 1:
            write(p, f"x{offer.amount}", view.right() - 4, view.bottom() - 11, 17, "white", "bold", "right", edge=theme.INK, thick=3.4)
        lines = lines_of(offer.item, 14.5, side - 8, "title")
        for i, text in enumerate(lines):
            write(p, text, side / 2, side - name / 2 + 15 * (i - (len(lines) - 1) / 2), 14.5, INK, room=side - 6)

    @classmethod
    def _draw_bonuses(cls, p: QPainter, offer: Offer, box: QRectF) -> None:
        """What is on it, or what it needs to have."""
        y, light = box.top(), dict(side="left", room=box.width(), edge=theme.INK, thick=2.6)
        if offer.buying and offer.bonuses:
            write(p, "It needs at least:", box.left() + 2, y + 10, 16, "white", **light)
            y += 24
        elif offer.buying:
            many = int(offer.potential or 0)
            words = "Any one is fine" if not many else "Only with 5 stars" if many == 5 else f"With {many} star{'s' * (many > 1)} or more"
            write(p, words, box.left() + 2, y + cls.TILE / 2, 17, "white", **light)
        for text in offer.bonuses:
            colour, edge, *_ = written(text)
            strip = QRectF(box.left(), y, box.width(), cls.BONUS - 3)
            fill_box(p, strip, "#7C8B96", 5)
            write(p, text, strip.left() + 9, strip.center().y(), 17, colour, "bold", "left", room=strip.width() - 16, edge=edge, thick=2.6)
            y += cls.BONUS
        for i, wax in enumerate(offer.waxes):
            kind, _, failed = wax.partition(", ")
            middle = QPointF(box.left() + 14 + 32 * i, y + 13)
            put_picture(p, picture("rewards", kind), middle, 26)
            draw_mark(p, middle + QPointF(9, 8), 13, not failed)

    @classmethod
    def _draw_price(cls, p: QPainter, row: Row, right: QRectF) -> float:
        """What you don't have of it is red, like in the shops of the game. Gives where it ends."""
        y, lacks = right.top(), () if row.offer.buying else row.lacks
        for i, part in enumerate(row.offer.price):
            draw_thing(p, part.name, QPointF(right.left() + 14, y + 12.5), 28)
            label = potential_wide(part.potential, not row.offer.buying)
            room = right.width() - 36 - (label + 7) * bool(label)
            write(p, part.words, right.left() + 34, y + 12.5, 18, "#FFA79C" if i in lacks else "white", "bold", "left", room, theme.INK, 3)
            draw_potential(p, right.left() + 41 + min(room, wide_of(part.words, 18, "bold")), y + 12.5, part.potential, not row.offer.buying)
            y += cls.PRICE
            for text in part.bonuses:
                colour, edge, *_ = written(text)
                write(p, text, right.left() + 34, y + 7, 14.5, colour, "bold", "left", right.width() - 36, edge, 2.4)
                y += cls.SMALL
        return y

    @classmethod
    def _draw_right(cls, p: QPainter, row: Row, right: QRectF, over: str) -> None:
        """The price, and below that the name with a dot behind it, and the rep."""
        offer, y = row.offer, cls._draw_price(p, row, right) + 14
        size = rep_wide(offer.rep, 15) + 14
        label = QRectF(right.right() - size, y - 11, size, 22)
        fill_box(p, label, QColor(0, 0, 0, 64), 6)
        draw_rep(p, label.right() - 7, y + 0.5, offer.rep, 15, "#FFE280")
        name, room = "You" if row.own else offer.name, label.left() - right.left() - 26
        write(p, name, right.left() + 1, y, 17.5, "#FFF3B0" if over.startswith("profile") else "white", side="left", room=room, edge=theme.INK, thick=3)
        draw_dot(p, QPointF(right.left() + min(room, wide_of(name, 17.5)) + 14, y + 0.5), offer.online, 6)
        username = "" if row.own or offer.username.lower() == offer.name.lower() else f"@{offer.username}  \u00b7  "
        write(p, username + row.ago, right.left() + 1, y + 20, 13.5, "#E3E9ED", side="left", room=right.width())


class Own(NamedTuple):
    """One of your own beequips, to choose from."""

    offer: Offer  # as if it was in the Market already
    one: Worn

    @classmethod
    def of(cls, one: Worn) -> Own:
        return cls(Offer(0, one.name, one.sold, 1, 0, (), "", "", ""), one)


class OwnRows(Rows):
    """How those look: with the bee in place of the price."""

    @classmethod
    def buttons(cls, _) -> list[tuple]:
        return [(("this", "This one", "green"),)]

    @classmethod
    def _right_high(cls, _) -> float:
        return cls.TILE

    @classmethod
    def parts(cls, row: Own, wide: float, high: float) -> list[tuple[str, QRectF]]:
        return [(part, box) for part, _, _, box in cls._places(row, wide, high)]

    @classmethod
    def _draw_right(cls, p: QPainter, row: Own, right: QRectF, over: str) -> None:
        put_picture(p, picture("faces", row.one.bee), QPointF(right.left() + 18, right.top() + 20), 34)
        write(p, f"{row.one.bee} Bee", right.left() + 44, right.top() + 20.5, 17.5, "white", side="left", room=right.width() - 46, edge=theme.INK, thick=3)

    @classmethod
    def with_words(cls, all_: list[Worn], words: list[str]) -> list[Own]:
        """The ones where you find these words."""
        found = map(Own.of, all_)
        return [one for one in found if all(word in f"{one.offer.words}\n{one.one.bee}".lower() for word in words)]


# ---------------------------------------------------------- the pages


class Listings(QWidget):
    """The rows, with above them the button to add your own, and the tabs for what people want to sell and to buy. Of one item there
    is also a graph of what it sold for."""

    HEAD, TABS = 48, 330  # how high the part above the rows is, and how wide the tabs are when there is room
    GRAPH = 0.27, 118, 200  # how high the graph is, as a part of all this, and at least and at most

    def __init__(self, back: str, wide: int, tabs: bool = True) -> None:
        super().__init__()
        self.kinds, self.grid = Choices(list(KINDS), 18, 36), Grid(type("Rows", (Rows,), {"WIDE": wide}), back, choosing=True)
        self.add, self.graph = Button("New offer", "green", "plus"), PriceGraph()
        for one in (self.kinds, self.add, self.graph, self.grid):
            one.setParent(self)
        self.kinds.move(Grid.EDGE, 0)
        self.kinds.setVisible(tabs)
        self.graph.hide()

    @property
    def buying(self) -> bool:
        """Whether the tab with what people want to buy is open."""
        return self.kinds.now == 1

    def put(self, groups: list[Group], words: str) -> None:
        """`words` is what it says without any row."""
        self.grid.put(groups, words)
        self.grid.forget()

    def show_graph(self, shown: bool) -> None:
        if shown == self.graph.isHidden():
            self.graph.setVisible(shown)
            self.resizeEvent(None)

    def resizeEvent(self, _) -> None:
        size, right, top = self.add.sizeHint(), self.width() - Grid.EDGE - self.grid.verticalScrollBar().sizeHint().width(), self.HEAD
        self.add.setGeometry(right - size.width(), -2, size.width(), 40)
        self.kinds.setFixedWidth(min(self.TABS, right - size.width() - Grid.EDGE - 10))
        if not self.graph.isHidden():
            part, least, most = self.GRAPH
            self.graph.setGeometry(Grid.EDGE, top, right - Grid.EDGE, round(min(most, max(least, self.height() * part))))
            top += self.graph.height() + 10
        self.grid.setGeometry(0, top, self.width(), self.height() - top)


class _Stand(Inside):
    """Everything that exists at the left, and the listings next to that."""

    LEFT, ROOM = 448, 16  # with this there are as many icons next to each other as that has room for, and they stay as big

    def __init__(self, goods: Grid, listings: Listings) -> None:
        super().__init__()
        self._goods, self._listings = goods, listings
        for one in (goods, listings):
            one.setParent(self)

    def show_rest(self) -> None:
        for one in (self._goods, self._listings):
            self._show(one, self.cover is None)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        left = round(min(self.LEFT, self.width() * 0.4))
        self._goods.setGeometry(0, 0, left, self.height())
        self._listings.setGeometry(left + self.ROOM, 0, self.width() - left - self.ROOM, self.height())


class Goods(Covered):
    """A page of the Market, with everything that people want to sell and to buy: the stickers, or the beequips."""

    asked = Signal(str, object)  # you clicked this on a listing
    added = Signal(object, bool)  # you want to add your own: of what you clicked at the left, and whether you want to buy it
    looked = Signal(str)  # you see the listings of this item, so there has to be a graph of it

    KIND, WIDE, PICTURES = "", 0, None  # what it is, how wide a row has to be, and how the small pictures look

    def __init__(self, stall: Stall, fill: str, back: str) -> None:
        self.stall, self.listings = stall, Listings(back, self.WIDE)
        goods = Grid(self.PICTURES, back, choosing=True)
        super().__init__(f"Search a {self.KIND} or player", goods, fill, _Stand(goods, self.listings), back)
        self.grid.picked.connect(lambda one: self.open(None if one == self.grid.chosen else one))  # a second click shows all again
        self.listings.kinds.changed.connect(lambda _: self._fill())
        self.listings.grid.pressed.connect(lambda row, part: self.asked.emit(part, row.offer))
        self.listings.add.clicked.connect(lambda: self.added.emit(self.chosen, self.listings.buying))

    @property
    def chosen(self) -> Beequip | Sticker | None:
        return self.grid.chosen

    def open(self, one) -> None:
        """Show only the listings of this, or all of them."""
        self.grid.choose(one)
        self._fill()
        self.listings.show_graph(one is not None)
        if one:
            self.looked.emit(self.chosen.name)

    def belongs(self, one: Offer) -> bool:
        """Whether this listing is something for this page."""
        raise NotImplementedError

    def _fill(self) -> None:
        """The listings."""
        words, one, buying = self.search.entry.text().lower().split(), self.chosen, self.listings.buying
        fits = lambda offer: offer.item == one.name if one else all(word in offer.words for word in words)
        rows = rows_of(self.stall, [offer for offer in self.stall.offers if offer.buying == buying and self.belongs(offer) and fits(offer)])
        if one:  # the best price first
            rows.sort(key=lambda row: (row.offer.signs, len(row.offer.wants)), reverse=buying)
        nothing = f"Nobody {'wants to buy' if buying else 'sells'} {one.name if one else f'a {self.KIND}'} now."
        if words and not one:
            nothing = f"Nothing found for \u201c{' '.join(words)}\u201d."
        self.listings.put([Group(rows, one.name if one else f"All {self.KIND}s")], self.stall.words or nothing)

    def renew(self) -> None:
        bar = self.listings.grid.verticalScrollBar()
        far = bar.value()
        super().renew()
        bar.setValue(far)

    def refreshed(self) -> None:
        self.open(self.chosen if self.chosen in self.grid.items else None)

    def searched(self, words: list[str], one: Beequip | Sticker, *about: str) -> bool:
        """Whether you look for this. When you search a player, that is everything that they have a listing of."""
        fits = lambda *texts: all(word in "\n".join(texts).lower() for word in words)
        return fits(one.name, *about) or any(offer.item == one.name and fits(offer.name, offer.username) for offer in self.stall.offers)


class StickerGoods(Goods):
    KIND, WIDE, PICTURES = "sticker", 380, StickerPictures

    @property
    def chosen(self) -> Sticker | None:
        return self.grid.chosen and self.grid.chosen.sticker

    def refreshed(self) -> None:
        self.open(self.grid.chosen if self.grid.chosen in self.grid.items else None)

    def belongs(self, one: Offer) -> bool:
        return one.sticker is not None

    def groups(self, words: list[str]) -> list[Group]:
        found = [Icon(one) for one in stickers() if self.searched(words, one, one.kind, one.event)]
        return [Group([one for one in found if one.sticker.kind == kind], name) for name, kind in GROUPS.items()]


class BeequipGoods(Goods):
    KIND, WIDE, PICTURES = "beequip", Rows.WIDE, Pictures

    def belongs(self, one: Offer) -> bool:
        return one.beequip is not None

    def groups(self, words: list[str]) -> list[Group]:
        return by_event([one for one in BEEQUIPS.values() if self.searched(words, one, *one.bees, one.needs)])


def rows_of(stall: Stall, offers: list[Offer]) -> list[Row]:
    yours = {one.number for one in stall.yours}
    lacks = lambda one: () if one.number in yours else stall.lacking(one)
    return [Row(one, stall.ago(one), one.number in yours, getattr(stall.asking(one), "state", ""), lacks(one)) for one in offers]


class _Only(Inside):
    """Nothing but the listings."""

    def __init__(self, listings: Listings) -> None:
        super().__init__()
        self._listings = listings
        listings.setParent(self)

    def show_rest(self) -> None:
        self._show(self._listings, self.cover is None)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._listings.setGeometry(self.rect())


class YourOffers(Covered):
    """Your own listings."""

    asked = Signal(str, object)  # you clicked this on a listing
    added = Signal(object, bool)  # you want to add another one

    def __init__(self, stall: Stall, fill: str, back: str) -> None:
        self.stall, self.listings = stall, Listings(back, Rows.WIDE, tabs=False)
        super().__init__("Search in your offers", self.listings.grid, fill, _Only(self.listings), back)
        self.grid.pressed.connect(lambda row, part: self.asked.emit(part, row.offer))
        self.listings.add.clicked.connect(lambda: self.added.emit(None, False))

    def open(self, _) -> None:
        pass  # there is nothing to open

    @property
    def NOTHING(self) -> str:
        return self.stall.words or ("You have nothing in the Market." if self.stall.me else "Log in to sell and buy stickers and beequips.")

    def groups(self, words: list[str]) -> list[Group]:
        found = [one for one in self.stall.yours if all(word in one.words for word in words)]
        return [Group(rows_of(self.stall, [one for one in found if one.buying == buying]), name) for name, buying in zip(KINDS, (False, True))]


class Choosing(QWidget):
    """The whole page while you choose which of your beequips it is."""

    chosen = Signal(object)  # a Worn
    closed = Signal()  # you changed your mind

    def __init__(self, back: str) -> None:
        super().__init__()
        self.grid, self.back = Grid(OwnRows, back, choosing=True), Button("Back", "light", "undo", clicked=lambda: self.closed.emit())
        for one in (self.back, self.grid):
            one.setParent(self)
        self._all: list[Worn] = []
        self._question = ""
        self.grid.pressed.connect(lambda own, _: self.chosen.emit(own.one))
        self.hide()

    def start(self, all_: list[Worn], question: str) -> None:
        self._all, self._question = all_, question
        self.look_for([])

    def look_for(self, words: list[str]) -> None:
        self.grid.put([Group(OwnRows.with_words(self._all, words), self._question)], f"Nothing found for \u201c{' '.join(words)}\u201d.")

    def leave(self) -> None:
        self.closed.emit()

    def resizeEvent(self, _) -> None:
        self.back.move(Grid.EDGE, -2)
        self.back.resize(self.back.sizeHint())
        self.grid.setGeometry(0, Listings.HEAD, self.width(), self.height() - Listings.HEAD)
