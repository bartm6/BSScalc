"""User > Account: your avatar, when you logged in for the first time, and what you sold and bought."""
import time

import pytest
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QPixmap
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from test_account import head
from waiting import until

from hivehub import cards, cloud, files, listings, market, profile, roblox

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
    """Every time that it looks in your account: whose that is, and from when it wants to know it."""
    who = []
    monkeypatch.setattr(cloud, "account", lambda person, tell, after=0: who.append((person.name, after)))
    return who


@pytest.fixture
def drawn(window, monkeypatch):
    """Every time that it puts something else on the page."""
    what = []
    for place, name in ((window.profile.card, "card"), (window.profile.grid, "trades")):
        monkeypatch.setattr(place, "put", lambda *more, put=place.put, name=name: (what.append(name), put(*more)))
    return what


def answer(window, person=ME, done=0, trades=(), whole=True):
    window._tell("account", person=person, since=int(NOON), done=done, trades=list(trades), whole=whole)
    QApplication.processEvents()


def items(page) -> list[str]:
    return [row.offer.item for row in page.grid.items]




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
    assert asked == [("Zoë", 0)] and page.card.isVisible() and page.grid.words == "Looking for your trades\u2026"
    answer(window)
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
    answer(window, done=3, trades=[*TRADES, strange])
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


def test_it_only_asks_what_is_new(window, asked, drawn):
    """What is here already stays. Your line says how many trades you did, and only when that is another number it asks for the new ones."""
    window.account.put(ME)
    page = window.profile
    assert asked == []  # nobody sees it yet, and there is no line
    for _ in range(2):  # the second time it asks that already
        window._tell("opened", person=ME, done=42, collected=0)
    assert asked == [("Zoë", 0)]
    answer(window, done=42, trades=[*TRADES, *(past(number, "seller", "Moai") for number in range(10, 50))])
    show(window)
    page.grid.verticalScrollBar().setValue(300)
    drawn.clear()
    for _ in range(3):
        window.user.tabs.go(0)
        show(window)
    window._tell("opened", person=ME, done=42, collected=0)  # there was no internet for a moment
    window.account.put(ME)
    assert len(asked) == 1 and drawn == []

    window.account.put(ME._replace(picture=b"another one"))
    assert len(asked) == 1 and drawn == ["card"]
    window._tell("opened", person=ME, done=44, collected=0)
    assert asked[1:] == [("Zoë", TRADES[0]["at"])]
    three, four = past(3, "buyer", "Saturn") | {"at": NOON + 60}, past(4, "seller", "Red X") | {"at": NOON + 30}
    answer(window, done=44, trades=[three, four, TRADES[0]], whole=False)  # the last second of before comes again
    assert items(page)[:5] == ["Saturn", "Red X", "Moai", "Warm Scarf", "Moai"] and len(page.grid.items) == 44
    assert drawn == ["card", "trades"] and page.grid.verticalScrollBar().value() == 300


def test_a_trade_that_is_done_now(window, asked):
    """That comes over your line too."""
    page, mitten = window.profile, past(3, "seller", "Single Mitten", SCARF) | {"at": NOON + 60}
    window.account.put(ME)
    window._tell("past", person=ME, trades=[mitten])  # before it knows the others, that doesn't say anything
    assert page.grid.items == []
    window._tell("opened", person=ME, done=2, collected=0)
    answer(window, done=2, trades=TRADES)
    for _ in range(2):
        window._tell("past", person=ME, trades=[mitten])
        assert items(page) == ["Single Mitten", "Moai", "Warm Scarf"]
    window._tell("past", person=BOB, trades=[past(9, "seller", "Moai")])
    window._tell("opened", person=ME, done=3, collected=0)
    show(window)
    assert len(asked) == 1 and len(page.grid.items) == 3


def test_the_next_time_it_is_there_at_once(make_window, asked):
    def start(person=ME):
        window = make_window()
        window.account.put(person)
        return window, window.profile

    window, page = start()
    window._tell("opened", person=ME, done=2, collected=0)
    answer(window, done=2, trades=TRADES)
    again, page = start()
    assert items(page) == ["Moai", "Warm Scarf"] and page.card.values["Since"] == "9 December 2026"
    again._prepare()
    until(lambda: {row for row, _ in (key for key in page.grid._drawn if isinstance(key, tuple))} == set(page.grid.items))  # also before you open it
    again._tell("opened", person=ME, done=2, collected=0)
    show(again)
    assert len(asked) == 1

    # Without a line nobody said whether that is still right. So when you open it, it asks that once.
    other, page = start()
    for _ in range(2):
        show(other)
        other.user.tabs.go(0)
    assert asked[1:] == [("Zoë", TRADES[0]["at"])] and items(page) == ["Moai", "Warm Scarf"]
    answer(other, done=2, trades=TRADES[:1], whole=False)
    show(other)
    assert len(asked) == 2

    # Somebody else doesn't see it, and who logs out takes it along
    other, page = start(BOB)
    assert page.grid.items == [] and page.grid.words == page.LOOKING
    other, page = start()
    assert len(page.grid.items) == 2
    other.account.put(None)
    other, page = start()
    assert page.grid.items == [] and files.saved("trades") == "{}"


@pytest.mark.parametrize("text", ["", "{", "[]", "5", '{"person": "4815"}', '{"person": "4815", "since": 5, "done": 1, "trades": [3]}', '{"person": "4815", "since": 5, "done": 1, "trades": [{"id": 5}]}'])
def test_a_file_that_can_not_be_read(window, asked, text):
    files.save("trades", text)
    window.account.put(ME)
    assert window.profile.grid.items == [] and window.profile.grid.words == window.profile.LOOKING
    window._tell("opened", person=ME, done=0, collected=0)
    assert asked == [("Zoë", 0)]


def test_something_is_not_there_anymore(window, asked):
    """Then it gets everything again."""
    page = window.profile
    window.account.put(ME)
    window._tell("opened", person=ME, done=2, collected=0)
    answer(window, done=2, trades=TRADES)
    window._tell("opened", person=ME, done=1, collected=0)
    answer(window, done=1, trades=[], whole=False)
    assert asked == [("Zoë", 0), ("Zoë", TRADES[0]["at"]), ("Zoë", 0)] and len(page.grid.items) == 2
    answer(window, done=1, trades=TRADES[1:])
    assert items(page) == ["Warm Scarf"] and len(asked) == 3


def test_only_the_newest_ones(window, asked):
    many = [past(number, "seller", "Moai") for number in range(1, 251)]  # the first one is the newest
    page = window.profile
    window.account.put(ME)
    window._tell("opened", person=ME, done=250, collected=0)
    answer(window, done=250, trades=many[:200])
    new = past(500, "buyer", "Saturn") | {"at": NOON + 60}
    window._tell("opened", person=ME, done=251, collected=0)
    answer(window, done=251, trades=[new, many[0]], whole=False)
    assert len(asked) == 2 and len(page.grid.items) == 200 and items(page)[:2] == ["Saturn", "Moai"] and page._past[-1]["id"] == 199


def test_it_can_not_be_reached(window, asked, drawn):
    window.account.put(ME)
    show(window)
    page = window.profile
    window._tell("no_account", person=ME)
    QApplication.processEvents()
    assert page.grid.words == market.CLOSED and page.card.values["Since"] == "\u2026"
    window.user.tabs.go(0)
    show(window)
    assert len(asked) == 2  # right away
    answer(window, done=2, trades=TRADES)
    window._tell("opened", person=ME, done=3, collected=0)
    drawn.clear()
    page.on_no_account(ME)
    assert len(page.grid.items) == 2 and page.card.values["Since"] == "9 December 2026" and drawn == []  # what was there stays
    window.user.tabs.go(0)
    show(window)
    assert len(asked) == 4


def test_somebody_else_logs_in(window, asked):
    window.account.put(ME)
    show(window)
    page = window.profile
    answer(window, done=2, trades=TRADES)
    window.account.put(BOB)
    assert asked == [("Zoë", 0), ("Bob", 0)] and page.grid.items == [] and page.card.values["Name"] == "Bob" and page.card.values["Since"] == "\u2026"
    answer(window, done=2, trades=TRADES)  # too late
    page.on_no_account(ME)
    assert page.grid.items == [] and page.grid.words == page.LOOKING
    window.account.put(None)
    answer(window, BOB, done=2, trades=TRADES)
    assert page.grid.items == [] and not page.card.isVisible()


@pytest.mark.parametrize("wide, high", [(940, 600), (1360, 1040), (2560, 1392)])
def test_everything_fits(window, asked, wide, high):
    window.resize(wide, high)
    window.account.put(ME._replace(name="W" * 20, username="w" * 20))
    show(window)
    page, long = window.profile, {"name": "W" * 20, "username": "w" * 20}
    answer(window, done=2, trades=[one | long for one in TRADES])
    inside, card, grid = page._inside, page.card, page.grid
    assert card.x() == card.y() == 0 and card.geometry().bottom() < inside.height()  # who you are is at the left
    assert card.geometry().right() < grid.x() and grid.geometry().right() == inside.rect().right() and grid.width() > card.width()
    assert isinstance(page.grab(), QPixmap)
    window.account.put(None)
    assert grid.geometry() == inside.rect()
