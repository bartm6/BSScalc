"""What you see when you put something in the Market, or change its price: at the left everything that can be in the price, and at
the right a card with what you sell or want to buy, the Star Signs and the items that you clicked."""
from __future__ import annotations

import math
from dataclasses import dataclass, field, replace
from typing import NamedTuple

from PySide6.QtCore import QPointF, QRectF, Signal
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QWidget

from . import theme
from .cards import INK, LIGHT, Card, blend, fill_box, framed
from .draw import draw_star, picture, put_picture, write
from .facts import BEEQUIPS, stickers
from .grid import Grid, Group
from .market import draw_sign, draw_thing
from .stickers import CELL, GROUPS, OVER, put_icon

ITEMS, EACH, SIGNS = 4, 99, 9999  # in one price: different items, of each of them, and Star Signs. Cloudflare says no to more


MANY = 999  # of a sticker, that you can want to buy


@dataclass(frozen=True)
class Sale:
    """What you are selling, and what you want for it so far. Or what you want to buy, and what you give for that."""

    item: str
    most: int = 1  # so many of it you can sell or buy
    bee: tuple[int, int] | None = None  # who wears it, as the column and row of the macro, when it's a beequip
    about: dict = field(default_factory=dict)  # what is on that
    number: int = 0  # of the offer that gets another price
    amount: int = 1
    signs: int = 0
    wants: tuple[tuple[str, int], ...] = ()
    buying: bool = False
    stars: int = 0  # so many the beequip has to have, or more, when you want to buy it

    @property
    def complete(self) -> bool:
        return bool(self.signs or self.wants)

    def letter(self) -> dict:
        """For Cloudflare."""
        price = {"amount": self.amount, "signs": self.signs, "wants": [list(one) for one in self.wants], "instead": self.number or None}
        return {"item": self.item, **price, **({"buying": True, "stars": self.stars} if self.buying else {"bee": self.bee and list(self.bee)})}

    def more(self, name: str, step: int = 1) -> Sale:
        """With one more or less of an item in the price."""
        wants = dict(self.wants)
        if name in wants or len(wants) < ITEMS:
            wants[name] = min(EACH, wants.get(name, 0) + step)
        return replace(self, wants=tuple((one, amount) for one, amount in wants.items() if amount > 0))


class Thing(NamedTuple):
    """Something that can be in a price."""

    name: str
    chosen: int = 0  # so many of it are in there now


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
        if one.chosen:
            write(p, f"x{one.chosen}", wide - 5, high - 11, 17, "white", "bold", "right", edge=theme.INK, thick=3.4)


class PriceCard(Card):
    """What you sell or want to buy, and for how much. It looks like the lists to choose a bee or a beequip from."""

    WIDE = 461
    WHAT, PRICE = QRectF(20, 88, 421, 134), QRectF(20, 240, 421, 236)  # the two boxes
    SLOT = 86, 78  # of an item in the price

    @property
    def _sale(self) -> Sale:
        return self.values["Sale"]

    def room(self, most: float = math.inf) -> tuple[float, float]:
        return self.WIDE, self.PRICE.bottom() + 18 + 58 + 44

    def draw(self, p: QPainter) -> None:
        sale, (wide, high) = self._sale, self.room()
        framed(p, QRectF(0, 0, wide, high), "#86939C", "#A8B8C3")
        fill_box(p, QRectF(3, 3, wide - 6, 65), LIGHT)
        write(p, sale.item, 199, 36, 38.6, INK, room=370)
        self.cross(p, 400)
        self._draw_what(p, sale)
        self._draw_price(p, sale)
        y, busy = self.PRICE.bottom() + 18, self.values.get("Busy")
        words = "One moment\u2026" if busy else "Change the price" if sale.number else "Put it in the Market"
        self.deep_button(p, QRectF(20, y, 421, 58), "sell", words, 28, works=sale.complete and not busy)
        write(p, "Everybody can see your Roblox name with it.", wide / 2, y + 58 + 21, 18.5, INK, room=421)

    def _draw_what(self, p: QPainter, sale: Sale) -> None:
        fill_box(p, self.WHAT, LIGHT, 18)
        view, beequip = QRectF(33, self.WHAT.top() + 12, 150, 110), sale.item in BEEQUIPS
        fill_box(p, view, blend(view, "#75808C", "#8B98A0", down=True), 10)
        found = picture("beequips" if beequip else "stickers", sale.item)
        put_picture(p, found, view.center(), min(136, 100 * found.width() / found.height()))
        x, y = 198, self.WHAT.top()
        if beequip and sale.buying:
            write(p, "At least:", x, y + 30, 23, INK, side="left")
            for i in range(5):
                box = QRectF(x + 45 * i, y + 48, 45, 44)
                on = self.spot(p, f"stars:{i + 1}", box)
                draw_star(p, QPointF(box.center().x() - 2, box.center().y() + 2), 20 if on else 18, INK, i < sale.stars)
            words = "Any one is fine" if not sale.stars else "Only with 5 stars" if sale.stars == 5 else f"{sale.stars} star{'s' * (sale.stars > 1)} or more"
            write(p, words, x, y + 112, 20, INK, side="left", room=232)
        elif beequip:
            stars = int((str(sale.about.get("Potential") or "0"))[0])
            write(p, "Potential:", x, y + 42, 23, INK, side="left")
            for i in range(5):
                draw_star(p, QPointF(x + 128 + 23 * i, y + 41), 11, INK, i < stars)
            many, waxes = len(sale.about.get("Modifiers", ())), sale.about.get("Waxes") or 0
            write(p, f"{many} bonus{'es' * (many != 1)}, {waxes} wax{'es' * (waxes != 1)} used", x, y + 88, 21, INK, side="left", room=232)
        elif sale.most > 1:
            write(p, "How many?", x, y + 36, 23, INK, side="left")
            self.stepper(p, QRectF(x, y + 58, 230, 46), "amount", str(sale.amount))
        else:
            write(p, "You sell the only one", x, y + 54, 21, INK, side="left", room=232)
            write(p, "that you have.", x, y + 82, 21, INK, side="left", room=232)

    def _draw_price(self, p: QPainter, sale: Sale) -> None:
        box = self.PRICE
        fill_box(p, box, LIGHT, 18)
        words = f"What do you {'give' if sale.buying else 'want'} for {f'these {sale.amount}' if sale.amount > 1 else 'it'}?"
        write(p, words, box.center().x(), box.top() + 27, 24, INK, room=400)
        y = box.top() + 74
        draw_sign(p, QPointF(56, y), 34)
        write(p, "Star Signs:", 82, y, 23, INK, side="left")
        self.stepper(p, QRectF(222, y - 23, 206, 46), "signs", str(sale.signs))
        write(p, "Click an item at the left to add it:", box.center().x(), y + 47, 20, INK, room=395)
        (wide, high), top = self.SLOT, y + 68
        left = box.center().x() - (ITEMS * wide + (ITEMS - 1) * 12) / 2
        for i in range(ITEMS):
            slot = QRectF(left + (wide + 12) * i, top, wide, high)
            full = i < len(sale.wants)
            on = full and self.spot(p, f"less:{i}", slot)
            fill_box(p, slot, blend(slot, "#8391A0" if on else "#75808C", "#9AA8B1" if on else "#8B98A0", down=True), 12)
            if full:
                name, amount = sale.wants[i]
                draw_thing(p, name, slot.center(), 62)
                write(p, f"x{amount}", slot.right() - 6, slot.bottom() - 14, 22, "white", "bold", "right", edge=INK, thick=4)
                fill_box(p, QRectF(slot.right() - 25, slot.top() + 3, 22, 22), "#FF6355" if on else "#FC4B3C", 6)
                write(p, "\u2212", slot.right() - 14, slot.top() + 13.5, 22, "white", "bold")


class Selling(QWidget):
    """The whole page while you are making a listing."""

    ready = Signal(object)  # the price is right, and this is the sale
    closed = Signal()  # you changed your mind

    CARD, ROOM = 345, 16  # like on the page that it covers

    def __init__(self, back: str) -> None:
        super().__init__()
        self.grid, self.card = Grid(_Things(back), back, choosing=True), PriceCard(None)
        for one in (self.grid, self.card):
            one.setParent(self)
        self.sale: Sale | None = None
        self.busy = False
        self._words: list[str] = []
        self.grid.picked.connect(lambda one: one and not self.busy and self._change(self.sale.more(one.name)))
        self.card.clicked.connect(self._on_card)
        self.card.typed.connect(self._on_typed)
        self.hide()

    def start(self, sale: Sale) -> None:
        self.busy = False
        self._change(sale)
        self.card.show()

    def wait(self, busy: bool) -> None:
        """As long as Cloudflare didn't answer."""
        self.busy = busy
        self._change(self.sale)

    def look_for(self, words: list[str]) -> None:
        """Only the items with these words."""
        self._words = words
        self._fill()
        self.grid.verticalScrollBar().setValue(0)

    def _fill(self) -> None:
        chosen, kinds = dict(self.sale.wants) if self.sale else {}, {}
        for one in stickers():
            kinds.setdefault(one.kind, []).append(one.name)
        named = {"Beequips": sorted(BEEQUIPS)} | {name: kinds[kind] for name, kind in GROUPS.items()}
        fits = lambda name, group: all(word in f"{name} {group}".lower() for word in self._words)
        groups = [Group([Thing(name, chosen.get(name, 0)) for name in names if fits(name, group)], group) for group, names in named.items()]
        far = self.grid.verticalScrollBar().value()
        self.grid.put(groups, f"Nothing found for \u201c{' '.join(self._words)}\u201d.")
        self.grid.verticalScrollBar().setValue(far)

    def _change(self, sale: Sale) -> None:
        self.sale = sale
        self.card.put({"Sale": sale, "Busy": self.busy})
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
        elif name == "stars":  # the same one again is for none of them
            self._change(replace(sale, stars=0 if int(rest) == sale.stars else int(rest)))
        elif name == "less":
            self._change(sale.more(sale.wants[int(rest)][0], -1))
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

    def resizeEvent(self, _) -> None:
        self.grid.setGeometry(0, 0, self.width() - self.CARD - self.ROOM, self.height())
        self._arrange()

    def _arrange(self) -> None:
        if self.sale:
            wide, high = self.card.room()
            self.card.fit(min(self.CARD / wide, (self.height() - 1) / high), self.width() - self.CARD, 0)
