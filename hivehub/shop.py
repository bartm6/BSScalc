"""Brings the Market, your account and your own things together: it looks what everybody sells and wants, puts your own listings
there, and keeps the line for your trades (trades.py)."""
from __future__ import annotations

import time
from typing import TYPE_CHECKING, Callable

from PySide6.QtCore import QObject, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices

from . import cloud, theme
from .account import Account
from .facts import BEEQUIPS, Beequip, Sticker
from .line import Line
from .listings import BeequipGoods, Choosing, Goods, Own, StickerGoods, YourOffers
from .market import Offer, Stall, same_beequip
from .mine import Mine
from .roblox import Person
from .selling import MANY, Sale, Selling
from .shelf import Covered
from .stickers import Icon
from .trades import CLOSED, Trades
from .widgets import Section

if TYPE_CHECKING:
    from .user import Worn, YourBeequips, YourStickers

NO = {  # what Cloudflare says, and what that means
    "gone": ("You don't have that anymore", "Press Collect data, so that HiveHub knows what you have now."),
    "already": ("You want that already", "It's in Your offers."),
    "too many": ("You have 60 offers already", "Take something out of the Market first."),
    "unknown": ("This beequip can't be sold yet", "HiveHub doesn't know one of its bonuses."),
    "too often": ("That goes too fast", "Try it again in a minute."),
    "key": ("You're not logged in anymore", "Log in and try it again."),
}
COLLECT = "Press Collect data when you do, so that HiveHub knows it."


class Shop(QObject):
    EVERY, SOONEST = 60, 8  # seconds between two looks while you see the Market, and after so many it looks again when you open it
    YOURS = 2  # the tab with your own listings

    says = Signal(str, str, bool)  # a message with two lines, and whether that is good news
    opened = Signal()  # it wants to show the tab Market

    def __init__(self, account: Account, mine: Mine, game, tell: Callable[..., None], sync: Callable[[], None]) -> None:
        super().__init__()
        self.stall, self.trades, self._line = Stall(), Trades(account, game, tell), Line(tell)
        self._account, self._mine, self._tell, self._sync = account, mine, tell, sync
        self.stall.asking = self.trades.asking
        self.trades.says.connect(self.says)
        self.trades.changed.connect(self._renew)
        one, two, three = theme.IN_MARKET
        self.pages = StickerGoods(self.stall, one, theme.ALBUM), BeequipGoods(self.stall, two, theme.SLATE), YourOffers(self.stall, three, theme.MOSS)
        self.section = Section(*((name, page, page.search) for name, page in zip(("Stickers", "Beequips", "Your offers"), self.pages)))
        self.section.tabs.changed.connect(lambda _: self.look_soon())
        self._beequips: YourBeequips | None = None  # the pages in the tab User
        self._stickers: YourStickers | None = None
        self._selling: dict[Covered, Selling] = {}
        self._choosing: dict[Covered, Choosing] = {}
        self._then: Callable[[Worn], None] = lambda _: None  # what to do with the beequip that you choose
        self._out: set[int] = set()  # the listings that you took out yourself, or that are done
        self._looked = 0.0
        self._again = QTimer(self, interval=self.EVERY * 1000)
        self._again.timeout.connect(lambda: self.section.isVisible() and self.section.window().isActiveWindow() and self.look())
        self._again.start()
        for page in self.pages:
            page.asked.connect(lambda part, one, page=page: self._on_offer(page, part, one))
            if isinstance(page, Goods):
                page.added.connect(lambda what, buying, page=page: self._add(page, what, buying))

    def follow(self, beequips: YourBeequips, stickers: YourStickers) -> None:
        """You can sell what is on these pages."""
        self._beequips, self._stickers = beequips, stickers
        beequips.asked.connect(lambda _, one: self._sell(beequips, one))
        stickers.asked.connect(lambda _, one: self._sell(stickers, one))

    # ---------------------------------------------------------- what everybody sells and wants

    def look(self) -> None:
        self._looked = time.monotonic()
        cloud.look(self.stall.version, self._tell)

    def look_soon(self) -> None:
        """You opened something where you see it."""
        if time.monotonic() - self._looked > self.SOONEST:
            self.look()

    def on_market(self, version: int, offers: list | None, online: set[str]) -> None:
        before = self.stall.yours
        if not self.stall.put(version, offers, online):
            return
        self._renew()
        there = {one.number for one in self.stall.yours}
        gone = sorted({one.item for one in before if one.number not in there | self._out and one.seller == self.stall.me and not one.buying})
        if gone:
            self.says.emit(f"Out of the Market: {', '.join(gone)}", "You don't have that anymore.", True)

    def on_no_market(self) -> None:
        if self.stall.close():
            self._renew()

    def on_collected(self) -> None:
        """Your account knows what you have now. What you don't have anymore is out of the Market by then."""
        if self.stall.yours:
            self.look()

    def on_account(self) -> None:
        """Somebody logged in or out."""
        me = self._account.person.number if self._account.person else ""
        self._line.follow(self._account.person)
        if me != self.stall.me:
            self.trades.on_trades([])
            self.stall.me = me
            self.stall.look_who_is_there()
            for page in {*self._selling, *self._choosing}:
                page.cover(None)
            self._renew()

    def on_trades(self, person: Person, trades: list) -> None:
        """Something happened with a trade, or the line is there again."""
        if not self._account.person or person.key != self._account.person.key:
            return
        before = {one.number for one in self.trades.all}
        self.trades.on_trades(trades)
        self._out |= {one.goods.number for one in self.trades.all if not one.asked and one.state in ("meeting", "done")}
        if before - {one.number for one in self.trades.all if one.state in ("asked", "yes", "meeting")}:
            self.look()  # one of them is over, so that listing can be gone

    def _renew(self) -> None:
        for page in (*self.pages, self._beequips, self._stickers):
            if page:
                page.renew()

    def close(self) -> None:
        self._line.hang_up()
        self.trades.close()

    # ---------------------------------------------------------- what you click on a listing

    def _on_offer(self, page: Covered, part: str, offer: Offer) -> None:
        trade = self.trades.asking(offer)
        if part in ("buy", "sell", "try"):
            self._answer(page, offer)
        elif part in ("go", "stop") and trade:
            self.trades.say(trade, part)
        elif part == "profile":
            QDesktopServices.openUrl(QUrl(f"https://www.roblox.com/users/{offer.seller}/profile"))
        elif part == "out" and self._account.person:
            self._out.add(offer.number)
            cloud.take_out(self._account.person, offer.number, self._tell)
        elif part == "change":
            self._change(page, offer)

    def _answer(self, page: Covered, offer: Offer) -> None:
        """You want to buy it, or you have what somebody wants."""
        if not offer.buying or not self._account.person:
            self.trades.answer(offer)
        elif offer.sticker:
            if (self._mine.album.book or {}).get(offer.item, 0) >= offer.amount:
                self.trades.answer(offer)
            else:
                self.says.emit("You don't have that" if offer.amount == 1 else f"You don't have {offer.amount} of those", COLLECT, False)
        else:
            stars = int(offer.potential or 0)
            fits = [one for one in self._beequips.worn() if one.name == offer.item and one.stars >= stars]
            nothing = "You don't have that" if not stars else "You don't have one like that"
            self._choose(page, fits, nothing, lambda one: self.trades.answer(offer, self._place(one)))

    # ---------------------------------------------------------- what you put there

    def _change(self, page: Covered, offer: Offer) -> None:
        """You want another price for it."""
        price = dict(number=offer.number, amount=offer.amount, signs=offer.signs, wants=offer.wants)
        if offer.buying:
            self._start(page, Sale(offer.item, 1 if offer.beequip else MANY, buying=True, stars=int(offer.potential or 0), **price))
        else:
            most = 1 if offer.beequip else max(offer.amount, self._left(offer.item) + offer.amount)
            self._start(page, Sale(offer.item, most, self._who_wears(offer), dict(offer.about), **price))

    def _who_wears(self, offer: Offer) -> tuple[int, int] | None:
        """The column and row of the bee with this beequip."""
        found = [one for one in self._beequips.worn() if one.name == offer.item and same_beequip(one.sold, dict(offer.about))]
        return self._place(found[0]) if found else None

    @staticmethod
    def _place(one: Worn) -> tuple[int, int]:
        """The column and row of who wears it, as the macro counts them."""
        return one.cell[0] + 1, one.cell[1] + 1

    def _left(self, item: str) -> int:
        """How many of a sticker you have, without the ones that you sell already."""
        return (self._mine.album.book or {}).get(item, 0) - self.stall.for_sale(item)

    def _add(self, page: Goods, what: Beequip | Sticker, buying: bool) -> None:
        """You clicked on Add yours."""
        there = next((one for one in self.stall.yours if one.buying and one.item == what.name), None)
        if not self._account.person:
            self.says.emit("Log in first", "Then you can sell and buy.", False)
        elif buying and there:
            self._change(page, there)
        elif buying:
            self._start(page, Sale(what.name, 1 if what.name in BEEQUIPS else MANY, buying=True))
        elif isinstance(what, Beequip):
            have = [one for one in self._beequips.worn() if one.name == what.name]
            nothing = "It's in the Market already" if have else "You don't have that"
            self._choose(page, [one for one in have if self._beequips.to_sell(one)], nothing, lambda one: self._sell(page, one))
        elif self._left(what.name) > 0:
            self._sell(page, Icon(what))
        else:
            have = what.name in (self._mine.album.book or {})
            self.says.emit("It's in the Market already" if have else "You don't have that", "" if have else COLLECT, False)

    def _choose(self, page: Covered, fits: list[Worn], nothing: str, then: Callable[[Worn], None]) -> None:
        """One of your own beequips. When there is only one, that's the one."""
        if not fits:
            self.says.emit(nothing, "" if "already" in nothing else COLLECT, False)
            return
        if len(fits) == 1:
            then(fits[0])
            return
        if page not in self._choosing:
            choosing = self._choosing[page] = Choosing(page.back)
            choosing.closed.connect(lambda: page.cover(None))
            choosing.chosen.connect(lambda own: (page.cover(None), self._then(own)))
        self._then = lambda own: then(next(one for one in fits if one.cell == own.cell))
        self._choosing[page].start([Own(Offer(0, one.name, tuple(one.sold.items()), 1, 0, (), "", "", ""), one.bee, one.cell) for one in fits])
        page.cover(self._choosing[page], "Search a bonus or a bee")

    def _sell(self, page: Covered, one: Icon | Worn) -> None:
        """You clicked on Sell, on one of your own cards, or you chose it in the Market."""
        name = one.sticker.name if isinstance(one, Icon) else one.name
        left = self._left(name) if isinstance(one, Icon) else self._beequips.to_sell(one)
        if not self._account.person:
            self.says.emit("Log in first", "Then you can sell your stickers and beequips.", False)
        elif left <= 0:
            self.section.tabs.go(self.YOURS)
            self.opened.emit()
        elif not self._mine.saved:
            self._sync()
            self.says.emit("Your account doesn't have this yet", "Try it again in a moment.", False)
        elif isinstance(one, Icon):
            self._start(page, Sale(name, left))
        else:
            self._start(page, Sale(name, 1, self._place(one), one.sold))

    def _start(self, page: Covered, sale: Sale) -> None:
        if page not in self._selling:
            selling = self._selling[page] = Selling(page.back)
            selling.closed.connect(lambda: page.cover(None))
            selling.ready.connect(lambda sale: self._send(page, sale))
        self._selling[page].start(sale)
        page.cover(self._selling[page], f"Search what you {'give' if sale.buying else 'want'} for it")

    def _send(self, page: Covered, sale: Sale) -> None:
        if self._account.person:
            self._selling[page].wait(True)
            cloud.sell(self._account.person, sale, self._tell)

    def _answered(self, sale: Sale) -> Covered | None:
        """The page where you still see this sale. By now you can have closed it."""
        page = next((page for page, one in self._selling.items() if one.busy and one.sale is sale), None)
        if page:
            self._selling[page].wait(False)
        return page

    def on_offered(self, sale: Sale | None) -> None:
        """Cloudflare did it. Without a sale you took something out."""
        if sale:
            page = self._answered(sale)
            if page:
                page.cover(None)
            self.says.emit(f"The price of {sale.item} is changed" if sale.number else f"{sale.item} is in the Market", "", True)
        self.look()

    def on_not_offered(self, sale: Sale | None, why: str) -> None:
        self._answered(sale)
        self.says.emit(*NO.get(why, CLOSED), False)
        self.look()
