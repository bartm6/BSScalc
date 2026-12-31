"""Trades: somebody answers a listing in the Market. That is the buyer when it's for sale, and the seller when somebody wants to
have it. This says what you see of that, and brings both of you to the same server of the game.

What the states mean is in migrations/market/0002_trades.sql. Every time that something changes, all of your trades come again
over the line (line.py). After a yes, both have two minutes to click Join. Nobody goes anywhere before both did that. Then the
buyer goes to the server of the seller, or else the seller to the one of the buyer. When neither is possible, or when there is
no room, both go to a server that is almost empty.
"""
from __future__ import annotations

import logging
import math
import threading
import time
from dataclasses import dataclass
from typing import Callable, NamedTuple

from PySide6.QtCore import QObject, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices

from . import cloud, servers
from .account import Account
from .market import Offer, Part, read_offer
from .popup import Line, Popup, Says

log = logging.getLogger(__name__)

LATER = 10 * 60  # seconds that a message stays away
BACK = 5 * 60  # and that it asks whether you want to go back to your own server
OLD = 15 * 60  # after this the server of a meeting can be closed. See FRESH in worker/trades.js
PATIENCE = 75  # seconds for Roblox to open
LATE = 10 * 60  # and so many more, because sometimes Roblox updates itself first
MOVES = 3  # so many times it opens Roblox by itself for one trade. After that you have to click

# The buttons in the messages: what they do, what is on them and how they look
YES, NOT, NOT_NOW, OK = ("yes", "Yes", "green"), ("no", "No", "red"), ("later", "Later", "light"), ("later", "OK", "green")
JOIN, TRY_AGAIN, STOP = ("join", "Join", "green"), ("join", "Try again", "green"), ("stop", "Stop", "red")
GO, GO_AGAIN, DONE = ("go", "Join", "green"), ("go", "Join again", "light"), ("done", "Done", "green")
NO = {  # what Cloudflare says, and what that means
    "sold": ("That isn't in the Market anymore", "Somebody else was faster, or it was unlisted."),
    "changed": ("The price is different now", "Look at it again."),
    "said no": ("You heard no already", "You can ask it again tomorrow."),
    "too many": ("You're waiting for 10 people already", "Stop with one of those first."),
    "not yours": ("You don't have that anymore", "Press Inspect hive, so that HiveHub knows what you have now."),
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
    until: float | None = None  # after a yes: until then you both can click Join. It didn't start yet when you weren't both there
    joined: bool = False  # you clicked it
    ready: bool = False  # and the other one did
    here: bool = False  # the other one is in that server

    @property
    def key(self) -> tuple[int, bool]:
        """You can be on both sides, when you try it with yourself."""
        return self.number, self.selling

    @property
    def stage(self) -> str:
        """The state, but a yes can be a few things: you aren't both there (apart), you have to click Join (join), you did and the
        other one didn't (joined), or the time is over (hold)."""
        if self.state != "yes":
            return self.state
        return "apart" if self.until is None else "hold" if time.time() >= self.until else "joined" if self.joined else "join"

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
        until = None if said.get("left") is None else time.time() + float(said["left"])
        together = until, bool(said.get("joined")), bool(said.get("ready")), bool(said.get("here"))
        return Trade(int(said["id"]), selling, *state, *about, bool(said.get("offered")), tuple(listing.price) if listing else (), *together)
    except (LookupError, TypeError, ValueError):
        log.warning("There is a trade that can't be read: %.200s", said)
        return None


@dataclass
class _Trip:
    """You are going to the server of a trade, or are there."""

    key: tuple[int, bool]
    server: str = ""
    how: str = "looking"  # for a server, then opening, and after that there or failed
    visit: bool = False  # the other one plays there
    again: bool = False  # it was another server before
    moves: int = 0  # so many times Roblox was opened for it
    since: float = 0.0  # when Roblox started to go there
    stayed: bool = False  # you were there already
    full: bool = False  # you couldn't get in there, so it has to be another one
    why: tuple[str, str] = "", ""  # when it failed


class Trades(QObject):
    says = Signal(str, str, bool)  # a message for in the window with two lines, and whether that is good news
    changed = Signal()
    answered = Signal(bool)  # whether what you said last went well

    def __init__(self, account: Account, game, tell: Callable[..., None]) -> None:
        super().__init__()
        self._account, self._game, self._tell = account, game, tell
        self.all: list[Trade] = []
        self.popup = Popup(game)
        self.popup.clicked.connect(self._on_click)
        self._shown: Trade | None = None  # what the message is about
        self._listed: list[tuple] = []  # what all messages are about, in the same order as in the list
        self._chosen: tuple | None = None  # the one that you clicked there
        self._busy = False  # Cloudflare has to answer
        self._later: dict[tuple, float] = {}  # messages that you don't want to see now, and until when
        self._joined: set[int] = set()  # where you clicked Join. Only for those HiveHub opens Roblox by itself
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
        self._alarm = QTimer(self, singleShot=True)  # when the time to click Join is over
        self._alarm.timeout.connect(self._on_time)

    # ---------------------------------------------------------- what there is

    def on_trades(self, trades: list) -> None:
        # Cloudflare counts in whole seconds. When it's the same time as before, the clock in the message shouldn't jump
        ends = {one.key: one.until for one in self.all if one.until}
        same = lambda one: one.until and abs(one.until - ends.get(one.key, 0)) < 2
        self.all = [one._replace(until=ends[one.key]) if same(one) else one for one in map(read_trade, trades) if one]
        self._joined &= {one.number for one in self.all}
        if self._trip and not any(one.key == self._trip.key and one.state == "meeting" for one in self.all):
            self._trip = None
        self._look_where_you_are()
        self._follow()
        self._on_time()

    def _on_time(self) -> None:
        """Something changed, or the time of a trade is over."""
        ends = [one.until - time.time() for one in self.all if one.stage in ("join", "joined")]
        if ends:
            self._alarm.start(max(0, math.ceil(1000 * min(ends))))
        self.changed.emit()
        self._show()

    def _look_where_you_are(self) -> None:
        """HiveHub can start again in the middle of a trade."""
        for one in self.all:
            if not self._trip and one.state == "meeting" and (one.key, one.server) not in self._looked:
                self._looked.add((one.key, one.server))
                if one.server and servers.here() == one.server:
                    self._trip = _Trip(one.key, one.server, how="there", stayed=True)

    def asking(self, offer: Offer) -> Trade | None:
        """When you answered this listing already."""
        return next((one for one in self.all if one.asked and one.goods.number == offer.number), None)

    def _with_somebody(self, besides: Trade) -> str:
        """The name of who you are trading with at this moment. When nobody said that it's done, that isn't forever."""
        now = (one for one in self.all if one.state == "meeting" and time.time() - one.since < OLD)
        return next((one.name for one in now if one.number != besides.number), "")

    def pause(self, paused: bool) -> None:
        """No messages on top of the game while the macro looks at it, and the game has to stay where it is."""
        self._paused = paused
        self._follow()
        self._show()

    def close(self) -> None:
        self._clock.stop()
        self._alarm.stop()
        self._trip = None
        self.popup.say(None)

    # ---------------------------------------------------------- the messages

    def _show(self) -> None:
        found = [] if self._paused else self._messages()
        key = lambda one: one.key if one else ()
        self._shown, says = next(((one, says) for one, says in found if key(one) == self._chosen), found[0] if found else (None, None))
        found.sort(key=lambda one: key(one[0]))  # so that they don't change places
        self._listed = [key(one) for one, _ in found]
        if self._chosen not in self._listed:
            self._chosen = None
        lines = [self._line(one, says) for one, says in found] if len(found) > 1 else []
        self.popup.say(says, self._busy, lines, self._listed.index(key(self._shown)) if lines else 0)

    def _messages(self) -> list[tuple[Trade | None, Says]]:
        """Everything that there is to say now, the most important first."""
        trip = self._trip and next((one for one in self.all if one.key == self._trip.key), None)
        found, numbers = [(trip, self._about_trip(trip))] if trip else [], {trip.number} if trip else set()
        for stages in (("join", "joined"), ("no", "stopped", "gone", "done"), (), ("meeting",), ("asked",), ("hold",), ("apart",)):
            if not stages and not found:
                found += self._about_home()
            for one in self.all:
                # When you try it with yourself you're on both sides, and one message about that is enough
                if one.stage in stages and one.number not in numbers and self._later.get(self._name_of(one), 0) < time.time():
                    if says := self._about(one):
                        numbers.add(one.number)
                        found.append((one, says))
        return found

    @staticmethod
    def _name_of(one: Trade) -> tuple:
        """For a message that comes later. With something new it's another message."""
        return one.key, one.stage, one.online, one.ready

    def _line(self, one: Trade | None, says: Says) -> Line:
        """How that message looks in the list."""
        if not one:
            return Line(says.title)
        busy = self._trip is not None and self._trip.key == one.key
        next_one = "Comes after this trade" if self._with_somebody(one) else "Busy with another trade"
        words = {
            "asked": " + ".join(part.words for part in one.goods.price), "join": "Click Join", "joined": "Has to click Join", "hold": "On hold",
            "apart": next_one if one.online else "Isn't online now", "meeting": "Your trade now" if busy else "Waits for you",
            "no": "Said no", "stopped": "Stopped the trade", "gone": "It's gone", "done": "The trade is done",
        }[one.stage]  # fmt: skip
        return Line(one.name, words, one.goods.item, one.online, says.until)

    @staticmethod
    def _with(one: Trade, title: str, words: str, *buttons: tuple[str, str, str]) -> Says:
        """With what both of you give."""
        return Says(title, words, buttons, one.goods, one.selling, one.who, one.online, one.rep)

    def _about(self, one: Trade) -> Says | None:
        name, other = one.name, self._with_somebody(one)
        match one.stage:
            case "asked":
                wish = "made you an offer" if one.offered else "wants to buy this" if one.selling else "wants to sell you this"
                return None if one.asked else self._with(one, f"{name} {wish}", "", YES, NOT, NOT_NOW)._replace(instead_of=one.asks)
            case "join":
                title = f"{name} is ready" if one.ready else f"{name} said yes!" if one.asked else f"Trade with {name} now?"
                words = f"{'Click Join, and' if one.ready else 'When you both click Join,'} HiveHub brings you to the same server."
                return self._with(one, title, words, JOIN, STOP)._replace(until=one.until)
            case "joined":
                return Says(f"Waiting for {name}", f"{name} has to click Join too. You don't go anywhere before that.", (STOP,), until=one.until)
            case "hold":
                late = f"{name} didn't" if one.joined else "You didn't" if one.ready else "You both didn't"
                again = f"First finish your trade with {other}." if other else "You still agree on the price, so you can try it again."
                words = f"{late} click Join in time. {again if one.online else f'And {name} is not online now.'}"
                return Says("The trade didn't go through", words, (TRY_AGAIN, NOT_NOW, STOP) if one.online and not other else (OK, STOP))
            case "apart" if not one.online:
                return Says(f"{name} isn't online now", "You both get a message when you're both there.", (OK, STOP))
            case "apart":
                after = f"your trade with {other}" if other else "that other trade"
                return Says(f"{name} is {'next' if other else 'busy'}", f"You both get a message when {after} is done.", (OK, STOP))
            case "meeting":
                words = "Go to the same server. You leave the one that you're in now."
                return self._with(one, f"{name} is waiting for you", words, GO, DONE[:2] + ("light",), STOP)
        return self._about_end(one)

    def _about_trip(self, one: Trade) -> Says:
        trip, name = self._trip, one.name
        match trip.how:
            case "looking":
                return Says("Looking for a server\u2026", "One that is almost empty, for both of you.", (STOP,))
            case "opening":
                both = "There was no room, so you both go to another server." if trip.again else "You both go to a server that is almost empty."
                return Says("Opening Roblox\u2026", f"You go to the server of {name}." if trip.visit else both, (STOP,))
            case "failed":
                return Says(*trip.why, (("go", "Try again", "green"), STOP))
        if one.here:
            words = "Send a trade request in the game, and look well at what is in it."
            return self._with(one, f"Trade with {name}", words, DONE, GO_AGAIN, STOP)
        title, first = ("is coming to you", "Stay in this server.") if trip.stayed else ("is on the way", "You're in the right server.")
        return self._with(one, f"{name} {title}", f"{first} When {name} is there, send a trade request in the game.", DONE, GO_AGAIN, STOP)

    def _about_home(self) -> list[tuple[None, Says]]:
        if not self._home:
            return []
        self._until = self._until or time.time() + BACK
        if time.time() >= self._until:
            self._home = ""
            return []
        title = "The trade is done!" if self._done else "Back to your own server?"
        return [(None, Says(title, "You can go back to the server where you were before.", (("back", "Go back", "green"), ("stay", "Stay here", "light"))))]

    @staticmethod
    def _about_end(one: Trade) -> Says | None:
        ends = {
            "no": (f"{one.name} said no", f"You can't {'sell' if one.selling else 'buy'} {one.goods.item} for that now." + " Try another offer." * one.offered),
            "stopped": (f"{one.name} stopped the trade", f"It was about {one.goods.item}."),
            "gone": (f"{one.goods.item} is gone", f"{one.name} doesn't {'want' if one.selling else 'sell'} it anymore."),
            "done": ("The trade is done!", f"{one.name} says that it's done."),
        }
        return Says(*ends[one.stage], (("seen", "OK", "green"),)) if one.stage in ends else None

    # ---------------------------------------------------------- what you do

    def answer(self, offer: Offer, **more) -> None:
        """You want to buy what is in this listing, or to sell what somebody wants there. `more` is what you give, or which beequip
        that you sell. See askFor() in worker/trades.js."""
        self._answered = offer
        letter = {"offer": offer.number, "amount": offer.amount, "signs": offer.signs, "wants": [part.letter() for part in offer.wants], **more}
        self._ask(lambda: letter, "answered")

    def say(self, trade: Trade, what: str) -> None:
        if what == "go":
            self._go(trade, clicked=True)
        elif what == "join":
            self._join(trade)
        elif what == "later":
            self._later[self._name_of(trade)] = time.time() + (LATER if trade.state == "asked" else 24 * 3600)
        else:
            self._done = what == "done" or (what == "seen" and trade.state == "done")
            self._ask(lambda: {"trade": trade.number, "say": what}, "said")
            if what == "seen":
                self.all = [one for one in self.all if one.number != trade.number]
                self.changed.emit()
        self._show()

    def _join(self, trade: Trade) -> None:
        """You're ready. When you're in a server where the other one can come to you, that goes with it."""
        if other := self._with_somebody(trade):
            self.says.emit(f"First finish your trade with {other}", "You can only do one at a time.", False)
            return
        self._joined.add(trade.number)
        playing = self._game.find()
        self._ask(lambda: {"trade": trade.number, "say": "join", "server": servers.here() if playing else ""}, "said")

    def _on_click(self, part: str) -> None:
        if part == "more":
            self.popup.more()
        elif part.startswith("show:"):
            self._chosen = self._listed[int(part.removeprefix("show:"))]
            self._show()
        elif part in ("back", "stay"):
            if part == "back":
                self._open(self._home)
            self._home = ""
            self._show()
        elif self._shown:
            self.say(self._shown, part)

    def _ask(self, letter: Callable[[], dict], then: str) -> None:
        """Tells what is in `then` when Cloudflare did it, or "not_said"."""
        person, self._busy = self._account.person, True

        def go() -> None:
            try:
                cloud.trade(person, letter())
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

    def _follow(self) -> None:
        """Both of you clicked Join, so it's known where to go. That can change, when the other one couldn't get in there."""
        if self._paused:
            return
        for one in self.all:
            trip = self._trip
            if one.state != "meeting" or not one.joined or one.number not in self._joined or (trip and trip.key != one.key):
                continue
            if not trip:
                self._go(one)
            elif one.server and one.server != trip.server:
                if trip.moves < MOVES:
                    self._go(one)
                else:
                    trip.how, trip.why = "failed", (f"{one.name} is in another server now", "Do you want to go there too?")

    def _go(self, trade: Trade, clicked: bool = False) -> None:
        """To the server of this trade. When there is none, or when you couldn't get in there, this finds one that is almost empty.
        The other one looks for one too then, and Cloudflare says which one of them was first."""
        before, person = self._trip if self._trip and self._trip.key == trade.key else None, self._account.person
        lost = before and before.full and before.server == trade.server
        server = trade.server if time.time() - trade.since < OLD and not lost else ""
        again = bool(before and before.how != "looking" and not clicked)
        moves = before.moves if before and not clicked else 0
        trip = self._trip = _Trip(trade.key, server, "opening" if server else "looking", bool(server) and trade.here and not again, again, moves)

        def go() -> None:
            home = servers.here()
            try:
                if not server:
                    picked = servers.quiet()
                    if trip is not self._trip:  # you stopped already
                        return
                    letter = {"trade": trade.number, "say": "meet", "server": picked, "was": trade.server or None}
                    trip.server = str(cloud.trade(person, letter)["server"])
            except servers.NoServer as problem:
                log.info("Roblox didn't give its servers: %s", problem)
                trip.how, trip.why = "failed", ("Roblox didn't give its servers", "Try it again in a minute.")
                self._tell("said")
            except cloud.NoAnswer as problem:
                trip.how, trip.why = "failed", NO.get(problem.why, CLOSED)
                self._no(person, problem)
            else:
                self._tell("meet", trip=trip, home=home, clicked=clicked)

        threading.Thread(target=go, name="trade", daemon=True).start()

    def on_meet(self, trip: _Trip, home: str, clicked: bool = False) -> None:
        """It's known where to go. When you aren't there yet, Roblox has to go there now. `home` is where you are."""
        if trip is not self._trip:
            return
        moved = lambda one: one.number == trip.key[0] and one.server != trip.server
        self.all = [one._replace(server=trip.server, here=False) if moved(one) else one for one in self.all]
        if home == trip.server and not clicked:
            trip.how, trip.stayed = "there", True
            self._show()
            return
        if home != trip.server:
            self._home, self._until = self._home or home, 0.0
        after = trip.since = time.time()
        trip.how, trip.moves = "opening", trip.moves + 1
        self._open(trip.server)
        self._show()

        def go() -> None:
            for seconds in (PATIENCE, LATE):
                at = servers.arrival(after, seconds, lambda: trip is self._trip, servers.FULL if home else servers.STARTS)
                awake = at != "" or servers.awake(after)
                self._tell("arrived", trip=trip, at=at, awake=awake)
                if awake:
                    break

        threading.Thread(target=go, name="trip", daemon=True).start()

    def on_arrived(self, trip: _Trip, at: str | None, awake: bool = True) -> None:
        """Roblox says in its log where you are now. Nothing when you aren't anywhere, and None when it can't be known. Without
        `awake` Roblox didn't even open yet."""
        if trip is not self._trip:
            return
        where = at if at else "nothing" if at == "" else "something unknown"
        log.info("Wanted to go to server %s, and came in %s after %.0f seconds", trip.server, where, time.time() - trip.since)
        trade = next((one for one in self.all if one.key == trip.key), None)
        if at in (None, trip.server):
            trip.how = "there"
            if at:
                self._mention({"trade": trip.key[0], "say": "here", "server": at})
        elif not awake:
            trip.how, trip.why = "failed", ("Roblox didn't open that server", "Maybe it updates itself first.")
        else:
            trip.full = True
            if trade and trip.moves < MOVES:
                self._go(trade)
            else:
                trip.how, trip.why = "failed", ("You couldn't get in that server", "Maybe it's full by now.")
        self._show()

    def _mention(self, letter: dict) -> None:
        """Something that is nice to know for the other one. When it doesn't work, the trade can go on."""
        person = self._account.person

        def go() -> None:
            try:
                cloud.trade(person, letter)
            except cloud.NoAnswer as problem:
                log.info("The other one doesn't know that you're there: %s", problem)

        threading.Thread(target=go, name="trade", daemon=True).start()

    @staticmethod
    def _open(server: str) -> None:
        QDesktopServices.openUrl(QUrl(servers.link(server)))
