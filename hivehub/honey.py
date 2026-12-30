"""Your honey: reads the number at the top of the game every 30 seconds, and keeps every reading in a small file."""
from __future__ import annotations

import logging
import re
import threading
import time
from collections import Counter
from pathlib import Path
from typing import Callable

import cv2
import numpy as np

log = logging.getLogger(__name__)

# The dark field with the number, measured from the top middle of the game at 100%: left, top, width and height.
PLACE = (-241, 23, 221, 34)
# The number has its own room in there, and behind it is what you make in a second. When the number gets longer the game
# makes it smaller, so that it always just fits. Only the letters of a short number don't get bigger than this.
ROOM, FITS, BIGGEST = 133.5, 125, 21
# How wide a digit and a comma are in the letters of the game, when those are 1 high.
DIGIT, COMMA = 0.531875, 0.306875

_ALIKE = str.maketrans({**dict.fromkeys("Oo", "0"), **dict.fromkeys("Il|!", "1"), **dict.fromkeys("\uff0c\u3001\u3002\uff0e.\u00b7'\u2019`\u00b4:;", ",")})


def number_in(text: str) -> int | None:
    """'12,345,678,901 (+23,456/sec)' gives 12345678901. When it isn't a complete number it gives nothing."""
    found = re.fullmatch(r"(\d{1,3}(?:,\d{3})*)(?:\(.*)?", re.sub(r"\s+", "", text).translate(_ALIKE))
    return int(found[1].replace(",", "")) if found else None


class Digits:
    """The ten digits as the game draws them, to check whether a picture really shows the number that was read."""

    SIZE = 48  # the letters are compared at this size

    def __init__(self) -> None:
        sheet = cv2.imdecode(np.frombuffer((Path(__file__).parent / "pictures" / "digits.png").read_bytes(), np.uint8), cv2.IMREAD_GRAYSCALE)
        cells = [cell.astype(np.float32) / 255 for cell in np.split(sheet, 10, axis=1)]
        ink = [np.flatnonzero(cell.max(axis=0) > 0.5) / cell.shape[1] * DIGIT for cell in cells]
        self._sides = [(columns[0], columns[-1]) for columns in ink]  # where the ink of each digit starts and ends
        size = round(DIGIT * self.SIZE), round(cells[0].shape[0] / cells[0].shape[1] * DIGIT * self.SIZE)
        self._cells = [cv2.resize(cell, size, interpolation=cv2.INTER_AREA) for cell in cells]

    def are_in(self, picture: np.ndarray, honey: int, scale: float) -> bool:
        text, room = f"{honey:,}", picture[:, : round(ROOM * scale)].astype(np.float32)
        yellow = np.clip((room[:, :, 2] - room[:, :, 0]) / 127, 0, 1)  # the edge of the letters and the field are grey
        columns, rows = np.flatnonzero(yellow.max(axis=0) > 0.5), np.flatnonzero(yellow.max(axis=1) > 0.5)
        if not len(columns):
            return False
        starts = np.cumsum([0] + [COMMA if letter == "," else DIGIT for letter in text])
        first, last = self._sides[int(text[0])][0], starts[-2] + self._sides[int(text[-1])][1]
        size = (columns[-1] - columns[0]) / (last - first)
        if not 0.95 < size / scale / min(BIGGEST, FITS / starts[-1]) < (1.03 if FITS / starts[-1] < BIGGEST else 2):
            return False  # so there is more or less than this number
        zoom, (high, wide) = self.SIZE / size, self._cells[0].shape
        big = cv2.copyMakeBorder(cv2.resize(yellow, None, fx=zoom, fy=zoom, interpolation=cv2.INTER_CUBIC), 6, 40, 6, 40, cv2.BORDER_CONSTANT)
        top, left = round(rows[0] * zoom) + 6, (columns[0] * zoom) - first * self.SIZE + 6
        for letter, start in zip(text, starts):
            if letter != ",":
                x, y = max(0, round(left + start * self.SIZE) - 3), max(0, top - 3)
                here = big[y : y + high + 6, x : x + wide + 6]
                alike = [cv2.matchTemplate(here, cell, cv2.TM_CCOEFF_NORMED).max() for cell in self._cells]
                if max(alike) != alike[int(letter)] or max(alike) < 0.8:
                    return False
        return True


_digits: Digits | None = None


def read(picture: np.ndarray, reader, scale: float) -> tuple[int | None, bool]:
    """The number on a picture of the field when two different looks agree about it, and whether the picture really shows it."""
    global _digits
    _digits = _digits or Digits()
    seen = Counter()
    for wide, trim, stretch in ((ROOM, 0, 1.5), (ROOM, 0.1, 2.0), (ROOM, 0.15, 1.0), (PLACE[2], 0, 2.0), (ROOM, 0, 2.5)):
        cut = round(picture.shape[0] * trim)
        part = picture[cut : picture.shape[0] - cut, : round(wide * scale)]
        zoom = 48 / part.shape[0]
        value = number_in(reader.line(cv2.resize(part, None, fx=zoom * stretch, fy=zoom, interpolation=cv2.INTER_CUBIC)))
        if value is not None:
            seen[value] += 1
            if seen[value] == 2:
                return value, _digits.are_in(picture, value, scale)
    return None, False


def place(width: int, scale: float) -> tuple[int, int, int, int]:
    """Left, top, width and height of the field, in a game window that is this wide."""
    left, top, wide, high = (round(v * scale) for v in PLACE)
    return width // 2 + left, top, wide, high


# The left and right side of the dark fields behind Honey and Pollen, counted from the middle of the game at 100%
SIDES = np.array([-241, -20, 59, 280])


def scale_of(top: np.ndarray, about: float) -> float:
    """How big the game draws its texts and buttons: 1.5 is 150%. That should be the display scaling of Windows. When the fields
    behind your honey and pollen say something else, that is right. `top` is a picture of the top of the game, over its whole width.
    """
    high, wide = top.shape[:2]

    def fits(scale: float) -> float:
        rows = np.linspace(29 * scale, 50 * scale, 8).astype(int)
        across = wide / 2 + SIDES * scale
        if rows[-1] >= high or across[-1] + 4 * scale >= wide:
            return 0.0
        beside, inside = (
            np.median(top[rows][:, np.rint(across + away * 3 * scale).astype(int)].mean(axis=2), axis=0) for away in (np.array([-1, 1, -1, 1]), np.array([1, -1, 1, -1]))
        )
        return float((beside - inside).min())  # the box around a field is a lot lighter than the field

    if fits(about) > 40:
        return about
    tries = [(fits(scale), scale) for scale in np.geomspace(0.5, 4, 600)]
    most = max(tries)[0]
    if most < 40:
        return about
    scale = float(np.median([scale for fit, scale in tries if fit > most * 0.8]))
    return round(scale * 20) / 20 if abs(scale * 20 - round(scale * 20)) < 0.4 else scale  # Windows doesn't have 1.507


# ---------------------------------------------------------- keeping them


def without_misreads(readings: list[tuple[float, int]], last_is_right: bool = False) -> list[tuple[float, int]]:
    """Leaves out numbers that are a thousand times lower or higher than the ones before, when that was only for a moment."""
    good, i = [], 0
    while i < len(readings):
        if good and not good[-1][1] / 1000 <= readings[i][1] <= max(good[-1][1], 1000) * 1000:
            last = good[-1][1]
            back = next((j for j in range(i + 1, min(i + 60, len(readings))) if last / 2 <= readings[j][1] <= last * 1000), None)
            if back or i == len(readings) - 1 and not last_is_right:
                i = back or i + 1
                continue
        good.append(readings[i])
        i += 1
    return good


class Diary:
    """All readings, from old to new, as (time, honey). One line in the file for each of them."""

    def __init__(self, file: Path) -> None:
        self._file, self._one = file, threading.Lock()
        self.doubt: int | None = None  # a number that is very different from the last one, until it's there again
        self.readings: list[tuple[float, int]] = []
        try:
            lines = file.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            lines = []
        for line in lines:
            found = re.fullmatch(r"(\d+(?:\.\d+)?) (\d+)", line.strip())
            if found:
                self.readings.append((float(found[1]), int(found[2])))
        self.readings.sort()
        self._clean(without_misreads(self.readings))

    def add(self, honey: int, at: float | None = None) -> bool:
        """Keep a reading. When it's very different from the last one it could be misread, so then it has to be there twice."""
        at = at or time.time()
        with self._one:
            if self.readings:
                before, last = self.readings[-1]
                if at <= before or honey == last and at - before < 5:
                    self.doubt = None
                    return False
                if not last * 0.5 <= honey <= last * 3 + 1_000_000:
                    if self.doubt is None or not self.doubt * 0.7 <= honey <= self.doubt * 1.4 + 1000:
                        self.doubt = honey
                        return False
            self.doubt = None
            self.readings.append((at, honey))
            try:
                self._file.parent.mkdir(parents=True, exist_ok=True)
                with self._file.open("a", encoding="utf-8") as file:
                    file.write(f"{at:.0f} {honey}\n")
            except OSError:
                log.exception("Your honey couldn't be saved")
            self._clean(without_misreads(self.readings[-80:], last_is_right=True), 80)
            return True

    def _clean(self, good: list[tuple[float, int]], of_last: int = 0) -> None:
        """Keep only the good ones, of all readings or of the last so many."""
        good = self.readings[:-of_last] + good if of_last else good
        if len(good) == len(self.readings):
            return
        log.info("Left out %s misread numbers", len(self.readings) - len(good))
        self.readings[:] = good
        new = self._file.with_suffix(".new")
        try:
            new.write_text("".join(f"{at:.0f} {honey}\n" for at, honey in good), encoding="utf-8")
            new.replace(self._file)
        except OSError:
            new.unlink(missing_ok=True)


class Watch:
    """Reads your honey every 30 seconds while Roblox is open. It only looks, and never touches the mouse or keyboard."""

    EVERY = 30  # seconds
    AGAIN = 1  # so soon it looks again when it didn't work

    def __init__(self, game, camera: Callable, reader: Callable, diary: Diary, tell: Callable[..., None]) -> None:
        self._game, self._new_camera, self._reader, self._diary, self._tell = game, camera, reader, diary, tell
        self._camera = None
        self.busy = False  # while the macro runs
        self.problem = ""  # why it doesn't work now
        self._tries = 0
        self._sure = False  # whether the digits could be checked before. If they never can, it has to do without that
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name="honey", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def _run(self) -> None:
        after = time.monotonic() + 1
        while not self._stop.wait(0.1):
            now = time.monotonic()
            if self.busy:
                after, self.problem = min(after, now + 1), ""
            elif now >= after:
                try:
                    self.problem = self._look()
                except Exception:  # such as when the screen is locked, or got another size
                    if not self._tries:
                        log.exception("Your honey couldn't be read")
                    self._camera, self.problem = None, "The game can't be seen now."
                if self.problem:
                    self._tries += 1
                    after = now + self.AGAIN + min(3, self._tries // 10)
                else:
                    self._tries = 0
                    after = max(after, now - 1) + self.EVERY

    def _look(self) -> str:
        """Reads your honey now. Gives nothing when that worked, and otherwise why it didn't."""
        if not self._game.find():
            return "Roblox isn't open."
        if self._game.minimised():
            return "Roblox is minimised."
        width, scale = self._game.area()[2], self._game.scale()
        where = place(width, scale)
        hidden, honey, sure = not self._game.can_be_seen(*where), None, False
        if not hidden:
            self._camera = self._camera or self._new_camera()
            honey, sure = read(self._camera.picture(*where), self._reader(), scale)
        if hidden or not sure and self._tries % 4 == 3:  # Windows doesn't always know that something is in front of it
            behind = self._game.from_behind(*where)
            if behind is not None:
                other, sure = read(behind, self._reader(), scale)
                honey = other if sure or hidden else honey
        self._sure |= sure
        if honey is None or not sure and (self._sure or self._tries < 8):
            if self._tries == 5:
                log.info("Your honey couldn't be read, it looks like %s", honey)
            return "Another window is in front of your honey." if hidden else "The honey counter can't be read now."
        if self._diary.add(honey):
            self._tell("honey")
        return "" if self._diary.doubt is None else "Looking once more."
