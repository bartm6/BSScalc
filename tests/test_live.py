"""What changes in the Market comes over your line. So as long as that is there, nobody has to ask for it, and what is here already stays."""
import json
import time

import pytest
from PySide6.QtWidgets import QApplication
from test_cloud import ME
from test_market import ON_SCARF, names, offer, rows, said, show

from hivehub import cloud, files, line, market
from hivehub.market import Stall

FOLLOW = line.Line.follow  # the real one, because the windows of the tests don't have that
OFFERS = [offer(1, "Moai", 5), offer(2, "Saturn", 2, seller="77", name="Eve"), offer(5, "Warm Scarf", 9, about=ON_SCARF)]
WANTED = [offer(11, "Moai", 4, amount=2, seller="66", name="Kiwi", buying=True)]


@pytest.fixture
def asked(monkeypatch):
    """Every time that it asks what is in the Market: from which version, and whether it wants the newest answer."""
    looks = []
    monkeypatch.setattr(cloud, "look", lambda version, tell, key="": looks.append((version, bool(key))))
    return looks


@pytest.fixture
def start(make_window, asked, monkeypatch):
    """Opens HiveHub. With a version there is a line, and that says what is new since then."""
    monkeypatch.setattr(line.Line, "follow", FOLLOW)
    monkeypatch.setattr(line._Talk, "start", lambda _: None)  # the tests say what comes over it

    def go(version=None, person=ME, **more):
        window = make_window()
        window.account.put(person)
        window.shop.on_account()
        if version is not None:
            new_line(window, {"version": version, "from": window.shop.stall.version, "online": [], **more})
        return window

    return go


def new_line(window, market):
    window._tell("line", person=ME, there=True)
    change(window, market)


def change(window, market):
    window._tell("changed", said=json.loads(json.dumps(market)))
    QApplication.processEvents()


def answer(window, version, offers=None, newest=False, **more):
    about = {} if offers is None else {"offers": offers}
    window._tell("market", said=json.loads(json.dumps({"version": version, "from": window.shop.stall.version, "online": [], **about, **more})), newest=newest)
    QApplication.processEvents()


def here(window) -> dict[int, bool]:
    """What is in the Market, and whether those people have HiveHub open."""
    return {one.number: one.online for one in window.shop.stall.offers}


def known() -> None:
    """What was there the last time."""
    stall = Stall()
    stall.put({"version": 1010, "offers": [dict(one, age=3600) for one in OFFERS], "wanted": WANTED})
    files.save("market", stall.text())


def test_it_only_gets_what_is_new(start, asked):
    known()
    window = start(1013, offers=[offer(7, "Moai", 1, seller="77", name="Eve") | {"online": True}], gone=[2], online=[99])
    assert here(window) == {11: False, 7: True, 5: True, 1: True} and window.shop.stall.version == 1013
    for _ in range(3):
        for tab in (3, 4, 0):
            show(window, tab) if tab else window.tabs.go(tab)
    window.tabs.go(3)
    window.shop._clock.timeout.emit()
    assert asked == []  # everything is here
    window.shop._looked -= window.shop.LIVE
    change(window, {"version": 1013, "from": 1013, "came": [99], "left": []})
    window.shop._clock.timeout.emit()
    assert asked == [(1013, False)]  # once in 5 minutes, because a computer that went to sleep doesn't say that
    window.shop.stall._moves.clear()  # that was longer ago than a few seconds
    answer(window, 1013)
    assert set(here(window).values()) == {False}


def test_what_changes_is_there_at_once(start, asked):
    known()
    window = start(1010, online=[77])
    page = show(window, 3, 2)
    assert names(page) == []
    change(window, {"version": 1012, "from": 1010, "offers": [offer(8, "Moai", 4, seller="4815", name="Zoë") | {"online": True}], "wanted": [], "gone": [1], "came": [99], "left": [77]})
    assert here(window) == {11: False, 8: True, 5: True, 2: False} and names(page) == ["Moai"]
    change(window, {"version": 1013, "from": 1012, "offers": [offer(8, "Moai", 6, seller="4815", name="Zoë") | {"online": True}], "gone": [77]})
    assert page.grid.items[0].offer.signs == 6 and len(here(window)) == 4
    change(window, {"version": 1012, "from": 1010, "offers": [], "gone": [8]})  # that is from before, and it has all of it
    assert names(page) == ["Moai"]
    change(window, {"version": 1013, "from": 1013, "left": [99]})
    assert here(window)[5] is False and asked == []
    new_line(window, {"version": 1013, "from": 1013, "online": [99]})
    assert here(window)[5] is True  # your line was gone for a moment, and in the meantime he came back


def test_it_missed_something(start, asked):
    known()
    window = start(1010)
    change(window, {"version": 1015, "from": 1013, "offers": [], "gone": [1]})
    assert len(here(window)) == 4 and asked == []  # nobody sees it now
    page = show(window, 3)
    assert asked == [(1010, False)]
    change(window, {"version": 1016, "from": 1015, "offers": [], "gone": [2]})
    assert asked[1:] == [(1010, True)]  # you look at it, so now it wants the newest answer
    answer(window, 1016, [], newest=True, gone=[1, 2])
    change(window, {"version": 1017, "from": 1016, "offers": [], "gone": [5]})
    assert list(here(window)) == [11] and len(asked) == 2 and page.isVisible()


def test_it_is_too_long_ago(start, asked):
    """Then it only hears the newest version, and it gets everything when you open the Market."""
    known()
    window = start()
    new_line(window, {"version": 3000, "online": [99]})
    assert asked == [] and len(here(window)) == 4
    show(window, 3)
    assert asked == [(1010, False)]
    answer(window, 3000, OFFERS[:1])
    assert here(window) == {1: False}
    change(window, {"version": 3001, "from": 3000, "came": [99], "offers": [], "gone": []})
    window.tabs.go(0), show(window, 3)
    assert here(window) == {1: True} and len(asked) == 1


def test_the_market_is_open_before_your_line_is_there(start, asked):
    known()
    window = start()
    show(window, 3)
    new_line(window, {"version": 3000, "online": []})
    assert asked == [(1010, False)]  # it asks that already
    answer(window, 3000, OFFERS)
    assert window.shop._live and len(asked) == 1


def test_an_answer_from_just_before(start, asked):
    """Cloudflare gives everybody the same answer for some seconds. What came over the line in the meantime is newer."""
    window = start()
    new_line(window, {"version": 1010})  # the first time that somebody uses HiveHub here
    show(window, 3)
    assert asked == [(0, False)]
    change(window, {"version": 1011, "from": 1010, "offers": [OFFERS[1] | {"online": True}], "gone": []})
    assert here(window) == {} and asked[1:] == [(0, True)]
    answer(window, 1010, OFFERS[:1], online=[99])
    assert asked[2:] == [(1010, True)]  # so it asks for the rest
    answer(window, 1010, newest=True)  # that can't be, but then it doesn't go on and on
    assert len(asked) == 3
    change(window, {"version": 1012, "from": 1011, "left": [99], "offers": [], "gone": []})
    answer(window, 1012, [OFFERS[1]], newest=True, gone=[], online=[99, 77])
    assert here(window) == {2: True, 1: False}  # he left after that answer was made
    window.shop.stall._moves["99"] = time.time() - Stall.OLD - 1, False
    answer(window, 1012, online=[99, 77])
    assert here(window) == {2: True, 1: True}


def test_your_own_things(start, asked):
    known()
    window = start(1010)
    page = show(window, 3, 2)
    window.shop._heard -= 10
    window._tell("offered", sale=None, left=0, out=0)
    assert asked == [] and window.shop._late.isActive()
    change(window, {"version": 1011, "from": 1010, "offers": [offer(8, "Moai", 4, seller="4815", name="Zoë")], "gone": []})
    assert names(page) == ["Moai"] and not window.shop._late.isActive()
    window._on_synced(ME, window.mine.when, 5, None)  # what you don't have anymore goes out, and that comes over your line too
    window._tell("offered", sale=None, left=0, out=0)  # and the answer can come after it
    assert not window.shop._late.isActive() and asked == []
    window.shop._heard -= 10
    window._tell("offered", sale=None, left=0, out=0)
    window.shop._late.timeout.emit()
    assert asked == [(1011, True)]  # nothing came, so it asks that
    answer(window, 1011, newest=True)

    window.notice.lines = ()
    change(window, {"version": 1012, "from": 1011, "offers": [], "gone": [8]})
    assert said(window) == ("Unlisted: Moai", "You don't have that anymore.") and names(page) == [] and len(asked) == 1


def test_it_can_not_be_unlisted(start, asked, monkeypatch):
    removed = []
    monkeypatch.setattr(cloud, "take_out", lambda person, number, tell: removed.append(number))
    window = start(1010, offers=[offer(8, "Moai", 4, seller="4815", name="Zoë")], gone=[])
    page = show(window, 3, 2)
    page.asked.emit("out", page.grid.items[0].offer)
    assert removed == [8] and names(page) == []
    window._tell("not_offered", sale=None, why="", out=8)
    assert names(page) == ["Moai"] and asked == [(1010, True)]
    change(window, {"version": 1011, "from": 1010, "offers": [], "gone": [8]})
    assert names(page) == [] and said(window)[0] == "Unlisted: Moai"  # so this isn't what you did yourself


def test_without_a_line(start, asked):
    known()
    window = start(1010)
    show(window, 3)
    window._tell("line", person=ME, there=False)
    window.shop._looked -= window.shop.EVERY
    window.shop._clock.timeout.emit()
    assert asked == [(1010, False)] and not window.updates.told
    answer(window, 1011, [], gone=[1])
    window.tabs.go(0)
    window.shop._looked -= window.shop.SOONEST + 1
    show(window, 3)
    assert asked[1:] == [(1011, False)]
    new_line(window, {"version": 1012, "from": 1011, "offers": [], "gone": [2], "online": []})
    assert list(here(window)) == [11, 5] and window.updates.told
    window._tell("line", person=ME._replace(key="of before"), there=False)
    window.shop._looked -= 100
    window.tabs.go(0), show(window, 3)
    assert len(asked) == 2 and window.updates.told  # that was the line of somebody else
    window._tell("picture", person=ME._replace(picture=b"another one"))
    assert window.updates.told  # that is still the same line
    window._tell("key_ended", person=ME)  # now you're logged out
    window.shop._looked -= 100
    window.tabs.go(0), show(window, 3)
    assert len(asked) == 3 and not window.updates.told


def test_it_is_still_there_the_next_time(start, asked):
    known()
    window = start(1012, offers=[offer(7, "Moai", 1, age=120) | {"online": True}], gone=[2])
    first = window.shop.stall
    window.close()
    again = start()
    now = again.shop.stall
    assert now.version == 1012 and [one._replace(online=False) for one in first.offers] == now.offers  # nobody knows who is there
    assert [now.ago(one) for one in now.offers] == [first.ago(one) for one in now.offers] and now.ago(now.offers[1]) == "2 minutes ago"
    assert {one.number for one in now.offers if one.buying} == {11} and "online" not in files.saved("market")
    grid = rows(show(again, 3))
    assert grid.words == "Click a sticker to see its listings." and asked == [(1012, False)]


def test_your_price_stays_also_the_next_time(start, asked):
    window = start(1010, offers=[offer(8, "Moai", 4, seller="4815", name="Zoë") | {"fixed": 290}], gone=[])
    window.close()
    again = start()
    page = show(again, 3, 2)
    page.asked.emit("locked", page.grid.items[0].offer)
    assert page.grid.items[0].locked and said(again)[0] == "You can change it in 5 minutes"
    change(again, {"version": 1011, "from": 1010, "offers": [offer(8, "Moai", 4, seller="4815", name="Zoë")], "gone": []})
    assert not page.grid.items[0].locked


def test_what_was_yours_the_last_time(start, asked):
    """It can be gone because of another computer, or because you were away for weeks. So that isn't news when it starts."""
    mine = offer(8, "Moai", 4, seller="4815", name="Zoë")
    for first in ({"version": 1012, "from": 1011, "offers": [], "gone": [8], "online": []}, {"version": 5000, "online": []}):
        stall = Stall()
        stall.put({"version": 1011, "offers": [mine]})
        files.save("market", stall.text())
        window = start()
        assert window.shop.stall.for_sale("Moai") == 1
        new_line(window, first)
        show(window, 3)
        if "from" not in first:
            answer(window, 5000, [])
        assert window.shop.stall.for_sale("Moai") == 0 and said(window) == ()
    change(window, {"version": 5001, "from": 5000, "offers": [mine], "gone": []})
    change(window, {"version": 5002, "from": 5001, "offers": [], "gone": [8]})
    assert said(window)[0] == "Unlisted: Moai"  # but this is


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
    assert asked == [(0, False)]


def test_something_strange(start, asked):
    known()
    window = start(1010)
    for odd in ({}, {"version": None}, {"version": "x"}, {"version": 1012, "from": 1010, "offers": 5, "gone": []}, {"version": 1012, "from": 1010, "offers": [3], "gone": []}, {"version": 1012, "from": "x"}):
        change(window, odd)
        assert len(here(window)) == 4 and not window.shop._live, odd
        new_line(window, {"version": 1010, "from": 1010, "online": []})
        assert window.shop._live
    for odd in ({}, {"version": 1012, "offers": 5}, {"version": 1012, "offers": [3], "gone": []}):
        window._tell("market", said=odd, newest=True)
        assert len(here(window)) == 4 and not window.shop._live, odd


def test_another_market(start, asked):
    """The databases can start again from nothing. Then this version is higher than what is there, and that isn't an old answer."""
    known()
    window = start(1010)
    new_line(window, {"version": 3, "online": []})
    show(window, 3)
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
