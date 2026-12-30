"""Trades: somebody answers a listing in the Market. That is the buyer when it's for sale, and the seller when somebody wants to
have it. This says what you see of that, and brings both of you to the same server of the game.

What the states mean is in migrations/market/0002_trades.sql. Every time that something changes, all of your trades come again
over the line (line.py). Who presses "Go to the server" first, picks one that is almost empty. The other one goes there too.
"""
from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass
from typing import Callable, NamedTuple

from PySide6.QtCore import QObject, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices

from . import cloud, servers
from .account import Account
from .market import Offer, Part, read_offer
from .popup import Popup, Says

log = logging.getLogger(__name__)

LATER = 10 * 60  # seconds that a message stays away
BACK = 5 * 60  # and that it asks whether you want to go back to your own server
OLD = 15 * 60  # after this the server of a meeting can be closed. See FRESH in worker/trades.js
PATIENCE = 75  # seconds for Roblox to open and to join a server
LATE = 10 * 60  # and so many more, because sometimes Roblox updates itself first

STOP, GO = ("stop", "Stop", "red"), ("go", "Go to the server", "green")
NO = {  # what Cloudflare says, and what that means
    "sold": ("That isn't in the Market anymore", "Somebody else was faster, or it was taken out."),
    "changed": ("The price is different now", "Look at it again."),
    "said no": ("You heard no already", "You can ask it again tomorrow."),
    "too many": ("You're waiting for 10 people already", "Stop with one of those first."),
    "not yours": ("You don't have that anymore", "Press Collect data, so that HiveHub knows what you have now."),
    "too few stars": ("That one isn't good enough", "They want more stars or other bonuses."),
    "unknown": ("This beequip can't be sold yet", "HiveHub doesn't know one of its bonuses."),
    "gone": ("That trade is over", ""),
    "too often": ("That goes too fast", "Try it again in a minute."),
}
CLOSED = "The Market can't be reached now", "Try it again later."


class Trade(NamedTuple):
    number: int
    selling: bool  # you are the one who sells
    asked: bool  # you answered the listing. So the other one put it there, and says yes or no
    state: str
    server: str  # where to meet
    since: float  # when the last thing happened
    other: str  # the number of the other one at Roblox
    name: str
    username: str
    online: bool  # whether the other one has HiveHub open
    rep: int
    goods: Offer
    offered: bool = False  # the buyer offers something else than what the seller asked
    asks: tuple[Part, ...] = ()  # and that is what the seller asked

    @property
    def key(self) -> tuple[int, bool]:
        """You can be on both sides, when you try it with yourself."""
        return self.number, self.selling

    @property
    def who(self) -> str:
        return self.name if self.name.lower() == self.username.lower() else f"{self.name} (@{self.username})"


def read_trade(said: dict) -> Trade | None:
    """What Cloudflare says about it, or None when this version of the app doesn't know something in it."""
    try:
        goods = read_offer({**said, "id": said["offer"], "seller": 0 if said["me"] == "seller" else said["other"]})
        if not goods:
            return None
        selling, since = said["me"] == "seller", time.time() - float(said["age"])
        about = str(said["other"]), str(said["name"]), str(said["username"]), bool(said["online"]), int(said["rep"]), goods
        state = bool(said["asked"]), str(said["state"]), str(said["server"] or ""), since
        listing = said.get("asks") and read_offer({**said, **said["asks"], "id": said["offer"], "seller": 0})
        return Trade(int(said["id"]), selling, *state, *about, offered=bool(said.get("offered")), asks=tuple(listing.price) if listing else ())
    except (LookupError, TypeError, ValueError):
        log.warning("There is a trade that can't be read: %.200s", said)
        return None


@dataclass
class _Trip:
    """You are going to the server of a trade, or are there."""

    key: tuple[int, bool]
    server: str = ""
    mine: bool = False  # you picked that server
    how: str = "looking"  # then opening, and after that there, elsewhere or failed
    why: tuple[str, str] = "Roblox didn't open that server", "Maybe it was closed just now."  # when it failed


class Trades(QObject):
    says = Signal(str, str, bool)  # a message for in the window with two lines, and whether that is good news
    changed = Signal()
    answered = Signal(bool)  # whether what you said last went well

    def __init__(self, account: Account, game, tell: Callable[..., None]) -> None:
        super().__init__()
        self._account, self._tell = account, tell
        self.all: list[Trade] = []
        self.popup = Popup(game)
        self.popup.clicked.connect(self._on_click)
        self._shown: Trade | None = None  # what the message is about
        self._busy = False  # Cloudflare has to answer
        self._later: dict[tuple, float] = {}  # messages that you don't want to see now, and until when
        self._trip: _Trip | None = None
        self._looked: set[tuple] = set()  # the meetings where it looked whether you are there already
        self._home = ""  # the server that you were in before the trade
        self._until = 0.0  # it asks whether you want to go back there until then
        self._done = False  # you just said that a trade is done
        self._answered: Offer | None = None  # the listing that you just answered
        self._paused = False
        self._clock = QTimer(self, interval=5000)
        self._clock.timeout.connect(self._show)
        self._clock.start()

    # ---------------------------------------------------------- what there is

    def on_trades(self, trades: list) -> None:
        self.all = [trade for one in trades if (trade := read_trade(one))]
        now = self._trip and next((one for one in self.all if one.key == self._trip.key and one.state in ("yes", "meeting")), None)
        if not now:
            self._trip = None
        elif self._trip.how == "there" and not self._trip.mine and now.server != self._trip.server:  # the other one is somewhere else
            self._trip.how = "elsewhere"
        self._look_where_you_are()
        self.changed.emit()
        self._show()

    def _look_where_you_are(self) -> None:
        """HiveHub can start again in the middle of a trade."""
        for one in self.all:
            if not self._trip and one.state == "meeting" and (one.key, one.server) not in self._looked:
                self._looked.add((one.key, one.server))
                if one.server and servers.here() == one.server:
                    self._trip = _Trip(one.key, one.server, how="there")

    def asking(self, offer: Offer) -> Trade | None:
        """When you answered this listing already."""
        return next((one for one in self.all if one.asked and one.goods.number == offer.number), None)

    def pause(self, paused: bool) -> None:
        """No messages on top of the game while the macro looks at it."""
        self._paused = paused
        self._show()

    def close(self) -> None:
        self._clock.stop()
        self._trip = None
        self.popup.say(None)

    # ---------------------------------------------------------- the message

    def _show(self) -> None:
        self._shown, says = (None, None) if self._paused else self._what()
        self.popup.say(says, self._busy)

    def _what(self) -> tuple[Trade | None, Says | None]:
        """The most important thing to say now."""
        trip = self._trip and next((one for one in self.all if one.key == self._trip.key), None)
        if trip:
            return trip, self._about_trip(trip)
        for one in self.all:
            if one.state in ("no", "stopped", "gone", "done"):
                return one, self._about_end(one)
        if self._home:
            self._until = self._until or time.time() + BACK
            if time.time() < self._until:
                title = "The trade is done!" if self._done else "Back to your own server?"
                return None, Says(title, "You can go back to the server where you were before.", (("back", "Go back", "green"), ("stay", "Stay here", "light")))
            self._home = ""
        for state in ("meeting", "yes", "asked"):
            for one in self.all:
                if one.state == state and self._later.get(self._name_of(one), 0) < time.time():
                    says = self._about(one)
                    if says:
                        return one, says
        return None, None

    @staticmethod
    def _name_of(one: Trade) -> tuple:
        """For a message that comes later. With something new it's another message."""
        return one.key, one.state, one.online

    @staticmethod
    def _with(one: Trade, title: str, words: str, *buttons: tuple[str, str, str]) -> Says:
        """With what both of you give."""
        return Says(title, words, buttons, one.goods, one.selling, one.who, one.online, one.rep)

    def _about(self, one: Trade) -> Says | None:
        if one.state == "asked":
            buttons = ("yes", "Yes", "green"), ("no", "No", "red"), ("later", "Later", "light")
            wish = "made you an offer" if one.offered else "wants to buy this" if one.selling else "wants to sell you this"
            return None if one.asked else self._with(one, f"{one.name} {wish}", "", *buttons)._replace(instead_of=one.asks)
        if one.state == "meeting":
            return self._with(one, f"{one.name} is waiting for you", "Go to the same server. You leave the one that you're in now.", GO, STOP)
        if not one.online:
            return Says(f"{one.name} isn't online now", "You both get a message when you're both there.", (("later", "OK", "green"), STOP))
        words = "HiveHub picks a server that is almost empty, for both of you. You leave the one that you're in now."
        return self._with(one, f"{one.name} said yes!" if one.asked else f"Meet {one.name}", words, GO, STOP)

    def _about_trip(self, one: Trade) -> Says:
        again = ("go", "Try again", "green"), STOP
        match self._trip.how:
            case "looking" | "opening":
                return Says("Opening Roblox\u2026", f"You go to a server for your trade with {one.name}.", (STOP,))
            case "failed":
                return Says(*self._trip.why, again)
            case "elsewhere":
                return Says(f"You're not in the server of {one.name}", "Roblox brought you to another one.", again)
        words = "Send a trade request in the game, and look well at what is in it."
        return self._with(one, f"Trade with {one.name}", words, ("done", "Done", "green"), ("go", "Join again", "light"), STOP)

    @staticmethod
    def _about_end(one: Trade) -> Says:
        title, words = {
            "no": (f"{one.name} said no", f"You can't {'sell' if one.selling else 'buy'} {one.goods.item} for that now." + " Try another offer." * one.offered),
            "stopped": (f"{one.name} stopped the trade", f"It was about {one.goods.item}."),
            "gone": (f"{one.goods.item} is gone", f"{one.name} doesn't {'want' if one.selling else 'sell'} it anymore."),
            "done": ("The trade is done!", f"{one.name} says that it's done."),
        }[one.state]
        return Says(title, words, (("seen", "OK", "green"),))

    # ---------------------------------------------------------- what you do

    def answer(self, offer: Offer, **more) -> None:
        """You want to buy what is in this listing, or to sell what somebody wants there. `more` is what you give, or which beequip
        that you sell. See askFor() in worker/trades.js."""
        self._answered = offer
        self._ask({"offer": offer.number, "amount": offer.amount, "signs": offer.signs, "wants": [part.letter() for part in offer.wants], **more}, "answered")

    def say(self, trade: Trade, what: str) -> None:
        if what == "go":
            self._go(trade)
        elif what == "later":
            self._later[self._name_of(trade)] = time.time() + (LATER if trade.state == "asked" else 24 * 3600)
        else:
            self._done = what == "done" or (what == "seen" and trade.state == "done")
            self._ask({"trade": trade.number, "say": what}, "said")
            if what == "seen":
                self.all = [one for one in self.all if one.number != trade.number]
                self.changed.emit()
        self._show()

    def _on_click(self, part: str) -> None:
        if part == "back":
            self._open(self._home)
        if part in ("back", "stay"):
            self._home = ""
            self._show()
        elif self._shown:
            self.say(self._shown, part)

    def _ask(self, letter: dict, then: str) -> None:
        """Tells what is in `then` when Cloudflare did it, or "not_said"."""
        person, self._busy = self._account.person, True

        def go() -> None:
            try:
                cloud.trade(person, letter)
            except cloud.NoAnswer as problem:
                self._no(person, problem)
            else:
                self._tell(then)

        threading.Thread(target=go, name="trade", daemon=True).start()

    def _no(self, person, problem: cloud.NoAnswer) -> None:
        log.info("That trade didn't work: %s", problem)
        self._tell("not_said", why=problem.why)
        if isinstance(problem, cloud.KeyEnded):
            self._tell("key_ended", person=person)

    def on_answered(self) -> None:
        self._busy = False
        if self._answered.online:
            self.says.emit(f"{self._answered.name} gets a message now", "You hear it when there is an answer.", True)
        else:
            self.says.emit(f"{self._answered.name} isn't online now", "They get your message when they open HiveHub.", True)
        self.answered.emit(True)
        self._show()

    def on_said(self) -> None:
        self._busy = False
        self._show()

    def on_not_said(self, why: str) -> None:
        self._busy = False
        self.says.emit(*NO.get(why, CLOSED), False)
        self.answered.emit(False)
        self._show()

    # ---------------------------------------------------------- to the same server

    def _go(self, trade: Trade) -> None:
        before, person = self._trip, self._account.person
        trip = self._trip = _Trip(trade.key)
        server = trade.server if trade.state == "meeting" and time.time() - trade.since < OLD else ""
        if before and before.how == "failed" and before.mine:
            server = ""  # that one is gone, so it has to be another one

        def go() -> None:
            home = servers.here()
            try:
                trip.server = server
                if not server:
                    picked = servers.quiet()
                    if trip is not self._trip:  # you stopped already
                        return
                    trip.server = str(cloud.trade(person, {"trade": trade.number, "say": "meet", "server": picked, "was": trade.server or None})["server"])
                    trip.mine = trip.server == picked
            except servers.NoServer as problem:
                log.info("Roblox didn't give its servers: %s", problem)
                trip.why = "Roblox didn't give its servers", "Try it again in a minute."
                self._tell("arrived", trip=trip, at="")
            except cloud.NoAnswer as problem:
                trip.how, trip.why = "failed", NO.get(problem.why, CLOSED)
                self._no(person, problem)
            else:
                self._tell("meet", trip=trip, home=home)

        threading.Thread(target=go, name="trade", daemon=True).start()

    def on_meet(self, trip: _Trip, home: str) -> None:
        """It's known where to go. Now Roblox has to go there."""
        if trip is not self._trip:
            return
        if home != trip.server:
            self._home, self._until = self._home or home, 0.0
        after, trip.how = time.time(), "opening"
        self._open(trip.server)
        self._show()

        def go() -> None:
            for seconds in (PATIENCE, LATE):
                at = servers.arrival(after, seconds, lambda: trip is self._trip)
                self._tell("arrived", trip=trip, at=at)
                if at != "":
                    break

        threading.Thread(target=go, name="trip", daemon=True).start()

    def on_arrived(self, trip: _Trip, at: str | None) -> None:
        """Roblox says in its log where you are now. Nothing when you aren't anywhere, and None when it can't be known."""
        if trip is not self._trip:
            return
        log.info("Wanted to go to server %s, and came in %s", trip.server or "?", at if at else "nothing" if at == "" else "something unknown")
        if at and at != trip.server and trip.mine:  # the other one comes to where you are
            self._ask({"trade": trip.key[0], "say": "meet", "server": at, "was": trip.server}, "said")
            trip.server = at
        elif not trip.mine:  # by now that can be another one
            trip.server = next((one.server for one in self.all if one.key == trip.key and one.server), trip.server)
        trip.how = "failed" if at == "" else "there" if at in (None, trip.server) else "elsewhere"
        self._show()

    @staticmethod
    def _open(server: str) -> None:
        QDesktopServices.openUrl(QUrl(servers.link(server)))
