"""What is in the Market stays on this computer. When you open it, your line says what is different since the last time and then every change,
until you close it. And your own listings always come over your line."""
import json
import time

import pytest
from PySide6.QtCore import QEvent
from PySide6.QtWidgets import QApplication
from test_cloud import ME
from test_market import ON_SCARF, names, offer, rows, said, show

from hivehub import cloud, files, line, market
from hivehub.market import Stall, Standing
from hivehub.shop import Shop

FOLLOW = line.Line.follow  # the real one, because the windows of the tests don't have that
OFFERS = [offer(1, "Moai", 5), offer(2, "Saturn", 2, seller="77", name="Eve"), offer(5, "Warm Scarf", 9, about=ON_SCARF)]
WANTED = [offer(11, "Moai", 4, amount=2, seller="66", name="Kiwi", buying=True)]
MINE = offer(8, "Moai", 4, seller="4815", name="Zoë")


@pytest.fixture
def asked(monkeypatch):
    """Everything that it says about the Market, with the version that it has: over its line, or without that ("get", or "newest" when it
    doesn't want the answer that everybody gets for some seconds)."""
    all_ = []
    monkeypatch.setattr(cloud, "look", lambda version, tell, key="": all_.append(("newest" if key else "get", version)))
    monkeypatch.setattr(line._Talk, "say", lambda _, what: all_.append(("line", what["market"])) or True)
    return all_


@pytest.fixture
def start(make_window, asked, monkeypatch):
    """Opens HiveHub, with a line or without one."""
    monkeypatch.setattr(line.Line, "follow", FOLLOW)
    monkeypatch.setattr(line._Talk, "start", lambda _: None)  # the tests say what comes over it
    monkeypatch.setattr(Shop, "LATE", 1000)  # and when that takes too long

    def go(*mine, there=True, person=ME):
        window = make_window()
        window.account.put(person)
        window.shop.on_account()
        if there:
            new_line(window, *mine)
        return window

    return go


def new_line(window, *mine, follows=False):
    """With `follows` it said already that the Market is open."""
    window._tell("line", person=ME, there=True, follows=follows)
    yours(window, *mine)


def yours(window, *mine, out=()):
    """Your line says what you have in the Market now."""
    window._tell("trades", person=ME, trades=[], you=json.loads(json.dumps({"offers": mine, "out": out})))
    QApplication.processEvents()


def change(window, market):
    """Your line says something about the Market."""
    window._tell("changed", said=json.loads(json.dumps(market)))
    QApplication.processEvents()


def missed(window, version, offers=(), gone=(), online=(), **more):
    """And this is what it says when you open it."""
    change(window, {"version": version, "from": window.shop.stall.version, "offers": offers, "gone": gone, "online": online, **more})


def answer(window, version, offers=None, newest=False, **more):
    """What Cloudflare says without your line."""
    about = {} if offers is None else {"offers": offers}
    window._tell("market", said=json.loads(json.dumps({"version": version, "from": window.shop.stall.version, "online": [], **about, **more})), newest=newest)
    QApplication.processEvents()


def minute(window):
    window.shop._clock.timeout.emit()
    QApplication.processEvents()


def here(window) -> dict[int, bool]:
    """What is in the Market, and whether those people have HiveHub open."""
    return {one.number: one.online for one in window.shop.stall.offers}


def known() -> None:
    """What was there the last time."""
    stall = Stall()
    stall.put({"version": 1010, "offers": [dict(one, age=3600) for one in OFFERS], "wanted": WANTED})
    files.save("market", stall.text())


# ---------------------------------------------------------- open and closed


@pytest.mark.parametrize("there, before", [(True, False), (True, True), (False, False)])
def test_it_asks_nothing_as_long_as_you_do_not_open_it(start, asked, there, before):
    """Also when you never opened it, and then it isn't even collected."""
    if before:
        known()
    window = start(MINE, there=there)
    for tab in (4, 1, 2, 0):
        window.tabs.go(tab)
        minute(window)
    assert asked == [] and window.shop._line._market() is None


def test_you_open_it(start, asked):
    known()
    window = start()
    show(window, 3)
    assert list(here(window)) == [11, 5, 2, 1]  # from the last time, so that you see something right away
    assert asked == [("line", 1010)]  # and this is what it asks
    missed(window, 1013, [offer(7, "Moai", 1, seller="77", name="Eve") | {"online": True}], [2], [99])
    assert here(window) == {11: False, 7: True, 5: True, 1: True} and window.shop.stall.version == window.shop._line._market() == 1013
    assert not window.shop._late.isActive()  # it doesn't wait for anything now
    window.shop._looked -= window.shop.LIVE / 2
    for _ in range(3):
        for tab in (4, 0):
            window.tabs.go(tab)
        for inside in (0, 1, 2):
            show(window, 3, inside)
        minute(window)
    assert len(asked) == 1  # you only went to another tab and back
    window.shop._looked -= window.shop.LIVE
    change(window, {"version": 1013, "from": 1013, "came": [99], "left": []})
    minute(window)
    assert asked[1:] == [("line", 1013)]  # once in 5 minutes, because a computer that went to sleep doesn't say that
    window.shop.stall._moves.clear()  # that was longer ago than a few seconds
    missed(window, 1013)
    assert set(here(window).values()) == {False}


def test_you_close_it(start, asked, monkeypatch):
    known()
    window = start()
    show(window, 3)
    missed(window, 1010)
    window.tabs.go(0)
    change(window, {"version": 1011, "from": 1010, "offers": [], "gone": [1]})
    show(window, 3)
    assert list(here(window)) == [11, 5, 2] and len(asked) == 1  # you can come back to it, so for a moment it goes on
    window.tabs.go(4)
    for _ in range(3):
        minute(window)
    assert asked[1:] == [("line", None)] and window.shop._line._market() is None and not window.shop._live
    show(window, 3)
    assert asked[2:] == [("line", 1011)]  # and then it asks again what it missed
    missed(window, 1015, [], [2])
    assert list(here(window)) == [11, 5]

    # The same when you put the window away. Windows can say that it's in front again before it has its size back.
    monkeypatch.setattr(window, "isActiveWindow", lambda: True)
    monkeypatch.setattr(window, "isMinimized", lambda: True)
    minute(window)
    window.changeEvent(QEvent(QEvent.Type.ActivationChange))
    assert asked[3:] == [("line", None)]
    monkeypatch.setattr(window, "isMinimized", lambda: False)
    window.changeEvent(QEvent(QEvent.Type.WindowStateChange))
    assert asked[4:] == [("line", 1015)]


def test_you_see_it_next_to_the_game(start, asked, monkeypatch):
    """Then the game is in front, but everything still has to come."""
    known()
    window = start()
    show(window, 3)
    missed(window, 1010)
    monkeypatch.setattr(window, "isActiveWindow", lambda: False)
    window.shop._looked -= window.shop.LIVE + 1
    for _ in range(3):
        minute(window)
    assert len(asked) == 1 and window.shop._live
    monkeypatch.setattr(window, "isActiveWindow", lambda: True)
    minute(window)
    assert asked[1:] == [("line", 1010)]


def test_what_changes_is_there_at_once(start, asked):
    known()
    window = start()
    page = show(window, 3)
    page.search.entry.setText("moai")
    missed(window, 1010, online=[77])
    change(window, {"version": 1012, "from": 1010, "offers": [offer(8, "Moai", 4) | {"online": True}], "wanted": [], "gone": [1], "came": [99], "left": [77]})
    assert here(window) == {11: False, 8: True, 5: True, 2: False} and [row.offer.number for row in rows(page).items] == [8]
    change(window, {"version": 1013, "from": 1012, "offers": [offer(8, "Moai", 6) | {"online": True}], "gone": [77]})
    assert rows(page).items[0].offer.signs == 6 and len(here(window)) == 4
    change(window, {"version": 1012, "from": 1010, "offers": [], "gone": [8]})  # that is from before, and it has all of it
    assert 8 in here(window)
    change(window, {"version": 1013, "from": 1013, "left": [99]})
    assert here(window)[5] is False and len(asked) == 1
    window.shop._looked -= window.shop.LIVE + 1
    new_line(window, follows=True)
    missed(window, 1013, online=[99])
    minute(window)
    assert here(window)[5] is True and len(asked) == 1  # your line was gone for a moment, and in the meantime he came back


def test_it_missed_something(start, asked):
    known()
    window = start()
    show(window, 3)
    missed(window, 1010)
    change(window, {"version": 1016, "from": 1015, "offers": [], "gone": [2]})
    assert len(here(window)) == 4 and asked[1:] == [("line", 1010)]
    missed(window, 1016, [], [1, 2])
    change(window, {"version": 1017, "from": 1016, "offers": [], "gone": [5]})
    assert list(here(window)) == [11] and len(asked) == 2 and window.shop._live
    window.tabs.go(0)
    change(window, {"version": 1020, "from": 1019, "offers": [], "gone": [11]})
    assert len(asked) == 2  # nobody sees it now
    show(window, 3)
    assert asked[2:] == [("line", 1017)]


def test_it_is_too_long_ago(start, asked):
    """Then it only hears the newest version, and it gets everything."""
    known()
    window = start()
    show(window, 3)
    change(window, {"version": 3000, "online": [99]})
    assert asked == [("line", 1010), ("get", 1010)] and len(here(window)) == 4
    answer(window, 3000, OFFERS[:1])
    assert here(window) == {1: False} and window.shop._live
    change(window, {"version": 3001, "from": 3000, "came": [99], "offers": [], "gone": []})
    window.tabs.go(0), show(window, 3)
    assert here(window) == {1: True} and len(asked) == 2  # it has everything now


@pytest.mark.parametrize("line_first", [True, False])
def test_the_first_time_that_you_open_it(start, asked, line_first):
    """Then there is nothing yet, so it gets everything at the same time as it says that you have it open. That answer can be from some
    seconds ago, so what you listed just now isn't in there."""
    window = start(MINE)
    show(window, 3)
    assert asked == [("line", 0), ("get", 0)]
    parts = [lambda: change(window, {"version": 1010, "online": [99]}), lambda: answer(window, 1010, OFFERS, online=[99])]
    for part in parts if line_first else parts[::-1]:
        part()
    assert here(window) == {8: True, 5: True, 2: False, 1: True} and window.shop._live and not window.shop._late.isActive()
    window.tabs.go(0), show(window, 3)
    change(window, {"version": 1011, "from": 1010, "offers": [], "gone": [2]})
    assert len(asked) == 2 and json.loads(files.saved("market"))["version"] == 1010  # not every change goes to the disk


def test_an_answer_from_just_before(start, asked):
    """Without a line everybody gets the same answer for some seconds. What came over the line in the meantime is newer."""
    window = start()
    show(window, 3)
    change(window, {"version": 1011, "online": []})
    answer(window, 1010, OFFERS[:1], online=[99])
    assert window.shop._late.isActive() and not window.shop._live
    window.shop._late.timeout.emit()
    assert asked[2:] == [("newest", 1010)]  # so it asks for the rest
    answer(window, 1011, [OFFERS[2]], newest=True, gone=[], online=[99])
    assert window.shop._live and list(here(window)) == [5, 1]
    change(window, {"version": 1012, "from": 1010, "left": [99], "offers": [], "gone": []})
    answer(window, 1012, [OFFERS[1]], newest=True, gone=[], online=[99, 77])
    assert here(window)[1] is False  # he left after that answer was made
    window.shop.stall._moves["99"] = time.time() - Stall.OLD - 1, False
    answer(window, 1012, online=[99, 77])
    assert here(window)[1] is True


def test_the_line_does_not_answer(start, asked):
    """It can be gone without anybody noticing that yet."""
    known()
    window = start(MINE)
    show(window, 3)
    yours(window, MINE)
    assert window.shop._late.isActive()  # this was something else
    window.shop._late.timeout.emit()
    assert asked == [("line", 1010), ("newest", 1010)]
    answer(window, 1012, [MINE | {"signs": 7}], newest=True, gone=[1])
    assert list(here(window)) == [11, 8, 5, 2] and [one.signs for one in window.shop.stall.yours] == [7]  # your own ones are in there too
    window.shop._looked -= window.shop.EVERY - 1
    minute(window)
    assert not window.shop._live and asked[2:] == [("line", 1012)]  # so it has to try that again
    missed(window, 1012)
    assert window.shop._live and not window.shop._late.isActive()
    window.shop._looked -= window.shop.LIVE + 1
    minute(window)
    window.shop._late.timeout.emit()
    answer(window, 1012, newest=True)
    assert not window.shop._live  # and this time nobody said that either


def test_the_market_is_open_before_your_line_is_there(start, asked):
    known()
    window = start(there=False)
    monkey = window.shop._line._talk
    window.shop._line._talk = None
    show(window, 3)
    window.shop._line._talk = monkey
    assert asked == [("get", 1010)]
    answer(window, 1012, [], gone=[1])
    new_line(window)
    assert asked[1:] == [("line", 1012)]
    missed(window, 1012)
    assert window.shop._live
    window._tell("line", person=ME, there=False)
    assert not window.shop._live and len(asked) == 2


# ---------------------------------------------------------- your own listings


def test_your_own_listings_are_always_right(start, asked, caplog):
    """Also when you never opened the Market. The cards in the tab User say what is in there."""
    window = start(MINE | {"age": 130, "fixed": 200})
    stall = window.shop.stall
    assert not caplog.messages
    assert stall.for_sale("Moai") == 1 and stall.ago(stall.yours[0]) == "2 minutes ago" and stall.fixed(stall.yours[0]) > time.time() + 190
    out = offer(9, "Red X", 4, seller="4815", name="Zoë", age=200) | {"left": 600, "why": "no", "times": 1, "fixed": 100}
    yours(window, MINE | {"signs": 6}, out=[out])
    assert [(one.number, one.signs, one.online) for one in stall.yours] == [(9, 4, True), (8, 6, True)] and list(here(window)) == [8] and asked == []
    assert stall.ago(stall.yours[0]) == "3 minutes ago" and time.time() + 90 < stall.fixed(stall.yours[0]) < time.time() + 110

    # What was in the Market the last time can be something else
    window.close()
    old = Stall()
    old.put({"version": 1010, "offers": [*OFFERS, MINE, offer(3, "Saturn", 4, seller="4815", name="Zoë")]})
    files.save("market", old.text())
    window = start(MINE | {"signs": 6}, offer(12, "Red X", 1, seller="4815", name="Zoë"))
    assert [(one.number, one.signs) for one in window.shop.stall.yours] == [(12, 1), (8, 6)] and list(here(window)) == [12, 8, 5, 2, 1]
    page = show(window, 3, 2)
    assert names(page) == ["Red X", "Moai"] and asked == [("line", 1010)]
    missed(window, 1012, [MINE | {"signs": 5}], [3])
    assert [(one.number, one.signs) for one in window.shop.stall.yours] == [(12, 1), (8, 6)]
    window.shop.stall.standing = Standing()
    assert [(one.number, one.signs) for one in window.shop.stall.yours] == [(8, 5)]  # and this is what the Market itself said


def test_what_is_gone(start, asked):
    """That is news, but not when it happened while HiveHub was closed."""
    window = start(there=False)
    window.shop.stall.put({"version": 1011, "offers": [MINE]})
    new_line(window)
    assert window.shop.stall.yours == [] and said(window) == ()
    yours(window, MINE, offer(9, "Red X", 4, seller="4815", name="Zoë", buying=True))
    yours(window, offer(9, "Red X", 4, seller="4815", name="Zoë", buying=True))
    assert said(window) == ("Unlisted: Moai", "You don't have that anymore.")
    yours(window)
    assert said(window) == ("Unlisted: Red X", "You don't have what you give for that anymore.")
    window.notice.lines = ()
    yours(window, MINE, offer(9, "Red X", 4, seller="4815", name="Zoë"))
    window._tell("trades", person=ME, trades=[], you={"offers": 5})
    assert said(window) == ()  # nobody knows what that is
    yours(window, MINE)
    yours(window, out=[MINE | {"left": 900, "why": "no", "times": 1}])
    assert said(window) == () and asked == []  # that one is only out


def test_something_that_you_did(start, asked):
    window = start()
    window.shop._heard -= Shop.LATE + 1
    window._tell("offered", sale=None, left=0, out=0)
    assert asked == [] and window.shop._late.isActive()
    yours(window, MINE)
    assert not window.shop._late.isActive()
    window._on_synced(ME, window.mine.when, 5, None)  # what you don't have anymore goes out, and that comes over your line too
    window._tell("offered", sale=None, left=0, out=0)  # and the answer can come after it
    assert not window.shop._late.isActive() and asked == []
    window.shop._heard -= Shop.LATE + 1
    window._tell("offered", sale=None, left=0, out=0)
    window.shop._late.timeout.emit()
    assert asked == [("newest", 0)]  # nothing came, so it asks that


def test_it_can_not_be_unlisted(start, asked, monkeypatch):
    removed = []
    monkeypatch.setattr(cloud, "take_out", lambda person, number, tell: removed.append(number))
    window = start(MINE)
    page = show(window, 3, 2)
    page.asked.emit("out", page.grid.items[0].offer)
    assert removed == [8] and names(page) == []
    yours(window, MINE)  # that is from just before
    assert names(page) == []
    window._tell("not_offered", sale=None, why="", out=8)
    assert names(page) == ["Moai"]
    yours(window)
    assert names(page) == [] and said(window)[0] == "Unlisted: Moai"  # so this isn't what you did yourself


# ---------------------------------------------------------- without a line, and the next time


def test_without_a_line(start, asked, monkeypatch):
    known()
    window = start(MINE)
    show(window, 3)
    missed(window, 1010)
    monkeypatch.setattr(line._Talk, "say", lambda *_: False)
    window._tell("line", person=ME, there=False)
    window.shop._looked -= window.shop.EVERY - 1  # that clock isn't always right on time
    minute(window)
    assert asked[1:] == [("get", 1010)] and not window.updates.told
    answer(window, 1011, [MINE | {"signs": 9}], gone=[1])
    assert [one.signs for one in window.shop.stall.yours] == [9]  # nobody else says it now
    window.tabs.go(0)
    for tab in (3, 4):  # on your own cards it says what is in the Market
        window.shop._looked -= window.shop.SOONEST + 1
        window.tabs.go(tab)
    assert asked[2:] == [("get", 1011)] * 2
    window.shop._looked -= window.shop.SOONEST + 1
    window._tell("offered", sale=None, left=0, out=0)
    window._on_synced(ME, window.mine.when, 5, None)
    window.tabs.go(0), window.tabs.go(4)
    assert asked[4:] == [("newest", 1011)] * 2  # after something of your own you want to see that at once
    new_line(window, MINE)
    assert [one.signs for one in window.shop.stall.yours] == [4] and window.updates.told
    window._tell("line", person=ME._replace(key="of before"), there=False)
    assert window.updates.told  # that was the line of somebody else
    window._tell("picture", person=ME._replace(picture=b"another one"))
    assert window.updates.told  # that is still the same line
    window._tell("key_ended", person=ME)  # now you're logged out
    window.shop._looked -= 100
    window.tabs.go(0), window.tabs.go(4)
    assert len(asked) == 6 and not window.updates.told and window.shop.stall.yours == []
    show(window, 3)
    assert asked[6:] == [("get", 1011)]


def test_what_you_collect_without_a_line(start, asked):
    """Only when you have something in the Market, it matters there."""
    known()
    window = start(there=False)
    window._on_synced(ME, window.mine.when, 5, None)
    assert asked == []
    window.shop.stall.put({"version": 1011, "from": 1010, "offers": [MINE], "gone": []})
    window._on_synced(ME, window.mine.when, 6, None)
    assert asked == [("newest", 1011)]


def test_it_is_still_there_the_next_time(start, asked):
    known()
    window = start()
    show(window, 3)
    missed(window, 1012, [offer(7, "Moai", 1, age=120) | {"online": True}], [2])
    first = window.shop.stall
    window.close()
    again = start()
    now = again.shop.stall
    assert now.version == 1012 and [one._replace(online=False) for one in first.offers] == now.offers  # nobody knows who is there
    assert [now.ago(one) for one in now.offers] == [first.ago(one) for one in now.offers] and now.ago(now.offers[1]) == "2 minutes ago"
    assert {one.number for one in now.offers if one.buying} == {11} and "online" not in files.saved("market")
    grid = rows(show(again, 3))
    assert grid.words == "Click a sticker to see its listings." and asked[1:] == [("line", 1012)]


def test_your_price_stays_also_the_next_time(start, asked):
    window = start(there=False)
    window.shop.stall.put({"version": 1010, "offers": [MINE | {"fixed": 290}]})
    window.close()
    again = start(there=False)
    page = show(again, 3, 2)
    page.asked.emit("locked", page.grid.items[0].offer)
    assert page.grid.items[0].locked and said(again)[0] == "You can change it in 5 minutes"
    yours(again, MINE)
    assert not page.grid.items[0].locked


def test_after_an_update_it_can_know_more(start, asked):
    """What this version can't read stays too, because nobody says it again when it doesn't change."""
    window = start()
    answer(window, 1010, [*OFFERS, offer(9, "Something new", 4)])
    assert list(here(window)) == [5, 2, 1]
    found = json.loads(files.saved("market"))
    assert [one["id"] for one in found["offers"]] == [1, 2, 5, 9]
    files.save("market", json.dumps(found).replace("Something new", "Red X"))  # by now it's known what that is
    assert list(here(start())) == [9, 5, 2, 1]


@pytest.mark.parametrize("text", ["", "{", "[]", "5", "{}", '{"version": 5}', '{"version": "x", "offers": []}', '{"version": 5, "offers": [3]}', '{"version": 5, "offers": [{}]}'])
def test_a_file_that_can_not_be_read(start, asked, text):
    files.save("market", text)
    window = start()
    assert window.shop.stall.version == 0 and window.shop.stall.offers == []
    show(window, 3)
    assert asked == [("line", 0), ("get", 0)]


def test_something_strange(start, asked):
    known()
    window = start()
    show(window, 3)
    for odd in ({}, {"version": None}, {"version": "x"}, {"version": 1012, "from": 1010, "offers": 5, "gone": []}, {"version": 1012, "from": 1010, "offers": [3], "gone": []}, {"version": 1012, "from": "x"}):
        missed(window, 1010)
        assert window.shop._live
        so_far = len(asked)
        change(window, odd)
        change(window, {"version": 1010, "from": 1010, "came": [], "left": [99]})
        assert len(here(window)) == 4 and not window.shop._live, odd
        window.shop._looked -= window.shop.EVERY - 1
        minute(window)
        assert asked[so_far:] == [("line", 1010)], odd  # so it asks that again
    missed(window, 1010)
    so_far = len(asked)
    for odd in ({}, {"version": 1012, "offers": 5}, {"version": 1012, "offers": [3], "gone": []}):
        window._tell("market", said=odd, newest=True)
        assert len(here(window)) == 4 and window.shop._live, odd  # your line still says everything
    assert len(asked) == so_far


def test_another_market(start, asked):
    """The databases can start again from nothing. Then this version is higher than what is there, and that isn't an old answer."""
    known()
    window = start()
    show(window, 3)
    missed(window, 1010)
    new_line(window, follows=True)
    change(window, {"version": 3, "online": []})
    assert asked == [("line", 1010), ("get", 1010)]
    answer(window, 3, OFFERS[:1])
    assert here(window) == {1: False} and window.shop.stall.version == 3 and window.shop._live


def test_what_somebody_unlisted(start, asked):
    """It's gone at once, also when something older says that it's there. And it comes back when that didn't work."""
    stall = Stall()
    stall.put({"version": 5, "offers": OFFERS})
    stall.take_out(2)
    assert [one.number for one in stall.offers] == [5, 1]
    stall.put({"version": 6, "from": 5, "offers": OFFERS[1:2], "gone": []})
    assert [one.number for one in stall.offers] == [5, 1]
    stall.put_back(2)
    assert [one.number for one in stall.offers] == [5, 2, 1]
    stall.put_back(2)
    assert len(stall.offers) == 3 and market.LOOKING != stall.words
