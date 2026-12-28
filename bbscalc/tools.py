"""Everything a macro can do. The names in words() are the words you can use in a macro file.

Places are always in pixels of the game window, counted from its top left corner. A macro usually
multiplies them by scale(), so that they are right with every display scaling.
"""
from __future__ import annotations

import logging
import re
import threading
import time
from typing import Callable

import cv2
import numpy as np

from . import comb
from .files import PHOTOS
from .honey import place as honey_place
from .honey import read as read_honey
from .reader import Reader, has_words, to_number

log = logging.getLogger(__name__)


class Stopped(Exception):
    """You pressed Stop or F3."""


class GameClosed(Exception):
    """The Roblox window went away."""


class Finished(Exception):
    """The macro says it is done, or that it can't go on."""

    def __init__(self, ok: bool, title: str, detail: str) -> None:
        super().__init__(title)
        self.ok, self.title, self.detail = ok, title, detail


class Picture:
    """A piece of the game window at one moment."""

    __slots__ = ("pixels", "x", "y", "w", "h")

    def __init__(self, pixels: np.ndarray, x: int, y: int) -> None:
        self.pixels, self.x, self.y, self.h, self.w = pixels, x, y, *pixels.shape[:2]


class Line:
    """One line of text in the game window."""

    __slots__ = ("text", "x", "y", "w", "h")

    def __init__(self, text: str, x: int, y: int, w: int, h: int) -> None:
        self.text, self.x, self.y, self.w, self.h = text, x, y, w, h


class Tools:
    """Runs in the background thread of runner.py.

    Every action goes through wait(), which checks many times per second whether you want to stop and
    whether Roblox is still in front. When it isn't, all keys are released and the macro pauses, so
    nothing is ever typed into another program. After free() Roblox doesn't have to be in front anymore.
    """

    def __init__(self, game, camera, reader: Reader, stop: threading.Event, tell: Callable[..., None]) -> None:
        self._game, self._camera, self._reader, self._stop, self._tell = game, camera, reader, stop, tell
        self._paused = 0.0  # seconds spent paused so far
        self._busy = True  # whether it needs the game, or only reads pictures that it already has
        self._photos = 0

    @staticmethod
    def names() -> set[str]:
        return {name for name in vars(Tools) if not name.startswith("_") and name not in ("names", "words")}

    def words(self) -> dict[str, Callable]:
        return {name: getattr(self, name) for name in self.names()}

    # ---------------------------------------------------------- time

    def clock(self) -> float:
        """Seconds that go by while playing. Stands still during a pause."""
        return time.perf_counter() - self._paused

    def wait(self, seconds: float) -> None:
        end = self.clock() + seconds
        while True:
            self._check()
            left = end - self.clock()
            if left <= 0:
                return
            time.sleep(min(left, 0.015))

    # ---------------------------------------------------------- keys and mouse

    def press(self, key: str, times: int = 1) -> None:
        for _ in range(times):
            self.hold(key, 0.09)
            self.wait(0.07)

    def hold(self, keys: str, seconds: float, until: Callable[[], bool] | None = None) -> None:
        """Hold one key, or a few at once: hold("w+d", 2).

        `until` is a function that gets called again and again. The keys go up as soon as it gives True.
        """
        self._need_game()  # makes sure Roblox is in front before the first key goes down
        end = self.clock() + seconds
        for key in keys.split("+"):
            self._game.key_down(key)
        while until and self.clock() < end:
            if until():
                end = 0
            self.wait(0)
        self.wait(end - self.clock())
        for key in keys.split("+"):
            self._game.key_up(key)

    def mouse(self, x: float, y: float) -> None:
        self._need_game()
        self._game.move_mouse(round(x), round(y))

    def click(self, x: float | None = None, y: float = 0, times: int = 1, quick: bool = False) -> None:
        """Without a place it clicks where the mouse already is. With quick=True it doesn't wait for the game. Then
        the macro has to look whether it worked."""
        if x is None:
            self._need_game()
        else:
            self.mouse(x, y)
            self.wait(0.03 if quick else 0.1)
        for _ in range(times):
            self._game.mouse_down()
            self.wait(0.05 if quick else 0.08)
            self._game.mouse_up()
            self.wait(0.02 if quick else 0.12)

    def drag(self, x: float, y: float, to_x: float, to_y: float, seconds: float = 0.3) -> None:
        """Hold the left mouse button at one place and let go at another."""
        self.mouse(x, y)
        self.wait(0.1)
        self._game.mouse_down()
        start = self.clock()
        while self.clock() - start < seconds:
            part = (self.clock() - start) / max(0.01, seconds)
            self.mouse(x + (to_x - x) * part, y + (to_y - y) * part)
            self.wait(0.015)
        self.mouse(to_x, to_y)
        self.wait(0.1)
        self._game.mouse_up()

    def scroll(self, notches: int) -> None:
        """Turn the mouse wheel: up when notches is above zero, down when it is below."""
        for _ in range(abs(notches)):
            self._need_game()
            self.wait(0.01)
            self._game.scroll(1 if notches > 0 else -1)

    def free(self) -> None:
        """Give the mouse and keyboard back, when the macro only has to read what it already saw."""
        self._game.let_go()
        self._busy = False
        self._tell("free")

    # ---------------------------------------------------------- looking

    def width(self) -> int:
        return self._game.area()[2]

    def height(self) -> int:
        return self._game.area()[3]

    def scale(self) -> float:
        """The display scaling of Windows: 1.5 means 150%."""
        return self._game.scale()

    def look(self, x: float = 0, y: float = 0, w: float | None = None, h: float | None = None) -> Picture:
        """Take a picture of a part of the game window, or of all of it."""
        self._need_game()
        width, height = self.width(), self.height()
        left, top = min(width - 1, max(0, round(x))), min(height - 1, max(0, round(y)))
        right = width if w is None else max(left + 1, min(width, round(x + w)))
        bottom = height if h is None else max(top + 1, min(height, round(y + h)))
        return Picture(self._camera.picture(left, top, right - left, bottom - top), left, top)

    def part(self, picture: Picture, x: float, y: float, w: float, h: float) -> Picture:
        """A smaller piece of a picture. The place is still counted from the corner of the game window."""
        left, top = max(0, round(x) - picture.x), max(0, round(y) - picture.y)
        right, bottom = max(left + 1, round(x + w) - picture.x), max(top + 1, round(y + h) - picture.y)
        return Picture(picture.pixels[top:bottom, left:right], picture.x + left, picture.y + top)

    def read(self, picture: Picture, shortest: float = 0, longest: float = 99999) -> list[Line]:
        """Every line of text, from top to bottom. Skipping lines by their width makes it faster."""
        found = self._reader.lines(picture.pixels, max(1.0, self.scale()), shortest, longest)
        lines = [Line(t, picture.x + left, picture.y + top, r - left, b - top) for t, left, top, r, b in found]
        log.info("Read %s", [one.text for one in lines])
        self.wait(0)
        return lines

    def line(self, picture: Picture, sure: bool = False) -> str:
        """The text on a picture of one line. With sure=True it is empty unless two looks agree."""
        text = self._reader.sure_line(picture.pixels) if sure else self._reader.line(picture.pixels)
        log.info("Line %r", text)
        self.wait(0)
        return text

    def colour(self, picture: Picture, x: float, y: float) -> list[int]:
        """Red, green and blue at one place."""
        pixels = picture.pixels
        down = min(pixels.shape[0] - 1, max(0, round(y) - picture.y))
        across = min(pixels.shape[1] - 1, max(0, round(x) - picture.x))
        return [int(v) for v in pixels[down, across][::-1]]

    def share(self, picture: Picture, colour: list[int], reach: int = 25) -> float:
        """How much of a picture has about this colour, from 0 to 1."""
        apart = np.abs(picture.pixels.astype(np.int16) - np.array(colour[::-1], np.int16)).max(axis=2)
        return float((apart <= reach).mean())

    def alike(self, one: Picture, other: Picture, reach: int = 25) -> float:
        """How much of two pictures of the same size looks the same, from 0 to 1."""
        if one.pixels.shape != other.pixels.shape:
            return 0.0
        apart = np.abs(one.pixels.astype(np.int16) - other.pixels.astype(np.int16)).max(axis=2)
        return float((apart <= reach).mean())

    def face(self, picture: Picture) -> str:
        """The name of the bee whose face is on a small square picture. Empty when it is none of them."""
        return self._reader.face(picture.pixels)

    def find_hive(self, picture: Picture) -> list:
        """Where your open hive is on a picture of the whole game: [size, right, down, slots]. The game doesn't always show
        it at the same size. `slots` is how many slots are unlocked in each of the 5 columns, from the bottom to the top."""
        place = comb.find(picture.pixels)
        slots = comb.slots(picture.pixels, place)
        log.info("Hive %.3f of its usual size, %.0f to the right, %.0f down, fits %.2f, slots %s", *place, slots)
        if place[3] < comb.CLEAR:
            self.photo("hive that is hard to measure", picture)
        if place[3] <= comb.POOR or max(slots) - min(slots) > 1:
            slots = [10] * 5  # this can't be right, so rather look at too many slots than miss a bee
        return [*place[:3], slots]

    # ---------------------------------------------------------- text

    def has(self, words: str, text: str | list[Line]) -> bool:
        """Whether the words are in a text or in lines from read(). One misread letter is fine."""
        return has_words(words, text if isinstance(text, str) else " ".join(one.text for one in text))

    def match(self, pattern: str, text: str) -> list[str] | None:
        """Search with a regular expression. Gives the parts between brackets, or None."""
        found = re.search(pattern, text)
        return list(found.groups() or (found[0],)) if found else None

    def number(self, text: str) -> float | None:
        return to_number(text)

    def honey(self) -> int | None:
        """The honey that you have now, from the top of the game."""
        found = None
        for _ in range(3):
            self._need_game()
            found, sure = read_honey(self._camera.picture(*honey_place(self.width(), self.scale())), self._reader, self.scale())
            if sure:
                break
            found = None
            self.wait(0.08)
        log.info("Honey %s", found)
        return found

    # ---------------------------------------------------------- telling

    def step(self, title: str, detail: str = "", part: float | None = None) -> None:
        """Show what is happening, on top of the game. `part` is how much of it is done, from 0 to 1. Then the detail is in the bar."""
        log.info("Step %r %r", title, detail)
        self._tell("step", title=str(title)[:80], detail=str(detail)[:120], part=part)

    def add(self, **values) -> None:
        """Show a row of data in the window. The names become the columns of a table.

        With Row and Column (1 to 10 and 1 to 5) it becomes a cell of the hive instead. Adding the same
        cell again adds to what is already there. A value can be a list, also of pictures.
        """
        log.info("Row %s", values)
        self._tell("row", values={k: self._simple(v) for k, v in values.items()})

    def _simple(self, value):
        if isinstance(value, Picture):
            return value.pixels.copy()
        if isinstance(value, (list, tuple)):
            return [self._simple(one) for one in value[:50]]
        return value if isinstance(value, (int, float)) else str(value)[:300]

    def done(self, title: str, detail: str = "") -> None:
        raise Finished(True, str(title)[:200], str(detail)[:300])

    def fail(self, title: str, detail: str = "") -> None:
        raise Finished(False, str(title)[:200], str(detail)[:300])

    def note(self, text: str) -> None:
        """Write something in the log."""
        log.info("Note %s", str(text)[:1000])

    def photo(self, name: str, picture: Picture | None = None) -> None:
        """Save a picture of the game window in the photos folder, to find out what went wrong."""
        self._photos += 1
        if self._photos <= 200:
            PHOTOS.mkdir(parents=True, exist_ok=True)
            file = PHOTOS / (re.sub(r"[^\w -]", "", str(name))[:60] + ".png")
            file.write_bytes(cv2.imencode(".png", (picture or self.look()).pixels)[1].tobytes())

    # ---------------------------------------------------------- stopping and pausing

    def _need_game(self) -> None:
        self._busy = True
        self._check()

    def _should_stop(self) -> bool:
        return self._stop.is_set() or self._game.stop_key_pressed()

    def _check(self) -> None:
        """Stop or pause if needed."""
        if self._should_stop():
            raise Stopped
        if not self._busy or self._game.in_front():
            return
        # Windows can report "nothing in front" for an instant, so look twice.
        time.sleep(0.03)
        if self._game.in_front():
            return

        started = time.perf_counter() - 0.03
        keys, mouse = list(self._game.held), self._game.mouse_held
        self._game.let_go()
        self._tell("paused")
        while not self._game.in_front():
            if self._should_stop():
                raise Stopped
            if not self._game.find():
                raise GameClosed
            time.sleep(0.05)
        self._tell("resumed")
        time.sleep(0.3)  # give the click that brought Roblox back time to finish
        for key in keys:
            self._game.key_down(key)
        if mouse:
            self._game.mouse_down()
        self._paused += time.perf_counter() - started
