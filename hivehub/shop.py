"""Brings the Market, your account and your own things together: it looks what everybody sells, puts there what you sell, and
keeps the line for your trades (trades.py)."""
from __future__ import annotations

import time
from typing import Callable

from PySide6.QtCore import QObject, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices

from . import cloud, theme
from .account import Account
from .line import Line
from .market import BeequipsForSale, Offer, Stall, StickersForSale, YourOffers, same_beequip
from .mine import Mine
from .roblox import Person
from .selling import Sale, Selling
from .shelf import Icons
from .stickers import Icon
from .trades import CLOSED, Trades
from .user import Worn
from .widgets import Section

NO = {  # what Cloudflare says, and what that means
    "gone": ("You don't have that anymore", "Press Collect data, so that HiveHub knows what you have now."),
    "too many": ("You already sell 60 things", "Take something out of the Market first."),
    "unknown": ("This beequip can't be sold yet", "HiveHub doesn't know one of its bonuses."),
    "too often": ("That goes too fast", "Try it again in a minute."),
    "key": ("You're not logged in anymore", "Log in and try it again."),
}


class Shop(QObject):
    EVERY, SOONEST = 60, 8  # seconds between two looks while you see the Market, and after so many it looks again when you open it

    says = Signal(str, str, bool)  # a message with two lines, and whether that is good news
    opened = Signal()  # it wants to show the tab Market

    def __init__(self, account: Account, mine: Mine, game, tell: Callable[..., None], sync: Callable[[], None]) -> None:
        super().__init__()
        self.stall, self.trades, self._line = Stall(), Trades(account, game, tell), Line(tell)
        self._account, self._mine, self._tell, self._sync = account, mine, tell, sync
        self.stall.buying = self.trades.buying
        self.trades.says.connect(self.says)
        self.trades.changed.connect(self._renew)
        one, two, three = theme.IN_MARKET
        self.pages = StickersForSale(self.stall, one, theme.ALBUM), BeequipsForSale(self.stall, two, theme.SLATE), YourOffers(self.stall, three, theme.MOSS)
        self.section = Section(*((name, page, page.search) for name, page in zip(("Stickers", "Beequips", "Your offers"), self.pages)))
        self.section.tabs.changed.connect(lambda _: self.look_soon())
        self._yours: list[Icons] = []  # the pages in the tab User
        self._selling: dict[Icons, Selling] = {}
        self._out: set[int] = set()  # the offers that you took out yourself, or sold
        self._looked = 0.0
        self._again = QTimer(self, interval=self.EVERY * 1000)
        self._again.timeout.connect(lambda: self.section.isVisible() and self.section.window().isActiveWindow() and self.look())
        self._again.start()
        for page in self.pages:
            page.asked.connect(lambda part, one, page=page: self._on_offer(page, part, one))

    def follow(self, *pages: Icons) -> None:
        """You can sell what is on these pages."""
        self._yours += pages
        for page in pages:
            page.asked.connect(lambda _, one, page=page: self._sell(page, one))

    # ---------------------------------------------------------- what everybody sells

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
        gone = sorted({one.item for one in before if one.number not in there | self._out and one.seller == self.stall.me})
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
            for page in self._selling:
                page.cover(None)
            self._renew()

    def on_trades(self, person: Person, trades: list) -> None:
        """Something happened with a trade, or the line is there again."""
        if not self._account.person or person.key != self._account.person.key:
            return
        before = {one.number for one in self.trades.all}
        self.trades.on_trades(trades)
        self._out |= {one.goods.number for one in self.trades.all if one.selling and one.state in ("meeting", "done")}
        if before - {one.number for one in self.trades.all if one.state in ("asked", "yes", "meeting")}:
            self.look()  # one of them is over, so what was sold can be gone

    def _renew(self) -> None:
        for page in (*self.pages, *self._yours):
            page.renew()

    def close(self) -> None:
        self._line.hang_up()
        self.trades.close()

    # ---------------------------------------------------------- what you sell

    def _on_offer(self, page: Icons, part: str, offer: Offer) -> None:
        """You clicked on something of the card of an offer."""
        trade = self.trades.buying(offer)
        if part == "buy":
            self.trades.buy(offer)
        elif part in ("go", "stop") and trade:
            self.trades.say(trade, part)
        elif part == "profile":
            QDesktopServices.openUrl(QUrl(f"https://www.roblox.com/users/{offer.seller}/profile"))
        elif part == "out" and self._account.person:
            self._out.add(offer.number)
            cloud.take_out(self._account.person, offer.number, self._tell)
        elif part == "change":
            most = 1 if offer.beequip else max(offer.amount, self._left(offer.item) + offer.amount)
            self._start(page, Sale(offer.item, most, self._who_wears(offer), dict(offer.about), offer.number, offer.amount, offer.signs, offer.wants))

    def _who_wears(self, offer: Offer) -> tuple[int, int] | None:
        """The column and row of the bee with this beequip."""
        for (column, row), bee in self._mine.hive.cells.items():
            if bee.get("Beequip") == offer.item and same_beequip(bee, dict(offer.about)):
                return column + 1, row + 1
        return None

    def _left(self, item: str) -> int:
        """How many of a sticker you have, without the ones that you sell already."""
        return (self._mine.album.book or {}).get(item, 0) - self.stall.for_sale(item)

    def _sell(self, page: Icons, one: Icon | Worn) -> None:
        """You clicked on Sell, on one of your own cards."""
        if not self._account.person:
            self.says.emit("Log in first", "Then you can sell your stickers and beequips.", False)
        elif not page.to_sell(one):
            self.section.tabs.go(2)
            self.opened.emit()
        elif not self._mine.saved:
            self._sync()
            self.says.emit("Your account doesn't have this yet", "Try it again in a moment.", False)
        elif isinstance(one, Icon):
            self._start(page, Sale(one.sticker.name, page.to_sell(one)))
        else:
            self._start(page, Sale(one.name, 1, (one.cell[0] + 1, one.cell[1] + 1), one.sold))

    def _start(self, page: Icons, sale: Sale) -> None:
        if page not in self._selling:
            selling = self._selling[page] = Selling(page.back)
            selling.closed.connect(lambda: page.cover(None))
            selling.ready.connect(lambda sale: self._send(page, sale))
        self._selling[page].start(sale)
        page.cover(self._selling[page], "Search what you want for it")

    def _send(self, page: Icons, sale: Sale) -> None:
        if self._account.person:
            self._selling[page].wait(True)
            cloud.sell(self._account.person, sale, self._tell)

    def _answered(self, sale: Sale) -> Icons | None:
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
