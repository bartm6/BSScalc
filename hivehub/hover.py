"""What is at the edges of the game: the round icons at the right of the hotbar, with what you wear and your vouchers, the text that
comes when the mouse is on one of them, and your permanent buffs in the top left corner.

Every size here is for a display scaling of 100%.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np

# The round icons are in rows of 4, from the bottom to the top. So far the first one is from the middle and from the bottom of the window.
ACROSS, FIRST, APART = 4, (277.4, 15.3), (30.9, 31.1)
ROWS = 7  # so many it looks for
RING, WITHIN = 12.2, 9.5  # how big the ring around an icon is, and a circle right inside of that
EVEN, OTHER = 15, 25  # how much the colours on a ring differ at most, and how much they differ from what is inside of it
LOOSE = 2.5  # so far all of them can be from where they should be

BUFF, CLEAR = 38, 20  # how big a buff is, and how much of that is above its number
ALIKE = 20  # so much its colours differ at most from the ones of its picture
_BUFFS = Path(__file__).parent / "pictures" / "buffs"


def _circles(pixels: np.ndarray, middles: np.ndarray, radius: float) -> np.ndarray:
    """The colours on a circle around each of these places, as [place, step, colour]."""
    around = np.arange(40) * 2 * np.pi / 40
    at = (middles[:, None] + radius * np.stack([np.cos(around), np.sin(around)], axis=1)).astype(np.float32)
    return cv2.remap(pixels, at[:, :, 0], at[:, :, 1], cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE).astype(np.float32)


def round_icons(pixels: np.ndarray, scale: float, middle: float, bottom: float) -> list[tuple[int, int, bool]]:
    """The round icons on this picture, from the top left one to the bottom right one, as (x, y, whether it's a voucher). `middle` and
    `bottom` are where those of the window are on it. Around an icon is a ring of one colour, and that is green for a voucher."""
    places = np.array([(middle + (FIRST[0] + APART[0] * i) * scale, bottom - (FIRST[1] + APART[1] * row) * scale) for row in reversed(range(ROWS)) for i in range(ACROSS)])
    steps = np.linspace(-LOOSE, LOOSE, 2 * round(1.5 * LOOSE * scale) + 1) * scale
    shifts = np.array([(right, down) for down in steps for right in steps])
    tries = (places[:, None] + shifts[None]).reshape(-1, 2)
    ring = _circles(pixels, tries, RING * scale)
    colour = np.median(ring, axis=1)
    apart = np.abs(ring - colour[:, None]).max(axis=2).mean(axis=1)
    other = (np.abs(_circles(pixels, tries, WITHIN * scale) - colour[:, None]).max(axis=2) > OTHER).mean(axis=1)
    apart[(other < 0.6) | (colour.max(axis=1) < 110)] = 255
    apart = apart.reshape(len(places), -1)
    found = []
    for i, best in enumerate(apart.argmin(axis=1)):
        if apart[i, best] < EVEN:
            x, y = places[i] + shifts[best]
            blue, green, red = colour[i * len(shifts) + best]
            found.append((round(x), round(y), bool(green > max(blue, red) + 50)))
    return found


def white_text(pixels: np.ndarray, scale: float) -> np.ndarray:
    """The text that the game shows in a dark box below the mouse, with only its letters: dark on white. You can see the game through
    that box, and without this that gets mixed up with them."""
    size = 2 * round(3.2 * scale) + 1  # more than how thick a letter is
    square = np.ones((size, size), np.uint8)
    bright = cv2.morphologyEx(pixels.min(axis=2), cv2.MORPH_TOPHAT, square).astype(np.float32)  # what is thin and white
    behind = cv2.dilate(cv2.morphologyEx(pixels.max(axis=2), cv2.MORPH_OPEN, square), square)  # the same place without that
    letters = 255 - np.clip((bright - 60) / 155, 0, 1) * 255
    letters[behind > 75] = 255
    return np.repeat(letters[:, :, None], 3, axis=2).astype(np.uint8)


def _above_its_number(square: np.ndarray) -> np.ndarray:
    return cv2.resize(square, (BUFF, BUFF), interpolation=cv2.INTER_AREA)[:CLEAR].astype(np.int16)


@lru_cache(maxsize=1)
def _buffs() -> dict[str, np.ndarray]:
    return {file.stem: _above_its_number(cv2.imdecode(np.frombuffer(file.read_bytes(), np.uint8), cv2.IMREAD_COLOR)) for file in sorted(_BUFFS.glob("*.png"))}


def buff(pixels: np.ndarray) -> tuple[float, str]:
    """Which permanent buff this looks like the most, from a picture of its square, with how much it differs from that before its name."""
    square = _above_its_number(pixels)
    found = []
    for name, known in _buffs().items():
        inside = known[2:-2, 2:-2]  # it can be a pixel off
        places = [square[down : down + CLEAR - 4, right : right + BUFF - 4] for down in range(5) for right in range(5)]
        found.append((float(min(np.abs(place - inside).mean() for place in places)), name))
    return min(found)
