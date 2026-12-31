"""The beequips that no bee wears. It plays the real macro in a pretend list and in a pretend world, with a clock of their own, so that
it doesn't have to wait."""
import threading
import time

import numpy as np
import pytest

from hivehub import files
from hivehub.macro import Macro
from hivehub.tools import Line, Tools

LEAF, MINT, BETWEEN, PALE, CROSS = (113, 209, 164), (138, 255, 201), (110, 169, 142), (210, 230, 243), (252, 75, 60)
TOP = 169  # how high the list starts, in a window of 1920 x 1080
MACRO = files.built_in().split("# ---------- what it does")[0]


class Pretend:
    """The window and its clock."""

    in_front = find = bring_to_front = lambda self: True
    stop_key_pressed = mouse_up = let_go = close = lambda self: None
    area = lambda self: (0, 0, 1920, 1080)
    scale = lambda self: 1.0
    now = 100.0

    def clock(self):
        return self.now

    def wait(self, seconds):
        time.sleep(0)
        self.now += max(0.0002, seconds)

    def play(self, question, **instead):
        """What the macro adds when it does this."""
        found = {}
        tools = Tools(self, self, None, threading.Event(), lambda name, **details: found.update(details.get("values", {})))
        for name, other in (dict(clock=self.clock, wait=self.wait) | instead).items():
            setattr(tools, name, other)
        Macro(f"{MACRO}\ncombos, seen = None, {{}}\n{question}\n", Tools.names()).play(tools.words(), lambda: None, tools.close)
        assert not tools.mishaps
        return found


# ---------------------------------------------------------- the Beequip Case, and the list of the Beequip Storage


class Shown(Pretend):
    """One of those lists. `all_` are [name, what is on it, whether a bee wears it], `head` is how high the part above them is, `stays`
    whether that part doesn't scroll, `to_top` whether the list starts at the top again after you looked at one of them, `late` how long
    it takes until they are there, and `over` the colour at the top of the screen of one of them."""

    def __init__(self, all_, head=100, stays=False, to_top=False, late=0.0, deaf=0, over=PALE):
        self.all, self.head, self.stays, self.to_top, self.late, self.deaf, self.over = all_, head, stays, to_top, late, deaf, over
        self.words = ["Equipped", *sorted({name for name, *_ in all_})]
        self.open, self.at, self.one, self.mouse, self.clicks, self.since = True, 0, None, (0, 0), [], self.now
        self.view, self.wheel = 1080 - TOP - 67, 0
        self.lowest = max(0, head + 90 * len(all_) - self.view)

    def move_mouse(self, x, y):
        self.mouse = x, y

    def scroll(self, up):
        assert self.one is None and self.mouse[0] < 306 and self.mouse[1] > TOP, "the mouse isn't on the list"
        self.at = min(self.lowest, max(0, self.at - 70 * up))

    def mouse_down(self):
        x, y = self.mouse
        cross = 268 < x < 300 and 177 < y < 207
        if self.deaf and len(self.clicks) % self.deaf == self.deaf - 1:
            self.clicks.append("the game missed it")
        elif self.one is not None:
            self.clicks.append("X" if cross else "somewhere on a beequip")
            if cross:
                self.one, self.at = None, 0 if self.to_top else self.at
        elif cross and (self.stays or self.at == 0):
            self.clicks.append("X of the list")
            self.open = False
        else:
            number, below = divmod(y - TOP - self.head + self.at, 90)
            hit = 0 <= number < len(self.all) and 10 < below < 70 and 13 < x < 67  # on its icon, because the name does nothing
            self.clicks.append(self.all[int(number)][1] if hit else "beside it")
            self.one = int(number) if hit else None

    def picture(self, x, y, wide, high):
        self.now += 1 / 60
        pixels = np.full((high, wide, 3), (200, 180, 90), np.uint8)

        def box(left, top, w, h, colour, words="", least=TOP):
            top, end, left = max(top, least) - y, top + h - y, left - x
            pixels[max(0, top) : max(0, end), max(0, left) : max(0, left + w)] = colour[::-1]
            if words:  # every text has its own colour, so that nothing has to be read
                box(left + x + 30, top + y + 6, min(100, w - 30), h - 11, (0, 30 * self.words.index(words) + 20, 200), least=least)

        if self.one is not None:
            name, about, _ = self.all[self.one]
            box(0, TOP, 320, 900, (168, 184, 195))
            box(0, TOP, 320, 45, self.over, name)
            box(268, 177, 32, 30, CROSS)
            box(50, 400, 80, 80, (about, 250, 0))
        elif self.open:
            box(0, TOP, 320, self.view, BETWEEN)
            for i, (name, _, worn) in enumerate(self.all if self.now > self.since + self.late else ()):
                top, least = TOP + self.head + 90 * i - self.at, TOP + self.head * self.stays
                box(0, top, 96, 80, LEAF, least=least)
                box(96, top, 224, 32, MINT, name, least)
                box(96, top + 32, 224, 48, (123, 227, 179), least=least)
                if worn:
                    box(8, top + 52, 80, 22, (255, 255, 255), "Equipped", least)
            top = TOP - self.at * (not self.stays)
            box(0, top, 320, 45, MINT)
            box(268, top + 8, 32, 30, CROSS)
        return pixels

    def line(self, picture, sure=False):
        found = picture.pixels[(picture.pixels[:, :, 2] == 0) & (picture.pixels[:, :, 0] == 200)]
        return self.words[int(found[0][1]) // 30] if len(found) else ""

    def read(self, picture, shortest=0, longest=99999):
        there = self.open and self.one is None and (self.stays or self.at == 0)
        return [Line("Slots Used:", 27, 225, 90, 20), Line(f"{len(self.all)} / 100", 126, 225, 50, 20)] if there else []

    def look_at_all(self):
        read = "def read_beequip(p):\n    return dict([[name, colour(p, 90, 440)[0]] for name in ['level', 'color', 'limit', 'stars', 'tag', 'bonuses', 'waxes', 'kinds']])\n"
        found = self.play(f"{read}found, right = beequips_in_list('here', lambda: False)\nadd(Found=found, Right=right)\nclose_side_panel()".replace("found, right", f"wheel = {self.wheel}\nfound, right", 1), line=self.line, read=self.read)
        return [(one["Beequip"], one["Potential"]) for one in found["Found"]], found["Right"]


NAMES = "Kazoo", "Beret", "Kazoo", "Warm Scarf", "Paper Angel", "Thimble", "Thimble"


def some(number, worn=lambda i: False):
    """So many of them. Most are different, but they can have the same name."""
    return [[NAMES[i % 7] if i % 11 < 8 else "Lei", 10 + i * 2, worn(i)] for i in range(number)]


@pytest.mark.parametrize("all_, more", [
    ([], {}), (some(1), {"head": 145}), (some(5, lambda i: True), {}), (some(9, lambda i: i % 3), {}), (some(8), {"late": 0.4, "deaf": 4}),
    (some(3), {"over": MINT}), (some(3), {"over": (250, 180, 90), "deaf": 2}),
    (some(24), {"head": 145}), (some(26, lambda i: i % 5 == 1), {"head": 145, "stays": True}), (some(17), {"to_top": True}),
    (some(16), {"to_top": True, "stays": True, "head": 145, "deaf": 7}), ([["Kazoo", 100, False]] * 22, {"head": 145}),
])  # fmt: skip
def test_everything_in_a_list(all_, more):
    """Every beequip that no bee wears gets looked at once, in the right order. And nothing else is clicked."""
    here = Shown(all_, **more)
    here.wheel = 70 * (len({name for name, *_ in all_}) == 1)  # it knows that from the Sticker Book, and with these it needs that
    wanted = [(name, about) for name, about, worn in all_ if not worn]
    assert here.look_at_all() == (wanted, True)
    assert not here.open and here.one is None
    clicked = [what for what in here.clicks if what != "the game missed it"]
    assert clicked == [what for _, about in wanted for what in (about, "X")] + ["X of the list"]


def test_when_it_missed_one():
    """Then it says so, and what was there before stays."""
    here = Shown(some(6))
    here.read = lambda picture, shortest=0, longest=99999: [Line("7 / 20", 126, 225, 50, 20)]
    found, right = here.look_at_all()
    assert len(found) == 6 and not right


# ---------------------------------------------------------- the way to the Beequip Storage


class Hives(Pretend):
    """Your character near the hives. Everything is in tiles, measured in pictures of the game: `x` is how far it is to the right of the
    sixth hive, and `y` how far away from the hives. `turned` is whether the camera looks away from them, `boosts` are [after how many
    seconds of walking, your new speed], `late` is how long the game shows a text too late, `free` are the hives of nobody, and `block`
    is something that stands in the way."""

    RESPAWN = 2.1
    STORAGE, BEAR = (1.6, 14.1), (10.6, 11)
    THINGS = (-99, 99, -99, -4.4), (-99, 99, 18.4, 99), (-2.1, 3.3, 15.7, 99), (-9.4, -4.6, -99, 1), (-16.2, -15.8, -99, 7.3), (-16.2, -15.8, 11.6, 99), (-99, -24, -99, 99)
    # the hives, the fence, the chest, the steps beside the sixth hive, and the shop with a door in it

    def __init__(self, hive, turned=False, speed=33.35, boosts=(), late=0.2, free=(), block=None, yellow=True, storage=True, off=(0, 0)):
        self.hive, self.turned, self.speed, self.boosts, self.late, self.free = hive, turned, speed, list(boosts), late, free
        self.things, self.yellow, self.storage = [*self.THINGS, *([block] if block else [])], yellow, storage
        self.x, self.y = 9.2 * (6 - hive) + off[0], off[1]
        self.view, self.held, self.pressed, self.menu, self.dead, self.seen, self.notes = True, [], [], 0, None, [(0, "")], []
        self.panel, self.starts, self.walked = False, 0, 0

    def can_stand(self, x, y):
        beside_the_bear = np.hypot(x - self.BEAR[0], y - self.BEAR[1]) > 1
        return beside_the_bear and not any(left - 0.4 < x < right + 0.4 and top - 0.4 < y < bottom + 0.4 for left, right, top, bottom in self.things)

    def wait(self, seconds):
        end = self.now + max(0.0002, seconds)
        while self.now < end:
            step = min(0.005, end - self.now)
            self.now += step
            if self.dead and self.now > self.dead + self.RESPAWN:
                self.dead, self.x, self.y = None, 9.2 * (6 - self.hive), 0
            right, back = ("d" in self.held) - ("a" in self.held), ("s" in self.held) - ("w" in self.held)
            if (right or back) and not self.view and not self.dead and not self.menu:
                self.walked += step
                while self.boosts and self.walked > self.boosts[0][0]:
                    self.speed = self.boosts.pop(0)[1]
                far = (-1 if self.turned else 1) * step * self.speed / 4 / np.hypot(right, back)
                self.x += far * right * self.can_stand(self.x + far * right, self.y)
                self.y += far * back * self.can_stand(self.x, self.y + far * back)
            if self.zone() != self.seen[-1][1]:
                self.seen.append((self.now, self.zone()))

    def zone(self):
        """What the game says something about."""
        if self.dead:
            return ""
        if self.storage and np.hypot(self.x - self.STORAGE[0], self.y - self.STORAGE[1]) < 2.6:
            return "storage"
        if np.hypot(self.x - self.BEAR[0], self.y - self.BEAR[1]) < 2.9:
            return "bear"
        if self.x < -17 and 5 < self.y < 14:
            return "shop"
        hive = 6 - round(self.x / 9.2)
        if not 1 <= hive <= 6 or np.hypot(self.x - 9.2 * (6 - hive), self.y) > 3.2:
            return ""
        return "yours" if hive == self.hive else "" if hive in self.free else f"hive {hive}"

    @property
    def shown(self):
        return next(zone for at, zone in reversed(self.seen) if at <= self.now - self.late)

    def key_down(self, key):
        self.pressed.append((key, self.zone()))
        if key in "wasd":
            self.held.append(key)
        elif key == "esc":
            self.menu = 1
        elif key == "r" and self.menu:
            self.menu = 2
        elif key == "enter" and self.menu == 2:
            self.menu, self.dead, self.starts = 0, self.now, self.starts + 1
        elif key == "r" and self.zone() == "yours":
            self.view = not self.view
        elif key == "e" and self.zone() == "storage":
            self.panel = True

    def key_up(self, key):
        if key in self.held:
            self.held.remove(key)

    def picture(self, x, y, wide, high):
        self.wait(1 / 60)
        return np.zeros((2, 2, 3), np.uint8)

    def line(self, picture, sure=False):
        self.wait(0.02)
        return "Exit Hive View" if self.view else "View Hive" if self.shown == "yours" else ""

    def read(self, picture, shortest=0, longest=99999):
        said = self.shown  # reading takes a moment, and then your character is somewhere else
        self.wait(0.04)
        words = {
            "": (), "storage": ("E", "Open Beequip Storage"), "bear": ("E", "Talk to Bee Bear"), "shop": ("E", "Open Shop"),
            "yours": ("To Make Honey, Collect Pollen", "From Flower Fields", "R", "View Hive"), "hive 3": ("Somebody3 hasn't", "unlocked Trading"),
        }  # fmt: skip
        return [Line(one, 0, 0, 9, 9) for one in words.get(said, ("Send Trade Request to", "E", f"Somebody{said[-1:]}"))]

    def colour(self, picture, x, y):
        if picture.x == 6:
            return list(MINT if self.panel else PALE)
        if picture.x > 1700:  # the health bar
            return [20, 20, 20] if y < 12 or y > 26 else [90, 90, 90] if self.dead else [220, 220, 220]
        return [220, 175, 60] if self.yellow and not self.turned else [120, 170, 220]

    def number(self, text):
        self.wait(0.02)
        return self.speed

    def go(self, my_hive=None):
        """`my_hive` is the number of it when the macro found it. Without that you already had one."""
        start = self.now
        question = f"""def read_speed():
    return number("your speed")
walking_speed = read_speed
def settings(wanted):
    return True
my_hive, in_place, speeds = {my_hive}, {my_hive is not None}, [0]
add(Right=go_to_storage())"""
        here = dict(line=self.line, read=self.read, colour=self.colour, number=self.number, note=self.notes.append)
        right = self.play(question, **here, share=lambda picture, *_: float(self.panel and picture.x == 268))["Right"]
        assert not self.held
        assert {zone for key, zone in self.pressed if key == "e"} <= {"storage", ""}  # the game can still say it when your character is past it
        return right, self.now - start


@pytest.mark.parametrize("hive", range(1, 7))
@pytest.mark.parametrize("free", [(), (2, 5), (3, 4, 6), (1, 2, 3, 4, 5, 6)])
def test_along_the_hives(hive, free):
    """To the sixth one and then straight back. Your character doesn't have to start again, and free hives say nothing."""
    here = Hives(hive, free=free)
    right, seconds = here.go(hive)
    assert right and not here.starts and seconds < 9
    assert [zone for key, zone in here.pressed if key == "e"] == ["storage"]
    counted = [f"'{one} taken" in here.notes[-1] for one in range(1, 7)]
    assert counted == [hive < one < 6 and one not in free for one in range(1, 7)]  # it stops just before the sixth says something


@pytest.mark.parametrize("more", [
    {"speed": 18}, {"speed": 66.7}, {"speed": 66.7, "late": 0.35}, {"late": 0.05}, {"speed": 43.36, "boosts": [(0.5, 52), (1.4, 60.7)]},
    {"speed": 60, "boosts": [(0.8, 40)]}, {"boosts": [(0.3, 50), (1, 25), (2, 66)]}, {"off": (1.5, 0.7)}, {"off": (-1.5, -0.7)},
])  # fmt: skip
def test_your_speed_does_not_matter(more):
    """Also not when it changes on the way, and not when your character didn't stand exactly in the middle."""
    for hive in range(1, 7):
        here = Hives(hive, free=(4,), **more)
        assert here.go(hive)[0] and not here.starts, hive


def test_the_wrong_hive():
    """When it goes back at the wrong place, it looks beside that. Straight across from the fifth hive that bear is in the way."""
    for thinks, starts in ((3, 0), (5, 1)):
        here = Hives(4)
        assert here.go(thinks)[0] and here.starts == starts


@pytest.mark.parametrize("hive", range(1, 7))
@pytest.mark.parametrize("more", [{}, {"turned": True}, {"yellow": False}, {"speed": 66.7}, {"speed": 20, "turned": True}])
def test_a_hive_that_you_already_had(hive, more):
    """Then it doesn't know the number of it. So it starts in front of it, goes straight back, and then to the left."""
    here = Hives(hive, **more)
    assert here.go()[0] and here.starts == 1


def test_something_in_the_way():
    """Then it comes from the other side."""
    for hive, turned in ((1, True), (3, False), (5, False)):
        here = Hives(hive, turned, block=(7, 8, 12.5, 18.4))
        assert here.go()[0] and here.starts == 2, hive


def test_when_it_is_not_there():
    """Then it doesn't press E, and it stops looking."""
    here = Hives(4, storage=False)
    right, seconds = here.go(4)
    assert not right and "e" not in [key for key, _ in here.pressed] and here.starts == 1 and seconds < 60
