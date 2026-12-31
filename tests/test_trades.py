"""Buying something: the messages on top of the game, and going to the same server. With a pretend Cloudflare and Roblox."""
import io
import json
import threading
import time

import pytest
import websocket
from PySide6.QtCore import QPointF, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from hivehub import cards, cloud, files, line, market, popup, roblox, selling, servers, trades

FOLLOW = line.Line.follow  # the real one, because the windows of the tests don't have that
ME = roblox.Person("4815", "Zoë", "zoe_bees", b"", "my key")
ONE, TWO, HOME = (f"{n * 8}-7305-47c7-9d91-99c28a68b336" for n in "123")
ANTLERS = {"Potential": "5/5", "Modifiers": ["+13% Convert Amount", "+Ability: Focus"], "Waxes": 0, "WaxKinds": []}


def offer(number, item, signs=1, wants=(), seller=99, name="Bob", about=None, amount=1, buying=False):
    price = dict(amount=amount, signs=signs, wants=[list(one) for one in wants])
    return dict(id=number, item=item, about=about, **price, age=60, seller=seller, name=name, username=name.lower(), rep=2, buying=buying)


HIS, HERS = offer(1, "Reindeer Antlers", 10, about=ANTLERS), offer(2, "Moai", 2, [("Kazoo", 1)], 4815, "Zoë", amount=3)
SIGNS = {"Book": {"Leo Star Sign": 8, "Aries Star Sign": 4, "Moai": 3}, "Stack": {}}


def wear(row, name, stars, *bonuses, bee="Rad"):
    """Somebody in the first column who wears this."""
    return {"Column": 1, "Row": row, "Bee": bee, "Level": 9, "Beequip": name, "Potential": f"{stars}/5", "Modifiers": [*bonuses], "Waxes": 0, "WaxKinds": []}


def on(bee):
    return {name: bee[name] for name in ANTLERS}


def trade(state, me="seller", server=None, number=7, online=True, name="Bob", age=1, goods=None, asked=None, offered=False, asks=None):
    """`asked` is whether you answered the listing. That is the buyer, but not when somebody wanted to buy it."""
    goods, asked = goods or (HERS if me == "seller" else HIS), me == "buyer" if asked is None else asked
    about = {name: goods[name] for name in ("item", "about", "amount", "signs", "wants")}
    who = dict(other=99, name=name, username="bob_the_bee", online=online, rep=5)
    return dict(id=number, me=me, asked=asked, state=state, server=server, age=age, **who, offer=goods["id"], offered=offered, asks=asks, **about)


class World:
    """Cloudflare says yes to everything, and Roblox goes where it has to go."""

    def __init__(self, window, patch) -> None:
        self.window, self.trades, self.letters, self.opened = window, window.shop.trades, [], []
        self.no: cloud.NoAnswer | None = None  # when it doesn't
        self.meet = None  # the server that the other one picked already
        self.quiet, self.here, self.arrives = [ONE, TWO], HOME, lambda server: server
        patch.setattr(cloud, "trade", self._trade)
        patch.setattr(servers, "quiet", self._quiet)
        patch.setattr(servers, "here", lambda: self.here)
        patch.setattr(servers, "arrival", lambda *_: self.arrives(self.opened[-1].split("=")[-1]))
        patch.setattr(trades.QDesktopServices, "openUrl", lambda page: self.opened.append(page.toString()))

    def _trade(self, person, letter):
        assert person == ME
        self.letters.append(letter)
        if self.no:
            raise self.no
        return {"id": 1, "server": self.meet or letter.get("server")}

    def _quiet(self):
        if not self.quiet:
            raise servers.NoServer("nothing")
        return self.quiet.pop(0)

    def have(self, *rows):
        """You collect your data, and your account has that too."""
        window = self.window
        window._playing, window._new = True, True
        for row in rows:
            window._on_row(row)
        window._on_finished("done", "", "")
        window.mine.saved = 1
        window.shop._renew()
        window.notice.lines = ()

    def says(self, *trades):
        """What comes over the line."""
        self.window._on_trades(ME, list(trades))
        QApplication.processEvents()

    @property
    def title(self):
        return self.trades.popup.says.title if self.trades.popup.isVisible() else None

    @property
    def buttons(self):
        return [part for part, _, _ in self.trades.popup.says.buttons] if self.trades.popup.isVisible() else []

    def click(self, part):
        card = self.trades.popup
        card.grab()
        where = next(shape for name, shape in reversed(card._spots) if name == part).boundingRect().center()
        QTest.mouseClick(card, Qt.MouseButton.LeftButton, pos=where.toPoint())
        self.settle()

    def settle(self):
        for _ in range(3):
            end = time.monotonic() + 10
            while any(one.name in ("trade", "trip") for one in threading.enumerate()):
                assert time.monotonic() < end
                QApplication.processEvents()
                time.sleep(0.005)
            QApplication.processEvents()


@pytest.fixture
def world(window, monkeypatch):
    here = World(window, monkeypatch)
    window._login = object()
    window._on_logged_in(window._login, ME)
    window._on_market(1, [HIS, HERS], {"99"})
    return here


def written_on(card):
    words = []
    with pytest.MonkeyPatch.context() as patch:
        for place in (cards, popup, market, selling):
            patch.setattr(place, "write", lambda p, text, *_, **__: words.append(text))
        card.grab()
    return words


# ---------------------------------------------------------- the message


def test_somebody_wants_to_buy_something(world):
    assert world.title is None
    world.says(trade("asked"))
    assert world.title == "Bob wants to buy this" and world.buttons == ["yes", "no", "later"]
    words = written_on(world.trades.popup)
    assert words.index("You give:") < words.index("You get:") < words.index("Moai") < words.index("2 Star Signs") < words.index("Kazoo")
    assert {"3 of them", "Bob (@bob_the_bee)", "5"} < set(words)
    world.click("yes")
    assert world.letters == [{"trade": 7, "say": "yes"}]
    world.says(trade("asked", number=8))
    world.click("no")
    assert world.letters[-1] == {"trade": 8, "say": "no"}
    world.says()
    assert world.title is None


def test_it_does_not_take_the_keyboard(world):
    flags = world.trades.popup.windowFlags()
    for one in (Qt.WindowType.WindowDoesNotAcceptFocus, Qt.WindowType.WindowStaysOnTopHint, Qt.WindowType.FramelessWindowHint, Qt.WindowType.Tool):
        assert flags & one == one
    assert world.trades.popup.testAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)


def test_later(world, monkeypatch):
    world.says(trade("asked"))
    world.click("later")
    assert world.title is None and world.letters == []
    world.says(trade("asked"), trade("asked", number=8, name="Eve"))  # but somebody else can ask something
    assert world.title == "Eve wants to buy this"
    world.says(trade("asked"))
    assert world.title is None
    now = time.time()
    monkeypatch.setattr(trades.time, "time", lambda: now + trades.LATER + 1)
    world.trades._clock.timeout.emit()
    assert world.title == "Bob wants to buy this"


def test_not_while_the_macro_plays(world):
    """It looks at the game and clicks in it, so nothing can be on top of that."""
    world.window._go()
    world.says(trade("asked"))
    assert world.title is None
    world.window._on_finished("done", "", "")
    assert world.title == "Bob wants to buy this"


def test_how_it_ended(world):
    for state, title in (("no", "Bob said no"), ("stopped", "Bob stopped the trade"), ("gone", "Reindeer Antlers is gone"), ("done", "The trade is done!")):
        world.says(trade(state, "buyer"))
        assert world.title == title and world.buttons == ["seen"]
        world.click("seen")
        assert world.letters[-1] == {"trade": 7, "say": "seen"} and world.title is None


def test_who_is_not_there(world):
    world.says(trade("yes", online=False))
    assert world.title == "Bob isn't online now" and world.buttons == ["later", "stop"]
    world.click("later")
    assert world.title is None
    world.says(trade("yes"))
    assert world.title == "Meet Bob"
    world.says(trade("asked", "buyer"))  # you only wait then
    assert world.title is None


def test_cloudflare_says_no(world):
    world.says(trade("asked"))
    for why, words in (("gone", "That trade is over"), ("too often", "That goes too fast"), ("", "The Market can't be reached now"), ("something new", "The Market can't be reached now")):
        world.no = cloud.NoAnswer("no", why)
        world.click("yes")
        assert world.window.notice.lines[0] == words and world.title == "Bob wants to buy this"
    world.no = cloud.KeyEnded("no")
    world.click("yes")
    assert world.window.account.person is None and world.title is None


def test_only_one_click(world, monkeypatch):
    wait = threading.Event()
    monkeypatch.setattr(cloud, "trade", lambda person, letter: (world.letters.append(letter), wait.wait(10), {})[2])
    world.says(trade("asked"))
    card = world.trades.popup
    card.grab()
    where = next(shape for name, shape in card._spots if name == "yes").boundingRect().center().toPoint()
    for _ in range(3):
        QTest.mouseClick(card, Qt.MouseButton.LeftButton, pos=where)
        card.grab()
    wait.set()
    world.settle()
    assert len(world.letters) == 1


def test_another_message_while_you_press_a_button(world):
    """That yes isn't for what is there by the time that you let go of it."""
    card = world.trades.popup
    world.says(trade("asked", number=8, name="Eve"))
    card.grab()
    where = next(shape for name, shape in card._spots if name == "yes").boundingRect().center().toPoint()
    QTest.mousePress(card, Qt.MouseButton.LeftButton, pos=where)
    assert world.letters == []  # like every button it waits until you let go
    world.says(trade("asked", number=9))
    card.grab()
    QTest.mouseRelease(card, Qt.MouseButton.LeftButton, pos=where)
    world.settle()
    assert world.title == "Bob wants to buy this" and world.letters == []


def test_something_from_a_newer_version(world):
    world.says(trade("asked", goods={**HERS, "item": "New Sticker"}), {"id": 3}, trade("something else", number=9), trade("asked", number=10))
    assert [one.number for one in world.trades.all] == [9, 10] and world.title == "Bob wants to buy this"


def test_somebody_else_logged_in(world):
    world.says(trade("asked"))
    world.window._on_trades(roblox.Person("99", "Bob", "bob", b"", "his key"), [])  # too late
    assert world.title == "Bob wants to buy this"
    world.window._on_left(ME)
    world.window.account.put(None)
    world.window._save_account()
    assert world.title is None


@pytest.mark.parametrize("scaling", [1.0, 1.5])
@pytest.mark.parametrize("wide, high", [(816, 638), (1920, 1080), (3840, 2160)])
def test_it_is_on_the_game(world, monkeypatch, wide, high, scaling):
    game, places = world.trades.popup._game, []
    monkeypatch.setattr(type(game), "area", lambda self: (0, 0, wide, high))
    monkeypatch.setattr(type(game), "scale", lambda self: scaling)
    monkeypatch.setattr(type(game), "cover", lambda self, window, *place, hidden=True: places.append((place, hidden)))
    much = {**HERS, "item": "x2 Convert Speed Voucher", "wants": [["Peppermint Antennas", 99], ["Kazoo", 1], ["Moai", 2], ["Brown Cub Skin", 5]], "signs": 9999}
    for one in (trade("asked", goods=much, name="A very long name that somebody has"), trade("yes"), trade("no", "buyer")):
        world.says(one)
        (left, top, across, down), hidden = places[-1]
        assert not hidden and left > wide * 0.5 and top >= 0 and left + across <= wide and top + down <= high, places[-1]
        assert abs(down / across - world.trades.popup.room()[1] / 461) < 0.01


# ---------------------------------------------------------- to the same server


def link(server):
    return f"roblox://experiences/start?placeId=1537690962&gameInstanceId={server}"


def test_to_the_same_server_and_back(world):
    world.says(trade("yes", "buyer"))
    assert world.title == "Bob said yes!" and world.opened == []  # only when you click
    world.click("go")
    assert world.letters == [{"trade": 7, "say": "meet", "server": ONE, "was": None}] and world.opened == [link(ONE)]
    world.says(trade("meeting", "buyer", ONE))
    assert world.title == "Trade with Bob" and world.buttons == ["done", "go", "stop"]
    words = written_on(world.trades.popup)
    assert words.index("Reindeer Antlers") < words.index("10 Star Signs") and "You give:" in words
    world.click("done")
    assert world.letters[-1] == {"trade": 7, "say": "done"}
    world.says()
    assert world.title == "The trade is done!" and world.buttons == ["back", "stay"]
    world.click("back")
    assert world.opened == [link(ONE), link(HOME)] and world.title is None


def test_the_other_one_was_first(world):
    world.says(trade("meeting", server=TWO))
    assert world.title == "Bob is waiting for you"
    world.click("go")
    assert world.letters == [] and world.opened == [link(TWO)] and world.title == "Trade with Bob"
    world.says(trade("stopped"))
    assert world.title == "Bob stopped the trade"
    world.click("seen")
    world.says()
    assert world.title == "Back to your own server?"
    world.click("stay")
    assert world.title is None and len(world.opened) == 1


def test_the_way_back_does_not_wait_forever(world, monkeypatch):
    """Because then you wouldn't see it when somebody wants something else."""
    world.says(trade("meeting", server=TWO))
    world.click("go")
    world.says(trade("asked", number=8, name="Eve"))
    assert world.title == "Back to your own server?"
    now = time.time()
    monkeypatch.setattr(trades.time, "time", lambda: now + trades.BACK + 1)
    world.trades._clock.timeout.emit()
    assert world.title == "Eve wants to buy this" and len(world.opened) == 1


def test_both_at_the_same_moment(world):
    world.meet = TWO
    world.says(trade("yes"))
    world.click("go")
    assert world.letters[0]["server"] == ONE and world.opened == [link(TWO)]  # the other one was a bit faster


def test_roblox_goes_somewhere_else(world):
    world.arrives = lambda server: HOME[::-1]
    world.says(trade("yes"))
    world.click("go")  # you picked it, so the other one comes to where you are
    assert world.letters[1:] == [{"trade": 7, "say": "meet", "server": HOME[::-1], "was": ONE}] and world.title == "Trade with Bob"
    world.says(trade("meeting", server=HOME[::-1]))
    assert world.title == "Trade with Bob"

    world.says()
    world.click("stay")
    world.says(trade("meeting", server=TWO, number=8))
    world.click("go")
    assert world.title == "You're not in the server of Bob" and world.buttons == ["go", "stop"]
    world.arrives = lambda server: server
    world.click("go")
    assert world.opened[-2:] == [link(TWO), link(TWO)] and world.title == "Trade with Bob"
    world.says(trade("meeting", server=ONE, number=8))  # Bob is in another one after all
    assert world.title == "You're not in the server of Bob"


def test_that_server_is_gone(world):
    world.arrives = lambda server: "" if server == ONE else server
    world.says(trade("yes"))
    world.click("go")
    world.says(trade("meeting", server=ONE))
    assert world.title == "Roblox didn't open that server"
    world.click("go")
    assert world.letters[-1] == {"trade": 7, "say": "meet", "server": TWO, "was": ONE} and world.opened[-1] == link(TWO) and world.title == "Trade with Bob"


def test_roblox_is_slow(world, monkeypatch):
    """It updates itself first, for example. Then it can still come after HiveHub gave up."""
    there, looks = threading.Event(), []

    def arrival(after, seconds, wanted):
        looks.append(seconds)
        return "" if len(looks) == 1 else (there.wait(10), ONE)[1]

    monkeypatch.setattr(servers, "arrival", arrival)
    world.says(trade("yes"))
    world.trades.say(world.trades.all[0], "go")
    for _ in range(300):
        QApplication.processEvents()
        time.sleep(0.002)
    assert world.title == "Roblox didn't open that server" and world.buttons == ["go", "stop"]
    there.set()
    world.settle()
    assert world.title == "Trade with Bob" and looks == [trades.PATIENCE, trades.LATE] and world.opened == [link(ONE)]


def test_an_old_meeting(world):
    """By now that server can be closed."""
    world.says(trade("meeting", server=TWO, age=2000))
    world.click("go")
    assert world.letters == [{"trade": 7, "say": "meet", "server": ONE, "was": TWO}] and world.opened == [link(ONE)]


def test_roblox_does_not_give_its_servers(world):
    world.quiet = []
    world.says(trade("yes"))
    world.click("go")
    assert world.title == "Roblox didn't give its servers" and world.opened == []
    world.quiet, world.no = [ONE, TWO], cloud.NoAnswer("no", "")
    world.click("go")
    assert world.title == "The Market can't be reached now" and world.opened == []
    world.no = None
    world.click("go")
    assert world.title == "Trade with Bob" and world.opened == [link(TWO)]


def test_without_the_logs_of_roblox(world):
    world.here, world.arrives = "", lambda server: None
    world.says(trade("yes"))
    world.click("go")
    assert world.title == "Trade with Bob"
    world.says()
    assert world.title is None  # there is nowhere to go back to


def test_stopping_on_the_way(world, monkeypatch):
    wait = threading.Event()
    monkeypatch.setattr(servers, "arrival", lambda after, seconds, wanted: (wait.wait(10), ONE)[1])
    world.says(trade("yes"))
    world.trades.say(world.trades.all[0], "go")
    for _ in range(300):
        QApplication.processEvents()
        time.sleep(0.002)
    assert world.title == "Opening Roblox\u2026" and world.buttons == ["stop"]
    world.says(trade("stopped"))
    wait.set()
    world.settle()
    assert world.title == "Bob stopped the trade"


def test_stopping_before_there_is_a_server(world, monkeypatch):
    wait = threading.Event()
    monkeypatch.setattr(servers, "quiet", lambda: (wait.wait(10), ONE)[1])
    world.says(trade("yes"))
    world.trades.say(world.trades.all[0], "go")
    world.trades.say(world.trades.all[0], "stop")
    world.says()
    wait.set()
    world.settle()
    assert world.letters == [{"trade": 7, "say": "stop"}] and world.opened == [] and world.title is None


def test_hivehub_starts_again_in_the_middle_of_it(world):
    world.here = ONE
    world.says(trade("meeting", server=ONE))
    assert world.title == "Trade with Bob"


# ---------------------------------------------------------- the listings in the Market


def open_page(world, inside, name="", buying=False):
    """One of the tabs of the Market, with the listings of this. Gives the grid with those."""
    window = world.window
    window.tabs.go(3)
    window.shop.section.tabs.go(inside)
    page = window.shop.pages[inside]
    if inside == 2:  # your own
        return page.grid
    page.listings.kinds.go(int(buying))
    page.open(next((one for one in page.grid.items if getattr(one, "sticker", one).name == name), None))
    return page.listings.grid


def parts_of(grid, at=0):
    box = grid.places[at]
    return dict(grid.cards.parts(grid.items[at], box.width(), box.height()))


def press(world, grid, part, at=0):
    """Click this button of a listing."""
    where = parts_of(grid, at)[part].center() + grid.places[at].topLeft() - QPointF(0, grid.verticalScrollBar().value())
    QTest.mouseClick(grid.viewport(), Qt.MouseButton.LeftButton, pos=where.toPoint())
    world.settle()


def test_buying(world, monkeypatch):
    world.have(SIGNS)
    window, grid = world.window, open_page(world, 1, "Reindeer Antlers")
    assert grid.items[0].offer.online and set(parts_of(grid)) == {"buy", "offer", "profile"}
    press(world, grid, "buy")
    assert world.letters == [{"offer": 1, "amount": 1, "signs": 10, "wants": []}] and window.notice.lines[0] == "Bob gets a message now"
    world.says(trade("asked", "buyer"))
    assert set(parts_of(grid)) == {"stop", "profile"}  # and next to that it says that you wait
    press(world, grid, "stop")
    assert world.letters[-1] == {"trade": 7, "say": "stop"}
    world.says(trade("yes", "buyer"))
    press(world, grid, "go")
    assert world.opened == [link(ONE)]
    world.says()
    window._on_market(2, [HIS | {"signs": 11}, HERS], set())  # another price, and he closed HiveHub
    assert set(parts_of(grid)) == {"buy", "offer", "profile"} and grid.items[0].offer.signs == 11 and not grid.items[0].offer.online
    press(world, grid, "buy")
    assert world.letters[-1]["signs"] == 11 and window.notice.lines[0] == "Bob isn't online now"
    looked = []
    monkeypatch.setattr(cloud, "look", lambda version, tell, key="": looked.append(bool(key)))
    for why, words in (("sold", "That isn't in the Market anymore"), ("changed", "The price is different now"), ("said no", "You heard no already"), ("too many", "You're waiting for 10 people already")):
        world.no = cloud.NoAnswer("no", why)
        press(world, grid, "buy")
        assert window.notice.lines[0] == words
    assert looked == [True] * 4  # it can be old what you see, so it asks for what is there now


def test_only_what_you_can_pay(world):
    """Buy only works when you have what they ask, and enough of it."""
    window = world.window
    good = {"Potential": "4/5", "Modifiers": ["+25% Convert Amount"]}
    listed = [offer(1, "Lei", 12, about=ANTLERS), offer(3, "Lei", 13, about=ANTLERS), offer(4, "Lei", 0, [("Moai", 3)], about=ANTLERS), offer(5, "Lei", 2, [("Moai", 4), ("Kazoo", 1, good)], about=ANTLERS)]
    window._on_market(2, listed, set())
    lacks = lambda: {row.offer.number: row.lacks for row in open_page(world, 1, "Lei").items}
    works = lambda: {row.offer.number for i, row in enumerate(grid.items) if "buy" in parts_of(grid, i)}
    grid = open_page(world, 1, "Lei")
    assert works() == {1, 3, 4, 5} and not any(lacks().values())  # nobody knows what you have
    press(world, grid, "buy")
    assert window.notice.lines == ("Press Inspect hive first", "Then HiveHub knows what you have.") and world.letters == []
    world.have(SIGNS, wear(1, "Kazoo", 4, "+24% Convert Amount"))
    assert lacks() == {1: (), 3: (0,), 4: (), 5: (1, 2)} and works() == {1, 4} and all("offer" in parts_of(grid, i) for i in range(4))
    window.grab()
    world.have(SIGNS | {"Book": {"Moai": 4, "Leo Star Sign": 2}}, wear(1, "Kazoo", 4, "+25% Convert Amount"))
    assert lacks() == {1: (0,), 3: (0,), 4: (), 5: ()} and works() == {4, 5}
    at = next(i for i, row in enumerate(grid.items) if row.offer.number == 5)
    press(world, grid, "buy", at)
    assert world.letters == [{"offer": 5, "amount": 1, "signs": 2, "wants": [["Moai", 4], ["Kazoo", 1, good]], "bees": [[1, 1]]}]
    world.have({"Book": {}, "Stack": {}}, wear(1, "Lei", 5))
    window._account = None
    window._on_market(3, [offer(6, "Moai", 1, buying=True), offer(7, "Lei", 1, buying=True, about=good), offer(8, "Lei", 1, buying=True)], set())
    assert set(parts_of(open_page(world, 0, "Moai", buying=True))) == {"profile"}  # you can't sell what you don't have
    grid = open_page(world, 1, "Lei", buying=True)
    assert [("sell" in parts_of(grid, i)) for i in (0, 1)] == [False, True]


def test_which_beequip_you_give(world):
    """When they ask for a beequip and you have more than one that is good enough."""
    window = world.window
    asks = [("Kazoo", 1, {"Potential": "3/5"}), ("Moai", 1), ("Kazoo", 1)]
    window._on_market(2, [offer(1, "Moai", 1, asks)], {"99"})
    world.have(SIGNS, wear(1, "Kazoo", 1), wear(2, "Kazoo", 4, bee="Shy"), wear(3, "Kazoo", 5, bee="Rage"))
    grid = open_page(world, 0, "Moai")
    press(world, grid, "buy")
    choosing = window.shop._choosing[window.shop.pages[0]]
    bees = lambda: [own.one.bee for own in choosing.grid.items]
    assert choosing.isVisible() and bees() == ["Shy", "Rage"] and choosing.grid.bars[0][1].name == "Which Kazoo do you give?" and world.letters == []
    press(world, choosing.grid, "this", bees().index("Rage"))
    assert choosing.isVisible() and bees() == ["Rad", "Shy"]
    window.grab()
    press(world, choosing.grid, "this", bees().index("Rad"))
    assert not choosing.isVisible() and grid.isVisible() and world.letters[-1]["bees"] == [[1, 3], [1, 1]]
    press(world, grid, "buy")
    choosing.back.click()
    assert not choosing.isVisible() and len(world.letters) == 1
    world.have(SIGNS, wear(1, "Kazoo", 1), wear(2, "Kazoo", 4, bee="Shy"))
    press(world, grid, "buy")  # now there is nothing to choose
    assert world.letters[-1]["bees"] == [[1, 2], [1, 1]] and window.notice.lines[0] == "Bob gets a message now"


def test_making_an_offer(world):
    """You offer something else than what they ask."""
    window = world.window
    rest = HERS, offer(3, "Moai", 9, [("Lei", 1)], amount=2)
    window._on_market(2, [HIS, *rest], {"99"})
    grid = open_page(world, 1, "Reindeer Antlers")
    press(world, grid, "offer")
    assert window.notice.lines[0] == "Press Inspect hive first"
    world.have(SIGNS, wear(1, "Kazoo", 3, "+Ability: Melody"))
    press(world, grid, "offer")
    page = window.shop.pages[1]
    form = window.shop._selling[page]
    words = written_on(form.card)
    assert {"Make an offer", "Reindeer Antlers", "2 bonuses, 0 waxes used", "Bob asks: 10 Star Signs", "What do you offer for it?", "You have 12", "Bob gets a message, and says yes or no."} < set(words)
    assert form.heading == "Click what you offer for it" and sorted(one.name for one in form.grid.items) == ["Aries Star Sign", "Kazoo", "Leo Star Sign", "Moai"]
    assert not {"sell", "kind:0", "other"} & {name for name, _ in form.card._spots}

    def click(part):
        form.card.grab()
        where = next(shape for name, shape in reversed(form.card._spots) if name == part).boundingRect().center()
        QTest.mouseClick(form.card, Qt.MouseButton.LeftButton, pos=where.toPoint())
        world.settle()

    for _ in range(7):
        click("+signs")
    form._on_thing(next(one for one in form.grid.items if one.name == "Kazoo"))
    form._on_thing(next(one for one in form.grid.items if one.name == "Moai"))
    window.grab()
    world.no = cloud.NoAnswer("no", "changed")
    click("sell")
    assert window.notice.lines[0] == "The price is different now" and form.isVisible() and not form.busy and form.sale.signs == 7  # you don't lose it
    world.no = None
    window._on_market(3, [HIS | {"signs": 12}, *rest], {"99"})  # and here comes that other price
    assert form.sale.offer.signs == 12 and form.sale.signs == 7
    click("sell")
    gives = {"signs": 7, "wants": [["Kazoo", 1, [1, 1]], ["Moai", 1]]}
    assert world.letters[-1] == {"offer": 1, "amount": 1, "signs": 12, "wants": [], "gives": gives}
    assert not form.isVisible() and grid.isVisible() and window.notice.lines[0] == "Bob gets a message now"
    mine = {**HIS, "signs": 7, "wants": [["Kazoo", 1, on(wear(1, "Kazoo", 3, "+Ability: Melody"))]]}
    world.says(trade("asked", "buyer", goods=mine, offered=True))
    assert set(parts_of(grid)) == {"stop", "profile"}
    world.says(trade("no", "buyer", goods=mine, offered=True))
    assert world.title == "Bob said no" and world.trades.popup.says.words == "You can't buy Reindeer Antlers for that now. Try another offer."
    press(world, open_page(world, 0, "Moai"), "offer", 1)
    assert {"2 of them", "Bob asks: 9 Star Signs, Lei"} < set(written_on(window.shop._selling[window.shop.pages[0]].card))


def test_somebody_makes_you_an_offer(world, monkeypatch):
    """You see everything that is on what they give, and the price that you asked with a line through it."""
    kazoo = on(wear(1, "Kazoo", 3, "+27% Convert Amount", "-50% Energy"))
    offered = {**offer(2, "Reindeer Antlers", 4, [("Kazoo", 1, kazoo), ("Moai", 2)], 4815, "Zoë", about=ANTLERS)}
    asks = {"signs": 10, "wants": [["Moai", 3], ["Kazoo", 1, {"Potential": "4/5"}]]}
    lines = []
    monkeypatch.setattr(popup.Popup, "THROUGH", property(lambda self: lines.append("line") or "red"))
    world.says(trade("asked", goods=offered, offered=True, asks=asks))
    assert world.title == "Bob made you an offer" and world.buttons == ["yes", "no", "later"]
    lines.clear()
    words = written_on(world.trades.popup)
    order = ["You give:", "You get:", "Reindeer Antlers", "10 Star Signs", "3x Moai", "4", "+", "Kazoo", "4 Star Signs", "3", "Kazoo", "2x Moai"]
    order += ["Reindeer Antlers", "+13% Convert Amount", "Kazoo", "+27% Convert Amount", "-50% Energy", "Yes"]
    at = -1
    for one in order:
        at = words.index(one, at + 1)
    assert len(lines) == 3
    high = world.trades.popup.room()[1]
    world.says(trade("asked", goods=offered, offered=True))  # it isn't in the Market anymore
    assert "10 Star Signs" not in written_on(world.trades.popup) and world.trades.popup.room()[1] < high
    world.click("yes")
    world.says(trade("yes", goods=offered, offered=True, asks=asks))
    assert world.title == "Meet Bob" and "10 Star Signs" not in written_on(world.trades.popup)


def test_buying_without_logging_in(world):
    window = world.window
    window.account.put(None)
    window._save_account()
    window._on_market(2, [HIS, offer(3, "Moai", 5, buying=True)], set())
    for inside, name, buying, part in ((1, "Reindeer Antlers", False, "buy"), (1, "Reindeer Antlers", False, "offer"), (0, "Moai", True, "sell")):
        press(world, open_page(world, inside, name, buying), part)
        assert window.notice.lines[0] == "Log in first" and world.letters == []
        window.notice.lines = ()


def test_selling_what_somebody_wants(world):
    window = world.window
    world.have(wear(1, "Warm Scarf", 1, "+26% Energy"), wear(2, "Warm Scarf", 4, "+20% Energy", bee="Rage"), wear(3, "Snowglobe", 3), {"Book": {"Moai": 3}, "Stack": {}})
    want = [offer(3, "Moai", 5, buying=True, amount=2), offer(4, "Moai", 9, buying=True, amount=4), offer(5, "Red X", 1, buying=True), offer(6, "Warm Scarf", 7, buying=True),
            offer(7, "Warm Scarf", 9, buying=True, about={"Potential": "4/5"}), offer(8, "Snowglobe", 2, buying=True, about={"Potential": "4/5"}),
            offer(9, "Warm Scarf", 3, buying=True, about={"Modifiers": ["+21% Energy"]})]  # fmt: skip
    window._on_market(2, want, {"99"})
    said = lambda: window.notice.lines[0]
    grid = open_page(world, 0, "Moai", buying=True)
    assert [row.offer.number for row in grid.items] == [4, 3] and set(parts_of(grid, 0)) == {"profile"}  # 4 of them is too many
    press(world, grid, "sell", 1)
    assert world.letters == [{"offer": 3, "amount": 2, "signs": 5, "wants": []}] and said() == "Bob gets a message now"
    assert set(parts_of(open_page(world, 0, "Red X", buying=True))) == set(parts_of(open_page(world, 1, "Snowglobe", buying=True))) == {"profile"}

    grid = open_page(world, 1, "Warm Scarf", buying=True)
    assert [row.offer.number for row in grid.items] == [7, 6, 9]
    press(world, grid, "sell", 0)  # only one of them has 4 stars
    assert world.letters[-1] == {"offer": 7, "amount": 1, "signs": 9, "wants": [], "bee": [1, 2]}
    press(world, grid, "sell", 2)  # and only the other one has that much energy
    assert world.letters[-1]["bee"] == [1, 1] and world.letters[-1]["offer"] == 9
    press(world, grid, "sell", 1)
    choosing = window.shop._choosing[window.shop.pages[1]]
    assert choosing.isVisible() and sorted(own.one.bee for own in choosing.grid.items) == ["Rad", "Rage"] and len(world.letters) == 3
    press(world, choosing.grid, "this", next(i for i, own in enumerate(choosing.grid.items) if own.one.bee == "Rad"))
    assert world.letters[-1] == {"offer": 6, "amount": 1, "signs": 7, "wants": [], "bee": [1, 1]} and not choosing.isVisible() and grid.isVisible()
    world.no = cloud.NoAnswer("no", "too few stars")
    press(world, grid, "sell", 0)
    assert said() == "That one isn't good enough"
    world.says(trade("yes", "seller", goods=want[3], asked=True))
    assert world.title == "Bob said yes!" and set(parts_of(grid, 1)) == {"go", "stop", "profile"} and set(parts_of(grid, 0)) == {"sell", "profile"}


def test_somebody_sells_you_what_you_want(world):
    """You see which one it is before you say yes."""
    wanted = offer(3, "Reindeer Antlers", 8, seller=4815, name="Zoë", buying=True, about=ANTLERS)
    world.says(trade("asked", "buyer", goods=wanted, asked=False))
    assert world.title == "Bob wants to sell you this" and world.buttons == ["yes", "no", "later"]
    words = written_on(world.trades.popup)
    assert words.index("You give:") < words.index("You get:") < words.index("Reindeer Antlers") < words.index("8 Star Signs") and {"+13% Convert Amount", "+Ability: Focus"} < set(words)
    world.says(trade("yes", "buyer", goods=wanted, asked=False))
    assert world.title == "Meet Bob"
    for state, words in (("no", "You can't sell Reindeer Antlers for that now."), ("gone", "Bob doesn't want it anymore.")):
        world.says(trade(state, "seller", goods=wanted, asked=True))
        assert words in world.trades.popup.says.words


def test_trying_it_with_yourself(world):
    """You see both sides then, one after the other."""
    window = world.window
    window._on_market(2, [HIS, HERS, offer(3, "Moai", 4, seller=4815, name="Zoë", buying=True)], {"99"})
    grid = open_page(world, 2)
    assert set(parts_of(grid)) == {"change", "out", "try", "offer"} and set(parts_of(grid, 1)) == {"change", "out", "try"}
    world.have({"Book": {"Red X": 1}, "Stack": {}})
    press(world, grid, "try")  # for this you don't have to have the price
    assert window.notice.lines[0] == "Zoë gets a message now"  # you are there
    press(world, grid, "try", 1)
    assert window.notice.lines[0] == "You don't have that"
    press(world, grid, "offer")
    form = window.shop._selling[window.shop.pages[2]]
    assert form.isVisible() and form.sale.offer.number == 2
    form.leave()
    both = lambda state, server=None: [trade(state, me, server, name="Zoë", goods=HERS) for me in ("seller", "buyer")]
    world.says(*both("asked"))
    assert world.title == "Zoë wants to buy this" and set(parts_of(grid)) == {"change", "out", "stop"}
    world.click("yes")
    world.says(*both("yes"))
    world.click("go")
    world.says(*both("meeting", ONE))
    assert world.title == "Trade with Zoë"
    world.click("done")
    world.says(*both("done"))
    assert world.title == "The trade is done!" and world.buttons == ["seen"]


def test_after_a_trade_the_graph_is_new(world, monkeypatch):
    """Because that trade is in it now."""
    asked = []
    monkeypatch.setattr(cloud, "prices", lambda item, tell, key="": asked.append((item, bool(key))))
    world.says(trade("meeting", "buyer", ONE))
    open_page(world, 1, "Reindeer Antlers")
    world.says(trade("meeting", "buyer", TWO))
    assert asked == [("Reindeer Antlers", False)]
    world.says(trade("done", "buyer"))
    assert asked[1:] == [("Reindeer Antlers", True)]  # and not the answer that everybody gets for a minute


def test_what_you_sold_is_not_lost(world):
    """When the buyer says that it's done, your offer goes away. That isn't because you don't have it anymore."""
    world.says(trade("meeting", server=ONE))
    world.window.notice.lines = ()
    world.window._on_market(2, [HIS], set())
    assert world.window.notice.lines == ()


# ---------------------------------------------------------- the line


class Wire:
    """One end of a line that says these things, and then what is in `after`."""

    def __init__(self, said, after) -> None:
        self.said, self.after, self.sent, self.closed, self.sock = list(said), after, [], threading.Event(), self

    def settimeout(self, seconds):
        self.seconds = seconds

    def recv(self):
        if self.said:
            one = self.said.pop(0)
            if isinstance(one, Exception):
                raise one
            return one
        self.after.wait(5)
        raise websocket.WebSocketConnectionClosedException("gone")

    def send(self, words):
        self.sent.append(words)

    def send_close(self):
        self.sent.append("bye")

    def shutdown(self, *_):
        self.closed.set()


@pytest.fixture
def phone(monkeypatch):
    """Gives a line that says this, and one after that for the next time, and so on. Without more of them there is no internet."""
    here = type("Phone", (), {})()
    here.wires, here.asked, here.told, here.after = [], [], [], threading.Event()
    monkeypatch.setattr(line._Talk, "AGAIN", 0.01)
    monkeypatch.setattr(cloud, "ADDRESS", "https://hivehub.test")

    def call(address, key, _):
        here.asked.append((address, key))
        if not here.wires:
            raise OSError("no internet")
        wire = here.wires.pop(0)
        if isinstance(wire, Exception):
            raise wire
        return wire

    monkeypatch.setattr(line, "dial", call)
    here.line = line.Line(lambda name, **about: here.told.append((name, about)))
    here.call = lambda person: FOLLOW(here.line, person)

    def wait(true):
        end = time.monotonic() + 10
        while not true():
            assert time.monotonic() < end, here.told
            time.sleep(0.005)

    here.wait = wait
    yield here
    here.after.set()
    here.line.hang_up()
    here.wait(lambda: not any(one.name == "line" for one in threading.enumerate()))


def test_the_line(phone):
    late = websocket.WebSocketTimeoutException("quiet")
    first = Wire(['{"trades": []}', late, "pong", '{"something": "from later"}', json.dumps({"trades": [trade("asked")]}), late, late], phone.after)
    second = Wire(['{"trades": []}', "", '{"trades": [1]}'], phone.after)
    phone.wires = [first, OSError("no internet"), second]
    phone.call(ME)
    phone.call(ME._replace(picture=b"new"))  # that's the same line
    phone.wait(lambda: len(phone.told) == 3 and len(phone.asked) > 3)
    assert phone.asked[0] == (f"https://hivehub.test/line?version={files.version()[0]}", "my key")
    assert [(name, len(about["trades"])) for name, about in phone.told] == [("trades", 0), ("trades", 1), ("trades", 0)] and phone.told[0][1]["person"] == ME
    assert first.sent == ["ping", "ping", "bye"] and first.closed.is_set() and second.closed.is_set()  # after the second one nobody answered


def test_the_line_says_that_there_is_a_new_version(phone):
    phone.wires = [Wire(['{"trades": []}', '{"newest": {"version": "0.40"}}', '{"trades": []}'], phone.after)]
    phone.call(ME)
    phone.wait(lambda: len(phone.told) == 3)
    assert phone.told[1] == ("newest", {"said": {"version": "0.40"}}) and [name for name, _ in phone.told[::2]] == ["trades", "trades"]


def test_the_line_after_you_logged_out(phone):
    wire = Wire(['{"trades": []}'], phone.after)
    phone.wires = [wire]
    phone.call(ME)
    phone.wait(lambda: phone.told)
    phone.call(None)
    assert wire.sent == ["bye"] and wire.closed.is_set()
    phone.after.set()
    phone.wait(lambda: not any(one.name == "line" for one in threading.enumerate()))
    assert len(phone.asked) == 1


def test_the_line_does_not_take_your_key(phone):
    phone.wires = [websocket.WebSocketBadStatusException("no", 500), websocket.WebSocketBadStatusException("no", 401)]
    phone.call(ME)
    phone.wait(lambda: phone.told)
    assert phone.told == [("key_ended", {"person": ME})] and len(phone.asked) == 2


# ---------------------------------------------------------- the servers of the game

LOG = """2026-12-24T20:30:44.100Z,100.1,1a00,6,Warning [FLog::Output] Tray NoReload receiving deeplink
2026-12-24T20:30:45.500Z,101.5,2b00,6 [FLog::Output] ! Joining game '{}' place {} at 10.0.0.1
2026-12-24T20:30:45.500Z,101.5,2b00,6 [FLog::GameJoinLoadTime] Report game_join_loadtime: placeid:1537690962
"""
LEFT = "2026-12-24T20:31:28.600Z,144.6,1a00,6 [FLog::SingleSurfaceApp] leaveUGCGameInternal\n"


@pytest.fixture
def logs(tmp_path, monkeypatch):
    monkeypatch.setattr(servers, "LOGS", tmp_path)
    return lambda name, *texts: (tmp_path / f"0.751.0.1_{name}_last.log").write_text("".join(texts), encoding="utf-8")


def test_where_you_are(logs):
    assert servers.here() == "" and servers.last_visit() is None
    logs("20261224T190000Z_Player_AAAA1", LOG.format(TWO, servers.GAME), LEFT, LOG.format(ONE, servers.GAME))
    logs("20261224T190001Z_Player_BBBB1_CrashHandler", LOG.format(TWO, servers.GAME))
    logs("20261224T203044Z_Player_AAAA2", "nothing about a server\n")
    visit = servers.last_visit()
    assert visit == (ONE, 1798144245, False) and servers.here() == ONE
    logs("20261224T203130Z_Player_AAAA3", LOG.format(TWO, servers.GAME).replace("T20:30", "T19:10"))  # that was before
    assert servers.here() == ONE
    logs("20261224T190000Z_Player_AAAA1", LOG.format(ONE, servers.GAME), LEFT)
    assert servers.here() == "" and servers.last_visit().over
    logs("20261224T210000Z_Player_AAAA4", LOG.format(TWO, 920587237).replace("T20:30", "T21:10"))  # another game
    assert servers.last_visit() is None and servers.here() == ""


def test_arriving(logs, tmp_path, monkeypatch):
    after = 1798144244
    logs("20261224T190000Z_Player_AAAA1", LOG.format(TWO, servers.GAME).replace("T20:30", "T19:55"))
    timer = threading.Timer(0.3, lambda: logs("20261224T203130Z_Player_AAAA3", LOG.format(ONE, servers.GAME)))
    timer.start()
    assert servers.arrival(after, 5, lambda: True) == ONE
    assert servers.arrival(after + 60, 0.1, lambda: True) == "" and servers.arrival(after + 60, 5, lambda: False) == ""
    monkeypatch.setattr(servers, "LOGS", tmp_path / "nothing")
    assert servers.arrival(after, 5, lambda: True) is None


def test_a_server_with_room(monkeypatch):
    server = lambda name, playing: {"id": name, "maxPlayers": 6, "playing": playing}
    said = {"data": [server("full", 6), server("four", 4), server("three", 3), server("one", 1), {"id": "empty", "maxPlayers": 6}]}
    monkeypatch.setattr(servers, "AGAIN", (0, 0))
    monkeypatch.setattr(servers, "ask", lambda address: io.BytesIO(json.dumps(said).encode()))
    assert {servers.quiet() for _ in range(200)} == {"three", "one", "empty"}
    for wrong in ({"data": []}, {}, [], {"data": [server("full", 6)]}, {"errors": [{"code": 0}]}):
        said = wrong
        with pytest.raises(servers.NoServer):
            servers.quiet()

    asked = []

    def busy(address):
        asked.append(address)
        if len(asked) % 4 == 0:
            return io.BytesIO(b'{"data": [{"id": "one", "maxPlayers": 6}]}')
        raise OSError("too many requests")

    monkeypatch.setattr(servers, "ask", busy)
    with pytest.raises(servers.NoServer):
        servers.quiet()
    assert len(asked) == 3 and servers.quiet() == "one"
    asked += ["one more"]
    assert servers.quiet() == "one" and len(asked) == 8  # it was only busy for a moment
