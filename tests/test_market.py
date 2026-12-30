"""The Market: what everybody sells, and what you sell yourself. With a pretend Cloudflare that does the same as worker/market.js."""
import json
import threading
import urllib.parse

import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from test_cloud import ME, RAGE, SPICY, Cloudflare, collect, computer, log_in, there, until  # noqa: F401

from hivehub import cards, cloud, market, shop, stickers

LOOK, SELL, TAKE_OUT = cloud.look, cloud.sell, cloud.take_out  # the real ones, because the windows of the other tests don't have those
SCARF = {
    "Column": 4, "Row": 7, "Bee": "Rad", "Level": 15, "Beequip": "Warm Scarf", "Potential": "1/5", "Modifiers": ["+29% Convert Amount (28+1)", "+26% Energy"],
    "Waxes": 1, "WaxKinds": ["Soft Wax"],
}  # fmt: skip
ON_SCARF = {name: SCARF[name] for name in ("Potential", "Modifiers", "Waxes", "WaxKinds")}
MANY = {"Book": {"Moai": 3, "Red X": 1, "Saturn": 2}, "Stack": {}}


def offer(number, item, signs=1, wants=(), seller="99", name="Bob", amount=1, about=None, age=60):
    return dict(id=number, item=item, about=about, amount=amount, signs=signs, wants=[list(one) for one in wants], age=age, seller=int(seller), name=name, username=name.lower())


OFFERS = [
    offer(1, "Moai", 5), offer(2, "Moai", 2, name="Zoë"), offer(3, "Brown Cub Skin", 0, [("Kazoo", 2), ("Red X", 1)]), offer(4, "Offline Voucher", 1, amount=3),
    offer(5, "Warm Scarf", 9, about=ON_SCARF), offer(6, "Kazoo", 3, about={"Potential": "5/5", "Modifiers": ["+Ability: Melody"]}, name="Honey King"),
]  # fmt: skip


class Practice(Cloudflare):
    def __init__(self) -> None:
        super().__init__()
        self.version, self.offers, self.letters, self.no = 1, [], [], None

    def answer(self, way, path, key, letter):
        asked = urllib.parse.urlsplit(path)
        if asked.path != "/market" or self.odd:
            return super().answer(way, path, key, letter)
        self.asked.append(f"{way} {path}")
        self.wait.wait(10)
        about = dict(urllib.parse.parse_qsl(asked.query))
        if way == "GET":
            new = int(about["version"]) != self.version
            return 200, json.dumps({"version": self.version} | ({"offers": self.offers} if new else {})).encode()
        person = self.keys.get(key)
        if not person:
            return 401, b'{"error": "log in again"}'
        if self.no:
            return self.no[0], json.dumps({"error": self.no[1]}).encode()
        self.version += 1
        if way == "DELETE":
            self.offers = [one for one in self.offers if one["id"] != int(about["id"]) or str(one["seller"]) != person]
            return 200, b"{}"
        self.letters.append(letter)
        assert set(letter) == {"item", "bee", "amount", "signs", "wants", "instead"}
        number = letter["instead"] or 100 + len(self.letters)
        on_it = ON_SCARF if letter["bee"] == [4, 7] else None
        self.offers = [one for one in self.offers if one["id"] != number]
        self.offers.insert(0, offer(number, letter["item"], letter["signs"], letter["wants"], person, "Zoë", letter["amount"], on_it, 0))
        return 200, json.dumps({"id": number}).encode()


@pytest.fixture
def cloudflare(monkeypatch):
    """The one that the fixture `there` makes."""
    here = Practice()
    monkeypatch.setattr("test_cloud.Cloudflare", lambda: here)
    return here


@pytest.fixture
def turn_on(cloudflare, computer, monkeypatch):  # noqa: F811
    for name, real in (("look", LOOK), ("sell", SELL), ("take_out", TAKE_OUT)):
        monkeypatch.setattr(cloud, name, real)

    def go():
        window = computer()
        window.resize(1360, 1000)
        QApplication.processEvents()
        return window

    return go


def settle():
    until(lambda: not any(one.name in ("account", "log out", "market") for one in threading.enumerate()))
    QApplication.processEvents()
    until(lambda: not any(one.name in ("account", "log out", "market") for one in threading.enumerate()))  # it can ask something again
    QApplication.processEvents()


def show(window, tab, inside=0):
    window.tabs.go(tab)
    (window.shop.section if tab == 3 else window.user).tabs.go(inside)
    settle()
    return (window.shop.pages if tab == 3 else (window.your_beequips, window.your_stickers))[inside]


def names(page):
    return [one.item for one in page.grid.items]


def click(card, part):
    """On this part of a card."""
    card.grab()
    where = next(shape for name, shape in reversed(card._spots) if name == part).boundingRect().center()
    QTest.mouseClick(card, Qt.MouseButton.LeftButton, pos=where.toPoint())
    settle()


def pick(grid, name):
    """Click a small picture."""
    number = next(i for i, one in enumerate(grid.items) if name in (getattr(one, "item", ""), one.name if hasattr(one, "name") else one.sticker.name))
    grid.verticalScrollBar().setValue(round(grid.places[number].top()) - 50)
    place = grid.places[number].translated(0, -grid.verticalScrollBar().value())
    QTest.mouseClick(grid.viewport(), Qt.MouseButton.LeftButton, pos=place.center().toPoint())
    QApplication.processEvents()


def written_on(card):
    words = []
    with pytest.MonkeyPatch.context() as patch:
        for place in (cards, stickers, market):
            patch.setattr(place, "write", lambda p, text, *_, **__: words.append(text))
        card.grab()
    return words


def said(window):
    return window.notice.lines


# ---------------------------------------------------------- what everybody sells


def test_what_is_for_sale(cloudflare, turn_on):
    window = turn_on()
    assert cloudflare.asked == []  # only when you want to see it
    cloudflare.offers = OFFERS
    page = show(window, 3)
    assert cloudflare.asked == ["GET /market?version=0"]
    assert names(page) == ["Brown Cub Skin", "Offline Voucher", "Moai", "Moai"] and [one.signs for one in page.grid.items[2:]] == [2, 5]  # the cheapest first
    assert [group.name for _, group in page.grid.bars] == ["Cub Skins", "Vouchers", "Stickers"]
    page = show(window, 3, 1)
    assert names(page) == ["Kazoo", "Warm Scarf"] and [group.name for _, group in page.grid.bars] == ["Non-event", "Beesmas"]
    page = show(window, 3, 2)
    assert names(page) == [] and page.grid.words == "Log in to sell your stickers and beequips."
    window.grab()


def test_search_in_it(cloudflare, turn_on):
    cloudflare.offers = OFFERS
    window = turn_on()
    page = show(window, 3)

    def search(words):
        page.search.entry.setText(words)
        return [one.number for one in page.grid.items]

    assert search("moai") == [2, 1] and search("moai zoë") == [2] and search("KAZOO") == [3]  # who wants one
    assert search("bob") == [3, 4, 1] and search("offline star sign") == [4] and search("cub skin") == [3]
    assert search("nothing like this") == [] and page.grid.words == "Nothing found for \u201cnothing like this\u201d."
    page = show(window, 3, 1)
    assert search("honey king melody") == [6] and search("rad") == [5]


def test_the_cards(cloudflare, turn_on, monkeypatch):
    cloudflare.offers = OFFERS
    window = turn_on()
    page = show(window, 3)
    page.open(page.grid.items[0])
    words = written_on(page.card)
    assert {"Brown Cub Skin", "For sale: 1", "Price:", "2x Kazoo", "Red X", "Sold by:", "Bob", "1 minute ago", "Buy", "Roblox profile"} < set(words)
    assert "Where it's from:" not in words
    page.open(page.grid.items[1])
    assert {"Offline Voucher", "For sale: 3", "Price for these 3:", "1 Star Sign"} < set(written_on(page.card))
    page = show(window, 3, 1)
    page.open(page.grid.items[1])
    words = written_on(page.card)
    assert {"Warm Scarf", "Only For:", "+29% Convert Amount (28+1)", "Waxes Used: 1", "9 Star Signs", "Bob"} < set(words) and "Worn by:" not in words
    opened = []
    monkeypatch.setattr(shop, "QDesktopServices", type("Browser", (), {"openUrl": staticmethod(lambda page: opened.append(page.toString()))}))
    click(page.card, "profile")
    assert opened == ["https://www.roblox.com/users/99/profile"]


def test_every_price_and_size(cloudflare, turn_on):
    wants = [("Kazoo", 99), ("Brown Cub Skin", 1), ("x2 Convert Speed Voucher", 99), ("Peppermint Antennas", 99)]
    everything = {"Potential": "5/5", "Modifiers": ["+9 Gather Amount", "+25 Convert Amount", "+37% Red Bomb Pollen", "+7% Mark Duration", "+Ability: Festive Mark"], "Waxes": 5, "WaxKinds": ["Hard Wax"] * 5}
    cloudflare.offers = [offer(i, item, signs, wants[:many], name="A very long name that somebody has", amount=999, about=about) for i, (item, signs, many, about) in enumerate((
        ("Moai", 9999, 4, None), ("x2 Convert Speed Voucher", 0, 1, None), ("Festive Wreath", 9999, 4, everything), ("Moai", 0, 4, None), ("Moai", 1, 0, None),
    ))]  # fmt: skip
    window = turn_on()
    for wide, high in ((940, 600), (1360, 1040), (2400, 900)):
        window.resize(wide, high)
        for inside in (0, 1):
            page = show(window, 3, inside)
            for one in page.grid.items:
                page.open(one)
                assert page.shelf.rect().contains(page.card.geometry()), one
            window.grab()


def test_something_from_a_newer_version(cloudflare, turn_on):
    """Of a sticker that this version doesn't know, nobody can see what it is."""
    cloudflare.offers = [offer(1, "New Sticker"), offer(2, "Moai", 0, [("New Sticker", 1)]), {"id": 3}, {"id": 4, "item": "Moai", "wants": 5}, offer(5, "Moai")]
    window = turn_on()
    assert [one.number for one in show(window, 3).grid.items] == [5]


def test_the_market_is_closed(cloudflare, turn_on, monkeypatch):
    window = turn_on()
    cloudflare.odd = 503, b"no"
    page = show(window, 3)
    assert page.grid.words == "The Market can't be reached now."
    cloudflare.odd = None
    window.shop.look()
    settle()
    assert page.grid.words == "Nobody sells a sticker now."
    cloudflare.offers, cloudflare.version = OFFERS, 5
    window.shop.look()
    settle()
    assert len(page.grid.items) == 4
    for odd in ((500, b""), (200, b"[]"), (200, b'{"version": "x"}'), (200, b'{"version": 9, "offers": [1]}'), (200, b"{}")):
        cloudflare.odd = odd
        window.shop.look()
        settle()
        assert len(page.grid.items) == 4, "what was there stays"


def test_it_does_not_keep_old_pictures(cloudflare, turn_on):
    """The Market changes all the time, and HiveHub can be open for days."""
    window = turn_on()
    page = show(window, 3)
    for version in range(2, 8):
        cloudflare.offers, cloudflare.version = [offer(version * 100 + i, "Moai", i) for i in range(1, 400)], version
        window.shop.look()
        settle()
        for _ in range(400):
            QApplication.processEvents()
        assert 100 < len(page.grid._drawn) <= page.grid.AHEAD + 30
    page.grid.verticalScrollBar().setValue(10**6)
    window.grab()
    assert (page.grid.items[-1], False) in page.grid._drawn


def test_it_looks_again(cloudflare, turn_on, monkeypatch):
    cloudflare.offers = OFFERS * 1
    cloudflare.offers += [offer(100 + i, "Moai", i) for i in range(1, 200)]
    window = turn_on()
    page, bar = show(window, 3), window.shop.pages[0].grid.verticalScrollBar()
    page.open(page.grid.items[1])
    bar.setValue(700)
    show(window, 4), show(window, 3)
    assert len(cloudflare.asked) == 1, "not every time that you open a tab"
    cloudflare.offers, cloudflare.version = [offer(500, "Moai", 1), *cloudflare.offers], 2
    window.shop._again.timeout.emit()  # after a minute
    settle()
    assert cloudflare.asked[-1] == "GET /market?version=1" and len(page.grid.items) == 204
    assert bar.value() == 700 and page.card.isVisible() and page.grid.chosen.number == 4  # you don't lose where you were
    window.tabs.go(0)
    count = len(cloudflare.asked)
    window.shop._again.timeout.emit()
    settle()
    assert len(cloudflare.asked) == count  # nobody sees it


# ---------------------------------------------------------- what you sell


def test_selling_a_sticker(cloudflare, turn_on):
    window = turn_on()
    log_in(window)
    collect(window, SPICY, MANY)
    page = show(window, 4, 1)
    pick(page.grid, "Moai")
    assert page.card.values["Sell"] == "Sell" and page.card.values["Yours"] == ("In Book: 3",)
    click(page.card, "sell")
    selling = window.shop._selling[page]
    assert selling.isVisible() and not page.grid.isVisible() and not page.card.isVisible()
    assert selling.sale.most == 3 and "sell" not in [name for name, _ in selling.card._spots]  # there is no price yet
    click(selling.card, "+amount")
    click(selling.card, "+signs")
    click(selling.card, "type:signs")
    selling.card._entry.setText("12")
    QTest.keyClick(selling.card._entry, Qt.Key.Key_Return)
    for name in ("Kazoo", "Red X", "Kazoo"):
        pick(selling.grid, name)
    page.search.entry.setText("offline")
    assert [one.name for one in selling.grid.items] == ["Offline Voucher"]
    pick(selling.grid, "Offline Voucher")
    click(selling.card, "less:1")
    assert (selling.sale.amount, selling.sale.signs, selling.sale.wants) == (2, 12, (("Kazoo", 2), ("Offline Voucher", 1)))
    window.grab()
    click(selling.card, "sell")
    assert cloudflare.letters == [{"item": "Moai", "bee": None, "amount": 2, "signs": 12, "wants": [["Kazoo", 2], ["Offline Voucher", 1]], "instead": None}]
    assert not selling.isVisible() and page.grid.isVisible() and page.card.isVisible() and page.search.entry.text() == ""
    assert said(window) == ("Moai is in the Market",) and page.to_sell(page.grid.chosen) == 1
    click(page.card, "sell")
    assert selling.sale.most == 1  # the other two are for sale
    click(selling.card, "+signs")
    click(selling.card, "sell")
    assert page.card.values["Sell"] == "In the Market"
    click(page.card, "sell")
    page = window.shop.pages[2]
    assert window.tabs.now == 3 and page.isVisible() and names(page) == ["Moai", "Moai"] and sorted(one.amount for one in page.grid.items) == [1, 2]


def test_selling_a_beequip(cloudflare, turn_on):
    window = turn_on()
    log_in(window)
    collect(window, SPICY, SCARF, MANY)
    page = show(window, 4, 0)
    pick(page.grid, "Warm Scarf")
    click(page.card, "sell")
    selling = window.shop._selling[page]
    pick(selling.grid, "Kazoo")
    window.grab()
    click(selling.card, "sell")
    assert cloudflare.letters == [{"item": "Warm Scarf", "bee": [4, 7], "amount": 1, "signs": 0, "wants": [["Kazoo", 1]], "instead": None}]
    assert page.card.values["Sell"] == "In the Market"
    page = show(window, 3, 1)
    assert names(page) == ["Warm Scarf"] and dict(page.grid.items[0].about) == {**ON_SCARF, "Modifiers": tuple(SCARF["Modifiers"]), "WaxKinds": ("Soft Wax",)}


def test_a_letter_that_was_misread(cloudflare, turn_on):
    """Cloudflare writes the words of the list. It's still yours then, and another price works too."""
    window = turn_on()
    log_in(window)
    collect(window, SCARF | {"Modifiers": ["+29% Convert Ameunt (28+1)", "+26% Energv"]}, RAGE | {"Beequip": "Warm Scarf", "Potential": "2/5"})
    page = show(window, 4, 0)
    first, second = sorted(page.grid.items, key=lambda one: one.bee)
    page.open(first)
    click(page.card, "sell")
    selling = window.shop._selling[page]
    click(selling.card, "+signs")
    click(selling.card, "sell")
    assert page.card.values["Sell"] == "In the Market" and page.to_sell(second) == 1
    page = show(window, 3, 2)
    page.open(page.grid.items[0])
    click(page.card, "change")
    click(window.shop._selling[page].card, "+signs")
    click(window.shop._selling[page].card, "sell")
    assert cloudflare.letters[-1] == {"item": "Warm Scarf", "bee": [4, 7], "amount": 1, "signs": 2, "wants": [], "instead": 101}


def test_another_price_and_out_again(cloudflare, turn_on):
    cloudflare.offers = [offer(7, "Moai", 4, [("Kazoo", 1)], seller="4815", name="Zoë", amount=2), offer(8, "Moai", 1)]
    window = turn_on()
    log_in(window)
    collect(window, SPICY, MANY)
    page = show(window, 3, 2)
    assert names(page) == ["Moai"]
    pick(page.grid, "Moai")
    assert {"You", "Change price", "Take it out"} < set(written_on(page.card))
    click(page.card, "change")
    selling = window.shop._selling[page]
    assert (selling.sale.most, selling.sale.amount, selling.sale.signs, selling.sale.wants) == (3, 2, 4, (("Kazoo", 1),))
    click(selling.card, "-signs")
    click(selling.card, "sell")
    assert cloudflare.letters[-1] == {"item": "Moai", "bee": None, "amount": 2, "signs": 3, "wants": [["Kazoo", 1]], "instead": 7}
    assert said(window) == ("The price of Moai is changed",) and [one.signs for one in page.grid.items] == [3]
    pick(page.grid, "Moai")
    window.notice.lines = ()
    click(page.card, "out")
    assert names(page) == [] and page.grid.words == "Click Sell on the card of a sticker or beequip in the tab User." and not page.card.isVisible()
    assert [one["id"] for one in cloudflare.offers] == [8] and said(window) == ()  # you know that you did that


def test_who_is_not_logged_in(cloudflare, turn_on):
    window = turn_on()
    collect(window, SPICY, MANY)
    page = show(window, 4, 1)
    pick(page.grid, "Moai")
    click(page.card, "sell")
    assert said(window)[0] == "Log in first" and not window.shop._selling
    window._login = object()
    cloudflare.odd = 500, b""  # it can't bring there what you collected
    window._on_logged_in(window._login, ME)
    settle()
    click(page.card, "sell")
    assert said(window)[0] == "Your account doesn't have this yet" and not window.shop._selling
    cloudflare.odd = None
    click(page.card, "sell")
    click(page.card, "sell")
    assert window.shop._selling[page].isVisible()
    window._on_left(window.account.person)  # you log out in the middle of it
    window.account.put(None)
    window._save_account()
    assert not window.shop._selling[page].isVisible() and page.grid.isVisible()


@pytest.mark.parametrize("no, words", [
    ((409, "gone"), "You don't have that anymore"), ((409, "too many"), "You already sell 60 things"), ((409, "unknown"), "This beequip can't be sold yet"),
    ((429, "too often"), "That goes too fast"), ((500, "something went wrong"), "The Market can't be reached now"), ((400, "this is not an offer"), "The Market can't be reached now"),
])  # fmt: skip
def test_cloudflare_says_no(cloudflare, turn_on, no, words):
    window = turn_on()
    log_in(window)
    collect(window, SPICY, MANY)
    page = show(window, 4, 1)
    pick(page.grid, "Moai")
    click(page.card, "sell")
    selling = window.shop._selling[page]
    click(selling.card, "+signs")
    cloudflare.no = no
    click(selling.card, "sell")
    assert said(window)[0] == words and selling.isVisible() and selling.sale.signs == 1 and not selling.busy
    cloudflare.no = None
    click(selling.card, "sell")
    assert said(window) == ("Moai is in the Market",)


def test_while_it_waits(cloudflare, turn_on):
    window = turn_on()
    log_in(window)
    collect(window, SPICY, MANY)
    page = show(window, 4, 1)
    pick(page.grid, "Moai")
    click(page.card, "sell")
    selling = window.shop._selling[page]
    click(selling.card, "+signs")
    cloudflare.wait.clear()
    where = next(shape for name, shape in selling.card._spots if name == "sell").boundingRect().center().toPoint()
    for _ in range(3):
        QTest.mouseClick(selling.card, Qt.MouseButton.LeftButton, pos=where)
        selling.card.grab()
    pick(selling.grid, "Kazoo")
    assert selling.busy and selling.sale.wants == () and "sell" not in [name for name, _ in selling.card._spots]
    cloudflare.wait.set()
    settle()
    assert len(cloudflare.letters) == 1 and not selling.busy and not selling.isVisible()


def test_two_things_at_the_same_time(cloudflare, turn_on):
    """You take something out while Cloudflare still has to answer about something else."""
    cloudflare.offers = [offer(7, "Moai", 4, seller="4815", name="Zoë")]
    window = turn_on()
    log_in(window)
    collect(window, SPICY, MANY)
    yours = show(window, 3, 2)
    pick(yours.grid, "Moai")
    page = show(window, 4, 1)
    pick(page.grid, "Saturn")
    click(page.card, "sell")
    selling = window.shop._selling[page]
    click(selling.card, "+signs")
    cloudflare.wait.clear()
    window.shop._send(page, selling.sale)
    window.shop._on_offer(yours, "out", yours.grid.chosen)
    selling.closed.emit()  # you don't wait for it, and start with another one
    window.shop._sell(page, next(one for one in page.grid.items if one.sticker.name == "Red X"))
    cloudflare.wait.set()
    settle()
    assert selling.isVisible() and selling.sale.item == "Red X" and not selling.busy
    assert said(window) == ("Saturn is in the Market",) and [one["item"] for one in cloudflare.offers] == ["Saturn"]


def test_your_key_does_not_work_anymore(cloudflare, turn_on):
    window = turn_on()
    log_in(window)
    collect(window, SPICY, MANY)
    page = show(window, 4, 1)
    pick(page.grid, "Moai")
    click(page.card, "sell")
    selling = window.shop._selling[page]
    click(selling.card, "+signs")
    cloudflare.keys.clear()
    click(selling.card, "sell")
    assert said(window)[0] == "You're not logged in anymore" and window.account.person is None and not selling.isVisible()


def test_what_you_do_not_have_anymore(cloudflare, turn_on):
    """Cloudflare takes it out when you collect your data again."""
    cloudflare.offers = [offer(7, "Moai", 4, seller="4815", name="Zoë"), offer(8, "Saturn", 1, seller="4815", name="Zoë"), offer(9, "Moai")]
    window = turn_on()
    log_in(window)
    collect(window, SPICY, MANY)
    show(window, 3, 2)
    cloudflare.offers, cloudflare.version = cloudflare.offers[1:2], 2
    collect(window, SPICY, {"Book": {"Saturn": 2}, "Stack": {}})
    settle()
    assert said(window) == ("Out of the Market: Moai", "You don't have that anymore.") and names(show(window, 3, 2)) == ["Saturn"]


def test_the_space_bar_never_starts_collect_data(cloudflare, turn_on):
    """What you clicked last goes away, and then the keyboard shouldn't go to the first button of the window."""
    cloudflare.offers = [offer(7, "Moai", 4, seller="4815", name="Zoë")]
    window = turn_on()
    log_in(window)
    collect(window, SPICY, SCARF, MANY)

    def right(page):
        assert window.focusWidget() is page.shelf, window.focusWidget()

    page = show(window, 4, 1)
    pick(page.grid, "Saturn")
    click(page.card, "close"), right(page)
    pick(page.grid, "Saturn")
    click(page.card, "sell")
    click(window.shop._selling[page].card, "+signs")
    click(window.shop._selling[page].card, "sell"), right(page)
    click(page.card, "sell")
    click(window.shop._selling[page].card, "type:signs")
    click(window.shop._selling[page].card, "close"), right(page)
    page.search.entry.setFocus()
    page.search.entry.setText("moai")  # then it's still in that field
    assert not page.card.isVisible() and window.focusWidget() is page.search.entry
    page = show(window, 3, 2)
    pick(page.grid, "Moai")
    click(page.card, "out"), right(page)


def test_escape(cloudflare, turn_on):
    window = turn_on()
    log_in(window)
    collect(window, SPICY, MANY)
    page = show(window, 4, 1)
    pick(page.grid, "Moai")
    click(page.card, "sell")
    QTest.keyClick(window, Qt.Key.Key_Escape)
    assert not window.shop._selling[page].isVisible() and page.card.isVisible() and page.search.entry.placeholderText() == "Search a sticker"
    QTest.keyClick(window, Qt.Key.Key_Escape)
    assert not page.card.isVisible()
    click_x = lambda: click(window.shop._selling[page].card, "close")
    pick(page.grid, "Saturn")
    click(page.card, "sell")
    assert window.shop._selling[page].sale.item == "Saturn"
    click_x()
    assert page.card.isVisible() and page.card.values["Sticker"].name == "Saturn"


def test_how_long_ago():
    stall = market.Stall()
    for age, words in ((0, "Just now"), (59, "Just now"), (61, "1 minute ago"), (3599, "59 minutes ago"), (7300, "2 hours ago"), (90_000, "1 day ago"), (900_000, "10 days ago")):
        stall.put(1, [offer(1, "Moai", age=age)])
        assert stall.ago(stall.offers[0]) == words
