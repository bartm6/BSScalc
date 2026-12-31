"""Pictures of the Roblox window itself. What is on top of the game isn't on them, such as the overlay of Discord or another window.

Windows has this for programs that record a window (Windows.Graphics.Capture). It hands over everything that the game draws, and only
the piece that the macro asks for comes out of the video card. There is no package in between, so this asks Windows directly. An
object of Windows is a row of functions, and the numbers with do() and get() are places in that row. Those places, and the numbers of
the kinds of objects, come from the headers of Windows.
"""
from __future__ import annotations

import ctypes
import functools
import logging
import sys
import threading
import time
import uuid
from ctypes import POINTER, c_int, c_int64, c_long, c_ubyte, c_uint, c_void_p, c_wchar_p, pointer
from types import SimpleNamespace

import cv2
import numpy as np

log = logging.getLogger(__name__)


def _kind(number: str):
    return (c_ubyte * 16)(*uuid.UUID(number).bytes_le)


ASK, LET_GO = 0, 2  # every object has these: for another kind of the same object, and when nobody needs it anymore
WINDOWS = _kind("3628e81b-3cac-4c60-b7f4-23ce0e0c3356")  # IGraphicsCaptureItemInterop
WINDOW = _kind("79c3f95b-31f7-4ec2-a464-632ef5d30760")  # IGraphicsCaptureItem
POOLS = _kind("589b103f-6bbc-5df5-a991-02e28b3b66d5")  # IDirect3D11CaptureFramePoolStatics2
MOUSE = _kind("2c39ae40-7d2e-5044-804e-8b6799d4cf9e")  # IGraphicsCaptureSession2
LINE = _kind("f2cdd966-22ae-5ea1-9596-3a289344c3be")  # IGraphicsCaptureSession3
PACE = _kind("67c0ea62-1f85-5061-925a-239be0ac09cb")  # IGraphicsCaptureSession5
PERMISSION = _kind("743ed370-06ec-5040-a58a-901f0f757095")  # IGraphicsCaptureAccessStatics
QUESTION = _kind("00000036-0000-0000-c000-000000000046")  # IAsyncInfo
CLOSABLE = _kind("30d5a829-7fa4-4026-83bb-d75bae4ea99e")  # IClosable
CARD = _kind("54ec77fa-1377-44e6-8c32-88fd5f44c84c")  # IDXGIDevice
DEVICE = _kind("a37624ab-8d5f-4650-9d3e-9eae3d9bc670")  # IDirect3DDevice
INSIDE = _kind("a9b3d012-3df2-4ee3-b8d1-8695f457d3c1")  # IDirect3DDxgiInterfaceAccess
TEXTURE = _kind("6f15aaf2-d208-4e89-9ab4-489535d34f9c")  # ID3D11Texture2D
COLOURS = 87  # a byte for blue, green, red, and one that nobody needs

CALL = getattr(ctypes, "WINFUNCTYPE", ctypes.CFUNCTYPE)  # the tests also run on Linux


class Size(ctypes.Structure):
    _fields_ = [("wide", c_int), ("high", c_int)]


class About(ctypes.Structure):  # D3D11_TEXTURE2D_DESC
    _fields_ = [(name, c_uint) for name in ("wide", "high", "levels", "number", "colours", "samples", "quality", "use", "bound", "reading", "more")]


class Box(ctypes.Structure):  # D3D11_BOX
    _fields_ = [(name, c_uint) for name in ("left", "top", "front", "right", "bottom", "back")]


class Pixels(ctypes.Structure):  # D3D11_MAPPED_SUBRESOURCE
    _fields_ = [("start", c_void_p), ("row", c_uint), ("all", c_uint)]


def _well(result: int) -> None:
    if result < 0:
        raise OSError(f"Windows said {result & 0xFFFFFFFF:08X}")


class Object:
    """An object of Windows. It's there until let_go()."""

    def __init__(self, place: int) -> None:
        self.place = place  # in the memory

    def do(self, number: int, *needs, gives: type | None = c_long) -> None:
        """Calls one of its functions. What that needs has to have the right type of ctypes."""
        row = ctypes.cast(self.place, POINTER(POINTER(c_void_p))).contents
        result = CALL(gives, c_void_p, *map(type, needs))(row[number])(self.place, *needs)
        if gives is c_long:
            _well(result)

    def get(self, number: int, *needs) -> Object:
        """The same, for a function that gives another object."""
        found = c_void_p()
        self.do(number, *needs, pointer(found))
        return _object(found)

    def let_go(self) -> None:
        self.do(LET_GO, gives=None)


def _object(found: c_void_p) -> Object:
    if not found.value:
        raise OSError("Windows gave nothing")
    return Object(found.value)


@functools.cache
def _functions() -> SimpleNamespace:
    """The functions of Windows that give the first objects."""
    log.info("This is Windows %s.%s.%s", *sys.getwindowsversion().platform_version)
    combase, ole32, d3d11 = (ctypes.WinDLL(name) for name in ("combase", "ole32", "d3d11"))
    out = POINTER(c_void_p)
    found = {}
    for library, name, needs in (
        (combase, "WindowsCreateString", (c_wchar_p, c_uint, out)),
        (combase, "WindowsDeleteString", (c_void_p,)),
        (combase, "RoGetActivationFactory", (c_void_p, c_void_p, out)),
        (ole32, "CoIncrementMTAUsage", (out,)),
        (d3d11, "D3D11CreateDevice", (c_void_p, c_uint, c_void_p, c_uint, c_void_p, c_uint, c_uint, out, c_void_p, out)),
        (d3d11, "CreateDirect3D11DeviceFromDXGIDevice", (c_void_p, out)),
    ):
        function = found[name] = getattr(library, name)
        function.restype, function.argtypes = c_long, needs
    _well(found["CoIncrementMTAUsage"](pointer(c_void_p())))  # so that every thread can use these objects
    return SimpleNamespace(**found)


class Recording:
    """Gives pictures of the game in this window, until close(). The game starts at `left` and `top` of it, because a title bar is also a
    part of a window. Use it from a single thread."""

    QUIET = 0.5  # seconds. A game always draws, so when nothing new comes for this long, something is wrong

    def __init__(self, window: int, left: int, top: int, wide: int, high: int) -> None:
        self._windows = _functions()
        self._place = left, top, wide, high
        self._size = Size()  # of the whole window
        self._kept: list[Object] = []
        self._closable: list[Object] = []
        self._newest: Object | None = None  # the last picture that the game drew. It's still in the video card
        self._came = 0.0  # when that was
        self._over = False
        self._lock = threading.Lock()
        self._follower = threading.Thread(target=self._follow, name="follow the game", daemon=True)
        try:
            self._start(window)
            drawn, end = 0, time.perf_counter() + 1
            while drawn < 3:  # with only one it could be a picture that never changes
                if time.perf_counter() > end:
                    raise OSError("Windows gives no new pictures of the game")
                time.sleep(0.005)
                drawn += self._take()
            self._newest.do(8, pointer(self._size))
            self._has_to_fit()
        except BaseException:
            self.close()
            raise
        self._follower.start()

    # ---------------------------------------------------------- starting and stopping

    def _keep(self, one: Object) -> Object:
        self._kept.append(one)
        return one

    def _maker(self, name: str, kind) -> Object:
        """What makes the objects with this name."""
        name, text, found = f"Windows.Graphics.Capture.{name}", c_void_p(), c_void_p()
        _well(self._windows.WindowsCreateString(name, len(name), pointer(text)))
        try:
            _well(self._windows.RoGetActivationFactory(text, ctypes.addressof(kind), pointer(found)))
        finally:
            self._windows.WindowsDeleteString(text)
        return self._keep(_object(found))

    def _start(self, window: int) -> None:
        device, context, found = c_void_p(), c_void_p(), c_void_p()
        _well(self._windows.D3D11CreateDevice(None, 1, None, 0x20, None, 0, 7, pointer(device), None, pointer(context)))
        device, self._context = self._keep(_object(device)), self._keep(_object(context))
        card = self._keep(device.get(ASK, pointer(CARD)))
        _well(self._windows.CreateDirect3D11DeviceFromDXGIDevice(card.place, pointer(found)))
        shared = self._keep(self._keep(_object(found)).get(ASK, pointer(DEVICE)))

        item = self._keep(self._maker("GraphicsCaptureItem", WINDOWS).get(3, c_void_p(window), pointer(WINDOW)))
        item.do(7, pointer(self._size))
        self._has_to_fit()
        pools = self._maker("Direct3D11CaptureFramePool", POOLS)
        self._pool = self._keep(pools.get(6, c_void_p(shared.place), c_int(COLOURS), c_int(3), self._size))
        session = self._keep(self._pool.get(10, c_void_p(item.place)))
        self._closable = [self._pool, session]
        self._keep(session.get(ASK, pointer(MOUSE))).do(7, c_ubyte(0))  # without your mouse on it
        self._ask_nicely()
        # Only newer versions of Windows can do these: no yellow line around the game, and up to 200 pictures per second instead of 60
        for kind, value in ((LINE, c_ubyte(0)), (PACE, c_int64(50_000))):
            try:
                self._keep(session.get(ASK, pointer(kind))).do(7, value)
            except OSError:
                pass
        about = About(*self._place[2:], 1, 1, COLOURS, 1, 0, 3, 0, 0x20000, 0)  # where a piece of a picture goes to be read
        self._paper = self._keep(device.get(5, pointer(about), c_void_p()))
        session.do(6)

    def _has_to_fit(self) -> None:
        left, top, wide, high = self._place
        if left + wide > self._size.wide or top + high > self._size.high:
            raise OSError(f"a game of {wide} by {high} at {left}, {top} doesn't fit in a window of {self._size.wide} by {self._size.high}")

    def _ask_nicely(self) -> None:
        """Windows wants to be asked first whether that yellow line can go. It answers that by itself, so you don't see anything."""
        try:
            question = self._keep(self._keep(self._maker("GraphicsCaptureAccess", PERMISSION).get(6, c_int(0))).get(ASK, pointer(QUESTION)))
            state, end = c_int(0), time.perf_counter() + 1
            while not state.value and time.perf_counter() < end:
                time.sleep(0.002)
                question.do(7, pointer(state))
        except OSError:
            pass

    def close(self) -> None:
        """Windows 10 sometimes never comes back from this. So it happens in the background, and that can't take longer than a second."""
        self._over = True
        helper = threading.Thread(target=self._stop, name="stop recording", daemon=True)
        helper.start()
        helper.join(1)
        if helper.is_alive():
            log.info("Windows takes long to stop with this")

    def _stop(self) -> None:
        try:
            if self._follower.is_alive():
                self._follower.join()
            if self._newest:
                self._newest.let_go()
            for one in self._closable:
                closing = one.get(ASK, pointer(CLOSABLE))
                closing.do(6)
                closing.let_go()
            for one in reversed(self._kept):
                one.let_go()
        except Exception:
            log.exception("This couldn't be stopped")

    # ---------------------------------------------------------- pictures

    def _follow(self) -> None:
        """Windows only keeps a few pictures. The next ones get lost until somebody takes those, so this does that all the time."""
        while not self._over:
            try:
                with self._lock:
                    self._take()
            except OSError:
                return  # the next picture() finds that out too
            time.sleep(0.005)

    def _take(self) -> int:
        """Takes what the game drew since the last time, and only keeps the newest one. Gives how many there were."""
        count, found = 0, c_void_p()
        while True:
            self._pool.do(7, pointer(found))
            if not found.value:
                return count
            if self._newest:
                self._newest.let_go()
            self._newest, self._came = Object(found.value), time.perf_counter()
            count += 1

    def picture(self, x: int, y: int, w: int, h: int) -> np.ndarray | None:
        """What a part of the game shows right now, as blue, green and red. Nothing when the game didn't draw for a while."""
        left, top, wide, high = self._place
        with self._lock:
            self._take()
            if not self._newest or time.perf_counter() - self._came > self.QUIET or min(x, y) < 0 or x + w > wide or y + h > high:
                return None
            size, pixels, paper, none = Size(), Pixels(), c_void_p(self._paper.place), c_uint(0)
            self._newest.do(8, pointer(size))
            if (size.wide, size.high) != (self._size.wide, self._size.high):
                raise OSError(f"the window became {size.wide} by {size.high}")
            held = [self._newest.get(6)]
            try:
                held.append(held[0].get(ASK, pointer(INSIDE)))
                held.append(held[1].get(3, pointer(TEXTURE)))
                box = Box(left + x, top + y, 0, left + x + w, top + y + h, 1)
                self._context.do(46, paper, none, none, none, none, c_void_p(held[2].place), none, pointer(box), gives=None)
                self._context.do(14, paper, none, c_int(1), none, pointer(pixels))  # waits until the video card is done with that
            finally:
                for one in reversed(held):
                    one.let_go()
            try:
                rows = (c_ubyte * (pixels.row * h)).from_address(pixels.start)
                return cv2.cvtColor(np.ndarray((h, w, 4), np.uint8, rows, strides=(pixels.row, 4, 1)), cv2.COLOR_BGRA2BGR)
            finally:
                self._context.do(15, paper, none, gives=None)


class OnlyRoblox:
    """The pictures for the macro, in place of Camera in game.py. They come from the Roblox window itself. When Windows can't do that, or
    when something isn't right, they come from the screen."""

    ALIKE = 0.55  # how much of the details has to be the same on the screen. The rest can be covered by something on top of the game
    SLOW = 0.03  # the most seconds for one picture

    def __init__(self, game, screen) -> None:
        self._game, self._screen = game, screen
        self._recording: Recording | None = None
        self._tried = False
        self._from_window = self._from_screen = 0  # how many pictures
        self._seconds = 0.0

    def _begin(self) -> None:
        """Starts, and looks whether that really gives what is on the screen, and fast enough."""
        _, _, wide, high = self._game.area()
        window, left, top = self._game.corner()
        recording = self._recording = Recording(window, left, top, wide, high)
        for _ in range(3):  # because something can just be moving
            alike = self._alike(recording.picture(0, 0, wide, high), self._screen.picture(0, 0, wide, high))
            if alike >= self.ALIKE:
                break
        else:
            raise OSError(f"only {alike:.0%} of it is the same as on the screen")
        start = time.perf_counter()
        for _ in range(5):
            recording.picture(wide // 2 - 100, high // 20, 200, 60)
        seconds = (time.perf_counter() - start) / 5
        if seconds > self.SLOW:
            raise OSError(f"one picture takes {seconds:.3f} s")
        log.info("Looking at the Roblox window itself. One picture takes %.1f ms, and %.0f%% is the same as on the screen", seconds * 1000, alike * 100)

    @staticmethod
    def _alike(window: np.ndarray | None, screen: np.ndarray) -> float:
        """How much of the details is the same as on the screen, from 0 to 1. Only the details, because an even sky looks the same
        everywhere. So with a picture of another place this is almost nothing."""
        if window is None:
            return 0.0
        window, screen = window[::8].astype(np.int16), screen[::8].astype(np.int16)
        details = np.abs(window[:, 2:] - window[:, :-2]).max(axis=2) > 24
        same = np.abs(window - screen).max(axis=2)[:, 2:] <= 24
        return float(same[details].mean()) if details.any() else 0.0

    def _carefully(self, do, *needs):
        """After the first problem all pictures come from the screen."""
        try:
            return do(*needs)
        except Exception as problem:
            log.info("Looking at the screen, because %s", problem, exc_info=True)
            if self._recording:
                self._recording.close()
                self._recording = None

    def picture(self, x: int, y: int, w: int, h: int) -> np.ndarray:
        if not self._tried:  # not earlier, because before the first look there can still be another window in front of the game
            self._tried = True
            self._carefully(self._begin)
        if self._recording:
            start = time.perf_counter()
            found = self._carefully(self._recording.picture, x, y, w, h)
            if found is not None:
                self._from_window += 1
                self._seconds += time.perf_counter() - start
                return found
        self._from_screen += 1
        return self._screen.picture(x, y, w, h)

    def close(self) -> None:
        each = self._seconds / max(1, self._from_window)
        log.info("Pictures of the Roblox window itself: %s, %.1f ms each. Of the screen: %s", self._from_window, each * 1000, self._from_screen)
        if self._recording:
            self._recording.close()
        self._screen.close()
