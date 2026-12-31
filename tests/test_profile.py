"""User > Account: your avatar, when you logged in for the first time, and what you sold and bought."""
import time

import pytest
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QPixmap
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from test_account import head

from hivehub import cards, cloud, listings, market, profile, roblox

ME = roblox.Person("4815", "Zoë", "zoe_bees", head("#C81E1E"), "my key", head("#1E1EC8"))
BOB = roblox.Person("99", "Bob", "bob", b"", "his key")
SCARF = {"Potential": "4/5", "Modifiers": ["+29% Convert Amount", "+26% Energy"], "Waxes": 1, "WaxKinds": ["Soft Wax"]}
NOON = time.mktime((2026, 12, 9, 12, 5, 0, 0, 0, -1))


def past(number, me, item, about=None, amount=1, signs=5, wants=(), other=99, name="Bob", username="bob_the_bee"):
    """What Cloudflare says about a trade that is done."""
    price = dict(amount=amount, signs=signs, wants=[list(one) for one in wants])
    return dict(id=number, me=me, at=NOON - number * 60, other=other, name=name, username=username, item=item, about=about, **price)


TRADES = [past(1, "seller", "Moai", amount=3), past(2, "buyer", "Warm Scarf", SCARF, wants=[("Kazoo", 1, {"Potential": "3/5"})], other=7, name="Eve")]


@pytest.fixture
def asked(monkeypatch):
    """Every time that it looks in your account, with whose that is."""
    who = []
    monkeypatch.setattr(cloud, "account", lambda person, tell: who.append(person.name))
    return who


def show(window):
    window.tabs.go(4)
    window.user.tabs.go(2)
    QApplication.processEvents()


def words_on(page) -> list[str]:
    """Everything that is written on it."""
    words = []
    with pytest.MonkeyPatch.context() as patch:
        for place in (cards, listings, market, profile):
            patch.setattr(place, "write", lambda p, text, *_, **__: words.append(text))
        patch.setattr(listings.Pictures, "draw", lambda *_: None)
        page.grid._drawn.clear()
        page.grab()
    return words


def test_who_you_are(window, asked):
    page = window.profile
    show(window)
    assert asked == [] and page.grid.words == "Log in to see your account here." and not page.card.isVisible() and page.grid.bars == []
    window.account.put(ME)
    assert asked == ["Zoë"] and page.card.isVisible() and page.grid.words == "Looking for your trades\u2026"
    window._tell("account", person=ME, since=int(NOON), trades=[])
    QApplication.processEvents()
    assert page.card.values["Since"] == "9 December 2026" and page.grid.words == "You didn't trade anything yet."
    assert {"Zoë", "@zoe_bees", "First login:", "9 December 2026"} <= set(words_on(page))
    window.account.put(None)
    assert not page.card.isVisible() and page.grid.words == "Log in to see your account here." and page.grid.items == []


def test_your_avatar(window, asked):
    """All of it. Without that it's only your head, and without that a little person."""
    show(window)
    middle = lambda: (window.profile.card.grab().toImage(), window.profile.card)
    seen = []
    for person in (ME, ME._replace(avatar=b""), ME._replace(avatar=b"broken", picture=b"")):
        window.account.put(person)
        image, card = middle()
        seen.append(image.pixelColor(round(image.width() / 2), round((card.TOP + 13 + card.VIEW / 2) * card._k * image.width() / card.width())).name())
    assert seen[:2] == ["#1e1ec8", "#c81e1e"] and seen[2] not in seen[:2]


def test_your_trades(window, asked, monkeypatch):
    opened = []
    monkeypatch.setattr(profile.QDesktopServices, "openUrl", lambda page: opened.append(page.toString()))
    window.account.put(ME)
    show(window)
    page = window.profile
    strange = past(3, "seller", "Something of a later version")
    page.on_account(ME, int(NOON), [*TRADES, strange])
    QApplication.processEvents()
    assert [(row.offer.item, row.trade, row.ago) for row in page.grid.items] == [("Moai", "seller", "9 Dec 2026, 12:04"), ("Warm Scarf", "buyer", "9 Dec 2026, 12:03")]
    assert [group.name for _, group in page.grid.bars] == ["Trade history"]
    words = words_on(page)
    for text in ("Sold to ", "Bob", "x3", "5 Star Signs", "Bought from ", "Eve", "Kazoo", "+29% Convert Amount", "9 Dec 2026, 12:03"):
        assert text in words, text
    assert "+" not in words  # it's not at least 3 stars, but exactly 3
    lefts = set()
    for number, player in ((0, 99), (1, 7)):
        place, row = page.grid.places[number], page.grid.items[number]
        (part, where), = page.grid.cards.parts(row, place.width(), place.height())
        assert part == "profile" and place.translated(-place.topLeft()).contains(where)
        lefts.add(where.left())
        spot = place.topLeft() + where.topLeft() + QPointF(20, 8)
        QTest.mouseClick(page.grid.viewport(), Qt.MouseButton.LeftButton, pos=spot.toPoint())
        assert opened[-1] == f"https://www.roblox.com/users/{player}/profile" and len(opened) == number + 1
    assert len(lefts) == 1  # the prices are below each other


def test_when_it_looks(window, asked, monkeypatch):
    """When you open it, but not over and over. And when one of your trades is over."""
    now = [1000.0]
    monkeypatch.setattr(profile.time, "monotonic", lambda: now[0])
    window.account.put(ME)
    assert asked == []  # nobody sees it yet
    show(window)
    page = window.profile
    page.on_account(ME, int(NOON), TRADES)
    window.user.tabs.go(0)
    show(window)
    assert len(asked) == 1
    now[0] += 9
    window.user.tabs.go(0)
    show(window)
    window.account.put(ME._replace(picture=b"another one"))
    assert len(asked) == 2 and len(page.grid.items) == 2
    window.shop.over.emit()
    assert len(asked) == 3
    window.tabs.go(0)
    window.shop.over.emit()
    assert len(asked) == 3
    show(window)
    assert len(asked) == 4


def test_it_can_not_be_reached(window, asked):
    window.account.put(ME)
    show(window)
    page = window.profile
    window._tell("no_account", person=ME)
    QApplication.processEvents()
    assert page.grid.words == market.CLOSED and page.card.values["Since"] == "\u2026"
    window.user.tabs.go(0)
    show(window)
    assert len(asked) == 2  # right away
    page.on_account(ME, int(NOON), TRADES)
    page.on_no_account(ME)
    assert len(page.grid.items) == 2 and page.card.values["Since"] == "9 December 2026"  # what was there stays


def test_somebody_else_logs_in(window, asked):
    window.account.put(ME)
    show(window)
    page = window.profile
    page.on_account(ME, int(NOON), TRADES)
    window.account.put(BOB)
    assert asked == ["Zoë", "Bob"] and page.grid.items == [] and page.card.values["Name"] == "Bob" and page.card.values["Since"] == "\u2026"
    page.on_account(ME, int(NOON), TRADES)  # too late
    page.on_no_account(ME)
    assert page.grid.items == [] and page.grid.words == page.LOOKING
    window.account.put(None)
    page.on_account(BOB, int(NOON), TRADES)
    assert page.grid.items == [] and not page.card.isVisible()


@pytest.mark.parametrize("wide, high", [(940, 600), (1360, 1040), (2560, 1392)])
def test_everything_fits(window, asked, wide, high):
    window.resize(wide, high)
    window.account.put(ME._replace(name="W" * 20, username="w" * 20))
    show(window)
    page, long = window.profile, {"name": "W" * 20, "username": "w" * 20}
    page.on_account(ME, int(NOON), [one | long for one in TRADES])
    QApplication.processEvents()
    inside, card, grid = page._inside, page.card, page.grid
    assert card.x() == card.y() == 0 and card.geometry().bottom() < inside.height()  # who you are is at the left
    assert card.geometry().right() < grid.x() and grid.geometry().right() == inside.rect().right() and grid.width() > card.width()
    assert isinstance(page.grab(), QPixmap)
    window.account.put(None)
    assert grid.geometry() == inside.rect()
