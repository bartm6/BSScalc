"""The tab Account in User: your avatar, when you logged in for the first time, and everything that you sold and bought in the Market.

Something more about you is another row on the card, see YourCard.rows().
"""
from __future__ import annotations

import json
import logging
import math
import time
from typing import Callable

from PySide6.QtCore import QPointF, QRectF, QUrl
from PySide6.QtGui import QDesktopServices, QPainter, QPixmap
from PySide6.QtWidgets import QVBoxLayout, QWidget

from . import cloud, files, icons, theme
from .cards import BEHIND, Card, blend, draw_menu, fill_box
from .draw import put_picture, write
from .grid import Grid, Group
from .listings import Row, Rows
from .market import CLOSED, read_offer
from .roblox import Person
from .shelf import Shelf
from .theme import BOX, INK
from .widgets import Panel, wide_of

log = logging.getLogger(__name__)


def _date(at: float, how: str) -> str:
    return time.strftime(how, time.localtime(at)).lstrip("0")


class PastRows(Rows):
    """A trade that is done looks the same as a listing. In place of the buttons it says who it was with, and when."""

    MIXED = True
    HOW = {"seller": ("Sold to ", "#A6F0C6"), "buyer": ("Bought from ", "#A9D6FF")}

    @classmethod
    def buttons(cls, _) -> list[tuple]:
        return []

    @classmethod
    def narrow(cls, _, wide: float) -> float:
        return wide  # that only works for a list with nothing but stickers

    @classmethod
    def _who(cls, row: Row, wide: float) -> QRectF:
        """Where it says who that was."""
        right = cls._right(row, wide)
        return QRectF(right.left(), right.top() + cls._price_high(row) + 5, right.width(), 24)

    @classmethod
    def parts(cls, row: Row, wide: float, high: float) -> list[tuple[str, QRectF]]:
        return [("profile", cls._who(row, wide))]

    @classmethod
    def _least(cls, _) -> bool:
        return False  # it's what they really gave

    @classmethod
    def _draw_right(cls, p: QPainter, row: Row, right: QRectF, over: str) -> None:
        y, (how, colour), name = cls._draw_price(p, row, right) + 17, cls.HOW[row.trade], row.offer.name
        size = 17.5 * min(1, right.width() / wide_of(how + name, 17.5))
        light = dict(side="left", edge=theme.INK, thick=3)
        write(p, how, right.left() + 1, y, size, colour, **light)
        write(p, name, right.left() + 1 + wide_of(how, size), y, size, "#FFF3B0" if over else "white", **light)
        write(p, row.ago, right.left() + 1, y + 20, 13.5, "#E3E9ED", side="left", room=right.width())


def read_past(said: dict) -> Row | None:
    """What Cloudflare says about a trade that is done, or None when this version of the app doesn't know something in it."""
    offer = read_offer({**said, "seller": said.get("other")})
    return offer and Row(offer, _date(said["at"], "%d %b %Y, %H:%M"), trade=said["me"])


class YourCard(Card):
    """Who you are."""

    WIDE, TOP, VIEW, LINE = 461, 92, 380, 42  # how wide it is, where the box starts, how high the picture is, and a row below it

    def rows(self) -> list[tuple[str, str]]:
        """What it says below your avatar."""
        return [("Username", f"@{self.values['Username']}"), ("First login", self.values["Since"])]

    def room(self, most: float = math.inf) -> tuple[float, float]:
        return self.WIDE, self.TOP + 13 + self.VIEW + 13 + self.LINE * len(self.rows()) + 5 + 20

    def draw(self, p: QPainter) -> None:
        wide, high = self.room()
        draw_menu(p, wide, high, self.values["Name"], wide / 2, wide - 40)
        fill_box(p, QRectF(20, self.TOP, wide - 40, high - self.TOP - 20), BOX, 18)
        view = QRectF(33, self.TOP + 13, wide - 66, self.VIEW)
        fill_box(p, view, blend(view, *BEHIND, down=True), 10)
        self._draw_avatar(p, view)
        for i, (name, value) in enumerate(self.rows()):
            row = QRectF(view.left(), view.bottom() + 13 + self.LINE * i, view.width(), self.LINE - 8)
            fill_box(p, row, "#B4C5D0", 6)
            write(p, f"{name}:", row.left() + 10, row.center().y(), 21.5, INK, side="left")
            write(p, value, row.right() - 10, row.center().y(), 21.5, INK, side="right", room=row.width() - 34 - wide_of(f"{name}:", 21.5))

    def _draw_avatar(self, p: QPainter, view: QRectF) -> None:
        """Without the whole one it's only your head, and without that a little person."""
        for name, part in (("Avatar", 0.98), ("Head", 0.6)):
            found = self.values[name]
            if not found.isNull():
                put_picture(p, found, view.center(), view.height() * part)
                return
        size = view.height() * 0.4
        icons.paint(p, "person", QRectF(view.center() - QPointF(size, size) / 2, view.center() + QPointF(size, size) / 2), BOX, 2)


class _Inside(QWidget):
    """At the left your card, and next to that your trades. Without a card those have all the room."""

    def __init__(self) -> None:
        super().__init__()
        self.card, self.grid = YourCard(self), Grid(PastRows, choosing=True)
        self.grid.setParent(self)

    def put(self, about: dict) -> None:
        self.card.put(about)
        self.resizeEvent(None)
        self.card.setVisible(bool(about))

    def resizeEvent(self, _) -> None:
        left = 0
        if self.card.values:
            wide, high = self.card.room()
            self.card.fit(min(Shelf.CARD / wide, (self.height() - 1) / high), 0, 0)  # as wide as every other card
            left = self.card.width() + Shelf.ROOM
        self.grid.setGeometry(left, 0, self.width() - left, self.height())


class Profile(QWidget):
    """What is in it stays on this computer. So it's there at once, and it only has to get the trades that you did after that. Your line
    says how many trades you did (line.py), so it knows whether there are any."""

    LOOKING, NOTHING, NOBODY = "Looking for your trades\u2026", "You didn't trade anything yet.", "Log in to see your account here."
    MOST = 200  # trades, the newest ones. Cloudflare doesn't give more of them either

    def __init__(self, fill: str, tell: Callable[..., None]) -> None:
        super().__init__()
        self._tell = tell
        self._person: Person | None = None
        self._since = 0  # when you logged in for the first time, as soon as Cloudflare said that
        self._done = -1  # how many trades you did, as soon as it's known
        self._past: list[dict] = []  # the newest of those as Cloudflare gave them, the last one first
        self._right = False  # whether all of that is still right, since this program started
        self._asking = False
        self._words = self.LOOKING  # what it says without any trade
        self._shown: list[object] = [None, None]  # what is on your card, and what is next to it
        self._inside = _Inside()
        self.card, self.grid = self._inside.card, self._inside.grid
        self.grid.pressed.connect(lambda row, _: QDesktopServices.openUrl(QUrl(f"https://www.roblox.com/users/{row.offer.seller}/profile")))
        self.panel = Panel(self._inside, 14, fill, theme.INSIDE)
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.addWidget(self.panel)
        self._fill()

    def put(self, person: Person | None) -> None:
        """Who is logged in now. That can also be the same person with another picture."""
        if (person and person.key) != (self._person and self._person.key):
            self._since, self._done, self._past, self._words = 0, -1, [], self.LOOKING
            self._right = self._asking = False
            if person:
                self._load(person)
            else:
                self._save()  # what you did is nobody else's business
        self._person = person
        self._fill()
        self._be_sure()

    def showEvent(self, _) -> None:
        self._be_sure()

    def _be_sure(self) -> None:
        """Without a line nobody said yet whether this is still right. So when you see it, it asks that once."""
        if self._person and self.isVisible() and not self._right and not self._asking:
            self._ask()

    def prepare(self) -> None:
        """Before you open it. Everything is in its place already, and the grid draws the first trades when there is nothing else to do."""

    def on_opened(self, done: int) -> None:
        """Your line is there, and this is how many trades you did."""
        if done == self._done:
            self._right = True
        elif not self._asking:
            self._ask()

    def on_past(self, trades: list[dict]) -> None:
        """You did these just now. Before it knows the others, those come together with them."""
        if self._done >= 0:
            self._keep(self._since, self._done + len({one["id"] for one in trades} - {one["id"] for one in self._past}), trades)

    def _ask(self, whole: bool = False) -> None:
        self._asking = True
        after = self._past[0]["at"] if self._past and not whole else 0
        cloud.account(self._person, self._tell, after)

    def on_account(self, person: Person, since: int, done: int, trades: list[dict], whole: bool) -> None:
        """What Cloudflare said: everything, or only what is new. By now somebody else can be logged in."""
        if not self._person or person.key != self._person.key:
            return
        self._asking, self._right, self._words = False, True, self.NOTHING
        if whole:
            self._past = []
        self._keep(since, done, trades)
        if not whole and len(self._past) != min(done, self.MOST):  # something that was here isn't there anymore
            self._ask(whole=True)

    def _keep(self, since: int, done: int, trades: list[dict]) -> None:
        """Puts these on top of the ones that are here."""
        all_ = {one["id"]: one for one in (*self._past, *trades)}
        past = sorted(all_.values(), key=lambda one: (one["at"], one["id"]), reverse=True)[: self.MOST]
        self._since, self._done, self._past = since, done, past
        self._save()
        self._fill()

    def on_no_account(self, person: Person) -> None:
        """It can't be reached now. What was there stays, and the next time that you open it, it asks it again."""
        if self._person and person.key == self._person.key:
            self._words, self._right, self._asking = CLOSED, False, False
            self._fill()

    # ---------------------------------------------------------- on this computer

    def _load(self, person: Person) -> None:
        try:
            found = json.loads(files.saved("trades") or "{}")
            if found.get("person") == person.number:
                past = [{**one, "id": int(one["id"]), "at": float(one["at"])} for one in found["trades"]]
                self._since, self._done, self._past, self._words = int(found["since"]), int(found["done"]), past, self.NOTHING
        except (ValueError, LookupError, TypeError, AttributeError):
            log.exception("Your trades couldn't be read")

    def _save(self) -> None:
        about = {"person": self._person.number, "since": self._since, "done": self._done, "trades": self._past} if self._since and self._person else {}
        try:
            files.save("trades", json.dumps(about, ensure_ascii=False))
        except OSError:
            log.exception("Your trades couldn't be saved")

    # ---------------------------------------------------------- what you see

    def _fill(self) -> None:
        """Only what is different since the last time is drawn again."""
        person = self._person
        about = person and (*person._replace(key=""), self._since)
        if about != self._shown[0] or not self._shown[1]:
            self._inside.put(self._about(person) if person else {})
        past = self._past if person else []
        trades = past, self.NOBODY if not person else self._words if not past else ""
        if trades != self._shown[1]:
            bar = self.grid.verticalScrollBar()
            far = bar.value()
            rows = [one for said in past if (one := read_past(said))]
            self.grid.put([Group(rows, "Trade history")] if person else [], self._words if person else self.NOBODY)
            self.grid.forget()
            bar.setValue(far)
        self._shown = [about, trades]

    def _about(self, person: Person) -> dict:
        head, avatar = QPixmap(), QPixmap()
        head.loadFromData(person.picture)
        avatar.loadFromData(person.avatar)
        since = _date(self._since, "%d %B %Y") if self._since else "\u2026"
        return {"Name": person.name, "Username": person.username, "Since": since, "Head": head, "Avatar": avatar}
