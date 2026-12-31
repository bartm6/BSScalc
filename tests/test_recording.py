"""Pictures of the Roblox window itself. The Windows here is a pretend one, with every function at the place where the real one has it."""
import ctypes
import logging
import threading
import time
import uuid
from ctypes import POINTER, c_int, c_int64, c_long, c_ubyte, c_uint, c_void_p
from types import SimpleNamespace

import numpy as np
import pytest

from hivehub import game as game_file
from hivehub import recording
from hivehub import runner as runner_file
from hivehub.macro import Macro
from hivehub.recording import CALL, About, Box, OnlyRoblox, Pixels, Recording, Size
from hivehub.runner import Runner
from hivehub.tools import Tools

WIDE, HIGH = 640, 400  # the game
NOT_THERE, FAILED = 0x80004002 - (1 << 32), 0x80004005 - (1 << 32)
ALWAYS = float("inf")
QUIET, SLOW = Recording.QUIET, OnlyRoblox.SLOW  # most tests take more, because the computer that does them can be very busy
OUT = POINTER(c_void_p)
KIND = POINTER(c_ubyte * 16)


class Thing:
    """An object with its row of functions. Asking it for another kind gives another thing, and somebody has to let go of each one."""

    def __init__(self, windows, name: str, functions: dict | None = None, kinds: dict | None = None) -> None:
        self.windows, self.name, self.kinds = windows, name, kinds or {}
        self.users = 0
        self.pixels = self.texture = None  # what is on it, or what its picture is
        functions = {0: (self.ask, c_long, KIND, OUT), 2: (self.let_go, None), **(functions or {})}
        self.calls = {place: self.call(place, *about) for place, about in functions.items()}
        self.row = (c_void_p * 64)(*(ctypes.cast(self.calls.get(place, windows.nothing), c_void_p).value for place in range(64)))
        self.head = c_void_p(ctypes.addressof(self.row))
        self.place = ctypes.addressof(self.head)
        windows.things.append(self)

    def call(self, place: int, work, gives, *needs):
        def run(this, *given):
            try:
                assert this == self.place, "that is of another object"
                assert self.users > 0, "it's gone already"
                return work(*given) or 0
            except Exception as problem:
                self.windows.mistakes.append(f"{self.name} {place}: {problem!r}")
                return FAILED

        return CALL(gives, c_void_p, *needs)(run)

    def ask(self, kind, out) -> int:
        found = self.kinds.get(str(uuid.UUID(bytes_le=bytes(kind.contents))))
        return give(out, found) if found else NOT_THERE

    def let_go(self) -> None:
        self.users -= 1


def give(out, thing: Thing) -> int:
    thing.users += 1
    out[0] = thing.place
    return 0


class Windows:
    """Has one window, with the game in it. New versions can do more than old ones."""

    TITLE, EDGE, BUFFERS = 45, 2, 3

    def __init__(self, game: np.ndarray, title: bool = True, line=True, pace=True, mouse=True) -> None:
        self.things: list[Thing] = []
        self.mistakes: list[str] = []
        self.nothing = CALL(c_long, c_void_p)(lambda this: self.mistakes.append("there is something else at this place") or FAILED)
        self.done: list = []  # what the program asked for
        self.names: list[str] = []
        self.queue: list[Thing] = []
        self.frames: list[Thing] = []
        self.slow = 0  # seconds that the video card needs
        self.lock = threading.RLock()
        self.started = self.broken = False
        self.more = 0  # how many pictures the game still draws after the start
        self.top, self.left = (self.TITLE, self.EDGE) if title else (0, 0)
        self.size = self.real_size = WIDE + 2 * self.left, HIGH + self.top + self.left
        self.line, self.pace, self.mouse = line, pace, mouse
        self.screen = game.copy()
        self.mapped = None
        self.make()

    # ---------------------------------------------------------- the objects

    def make(self) -> None:
        closing = lambda name: Thing(self, f"closing the {name}", {6: (lambda: self.done.append(f"closed the {name}"), c_long)})
        put = lambda name, kind: Thing(self, name, {7: (lambda value: self.done.append((name, value)), c_long, kind)})
        self.shared = Thing(self, "shared device")
        self.card = Thing(self, "card")
        self.device = Thing(self, "device", {5: (self.make_paper, c_long, POINTER(About), c_void_p, OUT)}, {"54ec77fa-1377-44e6-8c32-88fd5f44c84c": self.card})
        self.context = Thing(self, "context", {
            14: (self.map, c_long, c_void_p, c_uint, c_int, c_uint, POINTER(Pixels)),
            15: (self.unmap, None, c_void_p, c_uint),
            46: (self.copy, None, c_void_p, c_uint, c_uint, c_uint, c_uint, c_void_p, c_uint, POINTER(Box)),
        })  # fmt: skip
        self.any_device = Thing(self, "device for Windows", kinds={"a37624ab-8d5f-4650-9d3e-9eae3d9bc670": self.shared})
        self.item = Thing(self, "item", {7: (self.tell_size, c_long, POINTER(Size))})
        self.session = Thing(self, "session", {6: (self.start, c_long)}, {
            "30d5a829-7fa4-4026-83bb-d75bae4ea99e": closing("session"),
            **({"2c39ae40-7d2e-5044-804e-8b6799d4cf9e": put("mouse", c_ubyte)} if self.mouse else {}),
            **({"f2cdd966-22ae-5ea1-9596-3a289344c3be": put("line", c_ubyte)} if self.line else {}),
            **({"67c0ea62-1f85-5061-925a-239be0ac09cb": put("pace", c_int64)} if self.pace else {}),
        })  # fmt: skip
        self.pool = Thing(self, "pool", {7: (self.next, c_long, OUT), 10: (self.make_session, c_long, c_void_p, OUT)}, {
            "30d5a829-7fa4-4026-83bb-d75bae4ea99e": closing("pool"),
        })  # fmt: skip
        self.answer = Thing(self, "answer", {7: (self.tell_state, c_long, POINTER(c_int))})
        self.question = Thing(self, "question", kinds={"00000036-0000-0000-c000-000000000046": self.answer})
        self.asked = 0
        self.makers = {
            ("GraphicsCaptureItem", "3628e81b-3cac-4c60-b7f4-23ce0e0c3356"): Thing(self, "items", {3: (self.make_item, c_long, c_void_p, KIND, OUT)}),
            ("Direct3D11CaptureFramePool", "589b103f-6bbc-5df5-a991-02e28b3b66d5"): Thing(self, "pools", {6: (self.make_pool, c_long, c_void_p, c_int, c_int, Size, OUT)}),
        }
        if self.line:
            self.makers["GraphicsCaptureAccess", "743ed370-06ec-5040-a58a-901f0f757095"] = Thing(self, "permission", {6: (self.ask_permission, c_long, c_int, OUT)})

    def functions(self) -> SimpleNamespace:
        """In place of the ones that recording.py loads."""

        def name_of(text, length, out):
            assert length == len(text)
            self.names.append(text)
            out[0] = len(self.names)
            return 0

        def maker(number, kind, out):
            kind = str(uuid.UUID(bytes_le=ctypes.string_at(kind, 16)))
            found = self.makers.get((self.names[number.value - 1].removeprefix("Windows.Graphics.Capture."), kind))
            return give(out, found) if found else NOT_THERE

        def devices(adapter, kind, software, flags, levels, count, version, device, level, context):
            assert (adapter, kind, software, flags, levels, count, version, level) == (None, 1, None, 0x20, None, 0, 7, None)
            give(device, self.device)
            return give(context, self.context)

        def for_windows(card, out):
            assert card == self.card.place
            return give(out, self.any_device)

        return SimpleNamespace(WindowsCreateString=name_of, WindowsDeleteString=lambda _: 0, RoGetActivationFactory=maker,
                               D3D11CreateDevice=devices, CreateDirect3D11DeviceFromDXGIDevice=for_windows)  # fmt: skip

    def make_item(self, window, kind, out):
        assert (window, str(uuid.UUID(bytes_le=bytes(kind.contents)))) == (77, "79c3f95b-31f7-4ec2-a464-632ef5d30760")
        return give(out, self.item)

    def tell_size(self, size):
        size.contents.wide, size.contents.high = self.size

    def make_pool(self, device, colours, buffers, size, out):
        assert (device, colours, buffers, size.wide, size.high) == (self.shared.place, 87, self.BUFFERS, *self.size)
        return give(out, self.pool)

    def make_session(self, item, out):
        assert item == self.item.place
        return give(out, self.session)

    def ask_permission(self, kind, out):
        assert kind == 0
        return give(out, self.question)

    def tell_state(self, state):
        self.asked += 1
        state[0] = int(self.asked > 2)

    def start(self):
        self.done.append("start")
        self.started = True

    # ---------------------------------------------------------- pictures

    def draw(self, game: np.ndarray, size: tuple | None = None) -> None:
        """The game draws something new. When there is no place for it anymore, nobody gets to see it."""
        with self.lock:
            self.screen = game
            for one in [one for one in self.frames if not one.users and one not in self.queue]:
                self.frames.remove(one)
                one.texture.pixels = None  # so that it doesn't take all the memory
            if not self.started:
                return
            if len(self.frames) >= self.BUFFERS:
                return
            whole = np.full((self.size[1], self.size[0], 4), 255, np.uint8)
            whole[self.top : self.top + HIGH, self.left : self.left + WIDE, :3] = game
            texture = Thing(self, "texture")
            texture.pixels = whole
            inside = Thing(self, "inside", {3: (lambda kind, out: self.give_texture(kind, out, texture), c_long, KIND, OUT)})
            surface = Thing(self, "surface", kinds={"a9b3d012-3df2-4ee3-b8d1-8695f457d3c1": inside})

            def tell(about):
                about.contents.wide, about.contents.high = size or self.real_size

            frame = Thing(self, "frame", {6: (lambda out: give(out, surface), c_long, OUT), 8: (tell, c_long, POINTER(Size))})
            frame.texture = texture
            self.frames.append(frame)
            self.queue.append(frame)

    def next(self, out):
        with self.lock:
            if self.broken:
                return 0x887A0005 - (1 << 32)  # the video card went away
            if self.queue:
                return give(out, self.queue.pop(0))
            out[0] = None

    def give_texture(self, kind, out, texture):
        assert str(uuid.UUID(bytes_le=bytes(kind.contents))) == "6f15aaf2-d208-4e89-9ab4-489535d34f9c"
        return give(out, texture)

    def make_paper(self, about, start, out):
        about = about.contents
        assert start is None and (about.levels, about.number, about.colours, about.samples, about.quality) == (1, 1, 87, 1, 0)
        assert (about.use, about.bound, about.reading, about.more) == (3, 0, 0x20000, 0)  # only the program reads it
        self.paper = Thing(self, "paper")
        self.paper.pixels = np.zeros((about.high, about.wide, 4), np.uint8)
        return give(out, self.paper)

    def copy(self, to, to_sub, x, y, z, source, sub, box):
        box = box.contents
        assert to == self.paper.place and (to_sub, x, y, z, sub, box.front, box.back) == (0, 0, 0, 0, 0, 0, 1) and self.mapped is None
        [texture] = [one.texture for one in self.frames if one.texture.place == source and one.texture.users > 0 and one.users > 0]
        piece = texture.pixels[box.top : box.bottom, box.left : box.right]
        assert piece.shape[:2] == (box.bottom - box.top, box.right - box.left), "outside of the picture"
        self.paper.pixels[: piece.shape[0], : piece.shape[1]] = piece

    def map(self, paper, sub, way, flags, pixels):
        time.sleep(self.slow)
        assert (paper, sub, way, flags) == (self.paper.place, 0, 1, 0) and self.mapped is None
        high, wide = self.paper.pixels.shape[:2]
        row = (wide * 4 + 255) // 256 * 256  # rows are longer than the picture is wide
        self.mapped = np.full((high, row), 13, np.uint8)
        self.mapped[:, : wide * 4] = self.paper.pixels.reshape(high, wide * 4)
        pixels.contents.start, pixels.contents.row, pixels.contents.all = self.mapped.ctypes.data, row, row * high

    def unmap(self, paper, sub):
        assert (paper, sub) == (self.paper.place, 0) and self.mapped is not None
        self.mapped[:] = 77  # from now on it's for something else
        self.mapped = None

    # ---------------------------------------------------------- after it

    def check(self) -> None:
        """Every call was right, and nothing is left behind."""
        assert self.mistakes == []
        assert {one.name: one.users for one in self.things if one.users} == {}


@pytest.fixture
def picture() -> np.ndarray:
    """A game with a sky, and things in all colours."""
    blocks = np.random.default_rng(4).integers(0, 255, (HIGH // 8, WIDE // 8, 3), np.uint8)
    game = np.kron(blocks, np.ones((8, 8, 1), np.uint8)).astype(np.uint8)
    game[:100] = (250, 200, 120)
    return game


@pytest.fixture
def play(monkeypatch, picture):
    """Starts a pretend Windows with a game that draws all the time. The number of a picture is in its corner."""
    monkeypatch.setattr(Recording, "QUIET", 10)
    monkeypatch.setattr(OnlyRoblox, "SLOW", 10)
    stop = threading.Event()
    threads, recordings, original = [], [], Recording.__init__
    monkeypatch.setattr(Recording, "__init__", lambda self, *needs: recordings.append(self) or original(self, *needs))

    def begin(**about) -> Windows:
        windows = Windows(picture, **about)
        monkeypatch.setattr(recording, "_functions", windows.functions)
        windows.number, windows.more = 0, ALWAYS

        def draw():
            while not stop.is_set():
                if windows.more:
                    windows.more -= windows.started
                    windows.number += 1
                    game = picture.copy()
                    game[:4, :4] = windows.number % 250, windows.number // 250, 7
                    windows.draw(game)
                time.sleep(0.007)

        threads.append(threading.Thread(target=draw, daemon=True))
        threads[-1].start()
        return windows

    yield begin
    stop.set()
    for one in recordings:
        one._over = True
    for one in threading.enumerate():
        if one in threads or one.name in ("follow the game", "stop recording"):  # they can't go on when this Windows is gone
            one.join()


def number_on(picture: np.ndarray) -> int:
    assert picture[0, 0, 2] == 7
    return int(picture[0, 0, 0]) + 250 * int(picture[0, 0, 1])


def start(windows: Windows) -> Recording:
    return Recording(77, windows.left, windows.top, WIDE, HIGH)


class Game:
    """The rest of what OnlyRoblox wants to know."""

    def __init__(self, windows: Windows) -> None:
        self.windows = windows

    def area(self):
        return 0, 0, WIDE, HIGH

    def corner(self):
        return 77, self.windows.left, self.windows.top


class Screen:
    """The pictures of the screen, with something on top of the game."""

    def __init__(self, windows: Windows, look=lambda screen: screen) -> None:
        self.windows, self.look, self.looks, self.closed = windows, look, 0, False

    def picture(self, x, y, w, h):
        self.looks += 1
        return self.look(self.windows.screen.copy())[y : y + h, x : x + w].copy()

    def close(self):
        self.closed = True


# ---------------------------------------------------------- the recording


def test_the_first_functions(monkeypatch):
    """Which library has which function. It has to ask for all of them, and say what they give."""

    class Function:
        def __init__(self):
            self.calls = 0

        def __call__(self, *_):
            self.calls += 1
            return 0

    there = {
        "combase": ("WindowsCreateString", "WindowsDeleteString", "RoGetActivationFactory"),
        "ole32": ("CoIncrementMTAUsage",),
        "d3d11": ("D3D11CreateDevice", "CreateDirect3D11DeviceFromDXGIDevice"),
    }
    libraries = {name: SimpleNamespace(**{one: Function() for one in functions}) for name, functions in there.items()}
    monkeypatch.setattr(ctypes, "WinDLL", libraries.__getitem__, raising=False)
    monkeypatch.setattr(recording.sys, "getwindowsversion", lambda: SimpleNamespace(platform_version=(10, 0, 26200)), raising=False)
    found = vars(recording._functions.__wrapped__())
    assert sorted(found) == sorted(one for functions in there.values() for one in functions)
    assert all(one.restype is c_long and one.argtypes for one in found.values())
    assert [name for name, one in found.items() if one.calls] == ["CoIncrementMTAUsage"]


@pytest.mark.parametrize("place, whole, corner", [
    ((0, 0), (0, 0, 3840, 2160), (0, 0)), ((102, 95), (100, 50, 1400, 900), (2, 45)), ((-1920, 0), (-1920, 0, 0, 1080), (0, 0)), ((0, 0), (-8, -8, 0, 0), (8, 8)),
], ids=["full screen", "a title bar", "the screen at the left", "edges outside of the screen"])  # fmt: skip
def test_where_the_game_is_in_its_window(monkeypatch, place, whole, corner):
    def ask(window, number, out, size):
        rect = out._obj
        assert (window.value, number, size) == (77, 9, ctypes.sizeof(rect))
        rect.left, rect.top, rect.right, rect.bottom = whole
        return 0

    monkeypatch.setattr(ctypes, "windll", SimpleNamespace(dwmapi=SimpleNamespace(DwmGetWindowAttribute=ask)), raising=False)
    game = object.__new__(game_file.Game)
    game._window = 77
    game.area = lambda: (*place, WIDE, HIGH)
    assert game.corner() == (77, *corner)


@pytest.mark.parametrize("title", [True, False])
def test_a_piece_of_the_game(play, picture, title):
    windows = play(title=title)
    one = start(windows)
    for x, y, w, h in ((0, 0, WIDE, HIGH), (40, 120, 200, 90), (WIDE - 1, HIGH - 1, 1, 1), (7, 111, 33, 1)):
        found = one.picture(x, y, w, h)
        assert found.shape == (h, w, 3) and found.dtype == np.uint8 and found.flags.c_contiguous
        found[: max(0, 4 - y), : max(0, 4 - x)] = picture[0, 0]  # there is the number
        assert (found == picture[y : y + h, x : x + w]).all()
    one.close()
    windows.check()


def test_a_picture_stays_the_same(play):
    windows = play()
    one = start(windows)
    first = one.picture(0, 0, 50, 50)
    before = first.copy()
    for _ in range(5):
        time.sleep(0.01)
        one.picture(100, 200, 50, 50)
    assert (first == before).all()
    one.close()
    windows.check()


def test_it_is_always_the_newest(play):
    """Windows only has place for 3. Without somebody who takes them, the ones after that would get lost."""
    windows = play()
    one = start(windows)
    behind = []
    for away in (0, 0.02, 0.5, 0.05, 0.4):
        time.sleep(away)
        behind.append(windows.number - number_on(one.picture(0, 0, 8, 8)))
    time.sleep(0.5)
    windows.more = 0  # also when the game stops right then
    time.sleep(0.05)
    behind.append(windows.number - number_on(one.picture(0, 0, 8, 8)))
    assert max(behind) < 25, behind
    one.close()
    windows.check()


def test_what_it_asks_for(play):
    windows = play()
    one = start(windows)
    one.close()
    assert windows.done == [("mouse", 0), ("line", 0), ("pace", 50_000), "start", "closed the pool", "closed the session"]
    assert windows.asked == 3  # and it waited for the answer
    windows.check()


def test_an_older_windows(play, picture):
    """Windows 10 can't leave out the line around the game, and has at most 60 pictures per second."""
    windows = play(line=False, pace=False)
    one = start(windows)
    assert (one.picture(100, 200, 50, 50) == picture[200:250, 100:150]).all()
    one.close()
    assert windows.done == [("mouse", 0), "start", "closed the pool", "closed the session"]
    windows.check()


def test_a_much_older_windows(play):
    """There your mouse would be on the pictures."""
    windows = play(mouse=False)
    with pytest.raises(OSError, match="80004002"):
        start(windows)
    assert windows.done == ["closed the pool", "closed the session"]
    windows.check()


@pytest.mark.parametrize("number", [0, 1])
def test_the_game_has_to_go_on(play, number):
    """With one picture that never changes, the macro would wait for nothing."""
    windows = play()
    windows.more = number
    begin = time.perf_counter()
    with pytest.raises(OSError, match="no new pictures"):
        start(windows)
    assert 0.9 < time.perf_counter() - begin < 5
    windows.check()


def test_nothing_new_for_a_while(play, monkeypatch):
    windows = play()
    one = start(windows)
    windows.more = 0
    time.sleep(0.1)
    assert one.picture(0, 0, 8, 8) is not None  # a game can be slow
    monkeypatch.setattr(Recording, "QUIET", QUIET)
    time.sleep(0.6)
    assert one.picture(0, 0, 8, 8) is None
    windows.more = ALWAYS
    monkeypatch.setattr(Recording, "QUIET", 10)
    time.sleep(0.2)
    assert windows.number - number_on(one.picture(0, 0, 8, 8)) < 25
    one.close()
    windows.check()


def test_outside_of_the_game(play):
    windows = play()
    one = start(windows)
    for place in ((-1, 0, 5, 5), (0, -1, 5, 5), (WIDE - 4, 0, 5, 5), (0, HIGH - 4, 5, 5)):
        assert one.picture(*place) is None
    one.close()
    windows.check()


def test_the_window_changes(play, picture):
    windows = play()
    one = start(windows)
    windows.more = 0
    time.sleep(0.05)
    windows.draw(picture, (900, 700))
    with pytest.raises(OSError, match="900 by 700"):
        one.picture(0, 0, 8, 8)
    one.close()
    windows.check()


def test_the_size_of_the_first_pictures_counts(play, picture):
    """Before that, Windows can say that the window is a bit bigger."""
    windows = play(title=False)
    windows.real_size = WIDE + 14, HIGH + 7
    one = start(windows)
    assert (one.picture(100, 200, 50, 50) == picture[200:250, 100:150]).all()
    one.close()
    windows.check()


def test_a_game_that_does_not_fit(play):
    windows = play(title=False)
    with pytest.raises(OSError, match="doesn't fit"):
        Recording(77, 0, 45, WIDE, HIGH)
    windows.check()
    windows = play(title=False)
    windows.real_size = WIDE, HIGH - 1  # that only shows on the pictures
    with pytest.raises(OSError, match="doesn't fit"):
        start(windows)
    windows.check()


def test_closing_can_hang(play):
    windows = play()
    one = start(windows)
    wait = threading.Event()
    windows.pool.kinds["30d5a829-7fa4-4026-83bb-d75bae4ea99e"] = Thing(windows, "closing forever", {6: (lambda: wait.wait(20) and None, c_long)})
    begin = time.perf_counter()
    one.close()
    assert time.perf_counter() - begin < 5 and windows.done[-1] == "start"
    wait.set()


# ---------------------------------------------------------- only Roblox


def discord(screen: np.ndarray) -> np.ndarray:
    """Something on top of the game, over a third of what is in it."""
    screen[100:200] = (60, 50, 49)
    return screen


def test_without_what_is_on_top(play, picture, caplog):
    caplog.set_level(logging.INFO)
    windows = play()
    screen = Screen(windows, discord)
    eyes = OnlyRoblox(Game(windows), screen)
    assert screen.looks == 0 and windows.done == []  # it only starts when somebody looks
    for _ in range(20):
        assert (eyes.picture(0, 100, WIDE, 200) == picture[100:300]).all()
    assert screen.looks == 1  # to see whether it's the same
    eyes.close()
    assert screen.closed and windows.done[-2:] == ["closed the pool", "closed the session"]
    assert "Looking at the Roblox window itself" in caplog.text and "itself: 20, " in caplog.text and "Of the screen: 0" in caplog.text
    windows.check()


def light(screen: np.ndarray) -> np.ndarray:
    """How a screen in HDR can look on a picture."""
    return (np.clip((screen / 255.0) ** 2.2 * 2.2, 0, 1) ** (1 / 2.2) * 255).astype(np.uint8)


@pytest.mark.parametrize("wrong", [
    lambda screen: screen * 0, light, lambda screen: np.roll(screen, 45, axis=0), lambda screen: np.roll(screen, 8, axis=1), lambda screen: np.roll(screen, -31, axis=0),
], ids=["black", "too light", "a title bar", "an edge", "too low"])  # fmt: skip
def test_the_wrong_picture(play, wrong, caplog):
    """Then it's something else than what is on the screen, and that is always right."""
    caplog.set_level(logging.INFO)
    windows = play()
    screen = Screen(windows, wrong)
    eyes = OnlyRoblox(Game(windows), screen)
    assert (eyes.picture(0, 100, WIDE, 200) == wrong(windows.screen.copy())[100:300]).all()
    assert screen.looks == 4 and "is the same as on the screen" in caplog.text
    eyes.picture(0, 100, 50, 50)
    assert screen.looks == 5 and windows.done.count("start") == 1  # and it doesn't try again
    eyes.close()
    assert screen.closed
    windows.check()


def test_a_lot_of_sky(play, picture):
    """That is the same everywhere, so it doesn't say whether the picture is right."""
    picture[:340] = picture[0, 0]
    windows = play()
    eyes = OnlyRoblox(Game(windows), Screen(windows, lambda screen: np.roll(screen, 45, axis=0)))
    eyes.picture(0, 100, 50, 50)
    assert windows.done[-1] == "closed the session"
    eyes.close()
    windows.check()


def test_something_moves_at_the_start(play, picture):
    """The camera of the game can still be turning at the first look."""
    windows = play()
    screen = Screen(windows)
    screen.look = lambda seen: np.roll(seen, 100, axis=1) if screen.looks < 3 else seen
    eyes = OnlyRoblox(Game(windows), screen)
    assert (eyes.picture(0, 100, WIDE, 200) == picture[100:300]).all()
    assert screen.looks == 3 and windows.started and windows.done[-1] == "start"
    eyes.close()
    windows.check()


def test_too_slow(play, monkeypatch, caplog):
    caplog.set_level(logging.INFO)
    windows = play()
    windows.slow = 0.05
    monkeypatch.setattr(OnlyRoblox, "SLOW", SLOW)
    screen = Screen(windows)
    eyes = OnlyRoblox(Game(windows), screen)
    eyes.picture(0, 0, 50, 50)
    assert screen.looks == 2 and "one picture takes 0." in caplog.text
    eyes.close()
    windows.check()


def test_it_breaks_halfway(play, picture, caplog):
    caplog.set_level(logging.INFO)
    windows = play()
    screen = Screen(windows)
    eyes = OnlyRoblox(Game(windows), screen)
    eyes.picture(0, 100, 50, 50)
    windows.broken = True
    for _ in range(3):
        assert (eyes.picture(0, 100, 50, 50) == picture[100:150, :50]).all()
    assert screen.looks == 4 and "Looking at the screen, because Windows said 887A0005" in caplog.text
    assert "Traceback" in caplog.text  # so that the log tells where
    eyes.close()
    windows.check()


def test_the_game_stands_still_for_a_moment(play, picture, monkeypatch):
    windows = play()
    screen = Screen(windows)
    eyes = OnlyRoblox(Game(windows), screen)
    eyes.picture(0, 100, 50, 50)
    windows.more = 0
    monkeypatch.setattr(Recording, "QUIET", QUIET)
    time.sleep(0.6)
    eyes.picture(0, 100, 50, 50)
    assert screen.looks == 2
    windows.more = ALWAYS
    monkeypatch.setattr(Recording, "QUIET", 10)
    time.sleep(0.2)
    eyes.picture(0, 100, 50, 50)
    assert screen.looks == 2  # and then it goes on
    eyes.close()
    windows.check()


def test_a_computer_that_can_not_do_it(picture, caplog, monkeypatch):
    """There is nothing of Windows here, just like when a part of it is missing."""
    caplog.set_level(logging.INFO)

    def missing():
        raise AttributeError("function 'CreateDirect3D11DeviceFromDXGIDevice' not found")

    monkeypatch.setattr(recording, "_functions", missing)
    screen = Screen(SimpleNamespace(screen=picture))
    eyes = OnlyRoblox(Game(SimpleNamespace(left=0, top=0)), screen)
    assert (eyes.picture(10, 100, 50, 50) == picture[100:150, 10:60]).all()
    assert "Looking at the screen, because function" in caplog.text
    eyes.close()
    assert screen.closed


# ---------------------------------------------------------- the macro


def test_the_macro_uses_it(play, picture, monkeypatch):
    windows = play()
    screen = Screen(windows, discord)
    game = Game(windows)
    for name, gives in (("bring_to_front", True), ("find", True), ("in_front", True), ("stop_key_pressed", False), ("scale", 1.0), ("let_go", None)):
        setattr(game, name, lambda gives=gives: gives)
    monkeypatch.setattr(runner_file, "Reader", lambda: None)
    told, done = [], threading.Event()

    def tell(name, **details):
        told.append((name, details))
        if name == "finished":
            done.set()

    runner = Runner(game, lambda: screen, tell)
    runner.prepare()
    runner.start(Macro("# HiveHub\np = look(0, 160, 40, 40)\nadd(Seen=colour(p, 20, 180))\ndone('Good')\n", Tools.names()))
    assert done.wait(10)
    assert told[-1][1]["title"] == "Good", told
    assert told[0][1]["values"]["Seen"] == [int(v) for v in picture[180, 20][::-1]] != [49, 50, 60]
    assert screen.closed and windows.done[-1] == "closed the session"
    windows.check()
