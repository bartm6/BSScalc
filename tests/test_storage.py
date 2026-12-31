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
            hit = 0 <= number < len(self.all) and below < 80 and x < 320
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
    """Your character near the hives. Everything is in tiles: how far it is to the right of the start, and from there to the hives. `turned`
    is whether the camera looks away from the hives, `late` how long the game shows a text too late, and `there` where the circle is."""

    RESPAWN = 2.1

    def __init__(self, hive, turned=False, speed=33.35, late=0.3, there=(-26.0, 4.9), yellow=True, wall_too=False, storage=True):
        self.hive, self.turned, self.speed, self.late, self.there, self.yellow, self.wall_too, self.storage = hive, turned, speed, late, there, yellow, wall_too, storage
        self.x, self.y = 18.4 - 9.2 * (hive - 1), 14.5
        self.view, self.held, self.pressed, self.menu, self.dead, self.seen = True, [], [], 0, None, [(0, "hive")]
        self.panel, self.starts = False, 0

    def wait(self, seconds):
        end = self.now + max(0.0002, seconds)
        while self.now < end:
            step = min(0.005, end - self.now)
            self.now += step
            if self.dead and self.now > self.dead + self.RESPAWN:
                self.dead, self.x, self.y = None, 18.4 - 9.2 * (self.hive - 1), 14.5
            if not self.view and not self.dead and not self.menu:
                way, keys = (-1 if self.turned else 1) * step * self.speed / 4, self.held
                far = way / max(1, np.hypot(("d" in keys) - ("a" in keys), ("w" in keys) - ("s" in keys)))
                self.x += far * (("d" in keys) - ("a" in keys))
                self.y = min(18.7, max(-1.5, self.y + far * (("w" in keys) - ("s" in keys))))
            if self.zone() != self.seen[-1][1]:
                self.seen.append((self.now, self.zone()))

    def zone(self):
        """What the game says something about."""
        if self.dead:
            return ""
        if self.storage and np.hypot(self.x - self.there[0], self.y - self.there[1]) < 2.8:
            return "storage"
        near = abs(self.x - (18.4 - 9.2 * (self.hive - 1))) < 3 and 11 < self.y < (19 if self.wall_too else 17)
        return "hive" if near else ""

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
        elif key == "r" and self.zone() == "hive":
            self.view = not self.view
        elif key == "e" and self.zone() == "storage":
            self.panel = True

    def key_up(self, key):
        if key in self.held:
            self.held.remove(key)

    def picture(self, x, y, wide, high):
        self.now += 1 / 60
        return np.zeros((2, 2, 3), np.uint8)

    def line(self, picture, sure=False):
        self.wait(0.02)
        return "Exit Hive View" if self.view else "View Hive" if self.shown == "hive" else ""

    def read(self, picture, shortest=0, longest=99999):
        said = self.shown  # reading takes a moment, and then your character is somewhere else
        self.wait(0.08)
        return [Line(words, 0, 0, 9, 9) for words in {"storage": ("E", "Open Beequip Storage"), "hive": ("R", "Exit Hive View" if self.view else "View Hive")}.get(said, ())]

    def colour(self, picture, x, y):
        if picture.x == 6:
            return list(MINT if self.panel else PALE)
        if picture.x > 1700:  # the health bar
            return [20, 20, 20] if y < 12 or y > 26 else [90, 90, 90] if self.dead else [220, 220, 220]
        return [220, 175, 60] if self.yellow and not self.turned else [120, 170, 220]

    def go(self, my_hive=None, in_place=False):
        start = self.now
        question = f"""def walking_speed():
    return {self.speed}
def read_speed():
    return None
def settings(wanted):
    return True
my_hive, in_place, speeds = {my_hive}, {in_place}, [0]
add(Right=go_to_storage())"""
        found = self.play(question, line=self.line, read=self.read, colour=self.colour, share=lambda picture, *_: float(self.panel and picture.x == 268))
        assert not self.held
        return found["Right"], self.now - start


@pytest.mark.parametrize("hive", range(1, 7))
@pytest.mark.parametrize("turned", [False, True])
def test_the_way_to_the_storage(hive, turned):
    """From every hive, also when the camera looks the other way after a new start."""
    here = Hives(hive, turned)
    right, seconds = here.go()
    assert right and here.starts == 1 and seconds < 14
    assert [zone for key, zone in here.pressed if key == "e"] == ["storage"], "it only presses E there"


def test_a_hive_that_the_macro_found():
    """Then it knows where that is, and the character doesn't have to start again."""
    for hive in range(1, 7):
        here = Hives(hive)
        right, seconds = here.go(hive, True)
        assert right and not here.starts and seconds < 9


@pytest.mark.parametrize("more", [
    {"speed": 18}, {"speed": 60}, {"late": 0.1}, {"late": 0.5, "speed": 45}, {"there": (-28.5, 4.4)}, {"there": (-24.5, 5.5)}, {"yellow": False}, {"wall_too": True},
])  # fmt: skip
def test_other_ways(more):
    for hive, turned in ((2, False), (3, True), (6, False), (6, True)):
        here = Hives(hive, turned, **more)
        assert here.go()[0], (hive, turned)
        assert {zone for key, zone in here.pressed if key == "e"} <= {"storage", ""}  # the game can still say it when your character is past it


@pytest.mark.parametrize("y", [1.0, 9.0])
def test_a_circle_somewhere_else(y):
    """When it isn't as far from the hives as the macro thinks, the second time it also looks beside that way."""
    for hive, turned in ((1, True), (6, False)):
        here = Hives(hive, turned, there=(-26.0, y))
        assert here.go()[0] and here.starts == 2, (hive, turned)


def test_when_it_is_not_there():
    """Then it doesn't press E, and it stops looking."""
    here = Hives(4, storage=False)
    right, seconds = here.go()
    assert not right and "e" not in [key for key, _ in here.pressed] and here.starts == 2 and seconds < 60
