"""Which stickers are on a picture of the Sticker Book, or of the Index with all of them.

They are recognised by their pictures. A sticker that is on your hive is see-through in the Sticker Book. So this compares in
what way a cell is different from an empty one, and not how much.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import NamedTuple

import cv2
import numpy as np

from .facts import stickers

PAPER, CELL, CHECK = (67, 205, 217), (56, 171, 181), (85, 178, 119)  # around the cells, in a cell, and behind a green check
IN_BOOK, IN_INDEX = (61, 56), (54, 52)  # how big a cell is, and the picture in it, when Windows is set to 100%
SMALL = 28  # the size at which they are compared
_PICTURES = Path(__file__).parent / "pictures" / "stickers"


class Sticker(NamedTuple):
    name: str  # empty when it isn't known
    x: int
    y: int
    w: int
    h: int
    stacked: bool  # whether it has a green check, because it's in the Sticker Stack


def _around(colour: tuple, pixels: np.ndarray, reach: int) -> np.ndarray:
    return np.abs(pixels.astype(np.int16) - colour).max(axis=2) <= reach


def cells(pixels: np.ndarray, scale: float) -> list[tuple[int, int, int, int]]:
    """The cells that are completely on the picture, from top to bottom, as (left, top, wide, high)."""
    there = (~_around(PAPER, pixels, 8)).astype(np.uint8)
    there = cv2.morphologyEx(there, cv2.MORPH_OPEN, np.ones((1, 2 * round(3 * scale) + 1), np.uint8))  # a letter of the text above can touch a cell
    _, _, found, _ = cv2.connectedComponentsWithStats(there, connectivity=4)
    sizes = [size * scale for size, _ in (IN_BOOK, IN_INDEX)]
    return sorted(
        ((int(x), int(y), int(w), int(h)) for x, y, w, h, area in found[1:] if area > 0.9 * w * h and any(max(abs(w - size), abs(h - size)) < 2.6 * scale for size in sizes)),
        key=lambda cell: (round(cell[1] / 20 / scale), cell[0]),
    )


@lru_cache(maxsize=1)
def _mask() -> np.ndarray:
    """What to compare: not the corners at the bottom, with a small icon or the green check."""
    mask = np.ones((SMALL, SMALL, 3), bool)
    mask[round(SMALL * 0.6) :, : round(SMALL * 0.45)] = False
    mask[round(SMALL * 0.6) :, round(SMALL * 0.6) :] = False
    return mask


def _compared(different: np.ndarray) -> np.ndarray:
    return cv2.resize(different, (SMALL, SMALL), interpolation=cv2.INTER_AREA)[_mask()]


@lru_cache(maxsize=4)
def _known(size: int) -> np.ndarray:
    """All stickers at this size, each in the way it differs from an empty cell."""
    found = []
    for one in stickers():
        icon = cv2.imdecode(np.frombuffer((_PICTURES / f"{one.name}.png").read_bytes(), np.uint8), cv2.IMREAD_UNCHANGED).astype(np.float32)
        solid = icon[:, :, 3:] / 255
        found.append(_compared(cv2.resize((icon[:, :, :3] - CELL) * solid, (size, size), interpolation=cv2.INTER_AREA)))
    found = np.stack(found)
    return found / np.linalg.norm(found, axis=1, keepdims=True)


def looks(pixels: np.ndarray, cell: tuple[int, int, int, int], scale: float) -> np.ndarray | None:
    """How much a cell looks like each of the stickers, from 0 to 1. None for an empty cell."""
    left, top, wide, high = cell
    size = round((IN_BOOK if wide > sum(IN_BOOK[:1] + IN_INDEX[:1]) / 2 * scale else IN_INDEX)[1] * scale)
    x, y = left + round((wide - size) / 2), top + round((high - size) / 2)
    tries = []
    for down in (-1, 0, 1):  # it can be a pixel off
        for right in (-1, 0, 1):
            part = pixels[max(0, y + down) : y + down + size, max(0, x + right) : x + right + size].astype(np.float32) - CELL
            tries.append(_compared(part))
    tries = np.stack(tries, axis=1)
    strong = np.linalg.norm(tries, axis=0)
    if strong.max() < 4 * np.sqrt(len(tries)):
        return None
    return (_known(size) @ (tries / np.maximum(strong, 1))).max(axis=1)


def find(pixels: np.ndarray, scale: float) -> list[Sticker]:
    """Every sticker on the picture, also the ones that aren't known. Not the empty cells."""
    found = []
    for cell in cells(pixels, scale):
        alike = looks(pixels, cell, scale)
        if alike is None:
            continue
        second, first = np.argsort(alike)[-2:]
        left, top, wide, high = cell
        corner = pixels[top + round(high * 0.66) : top + high, left + round(wide * 0.7) : left + wide]
        known = alike[first] > 0.85 and alike[first] - alike[second] > 0.012
        found.append(Sticker(stickers()[first].name if known else "", *cell, bool(_around(CHECK, corner, 16).mean() > 0.25)))
    return found


def moved(before: np.ndarray, after: np.ndarray) -> int | None:
    """How many pixels a list went up between two pictures of it. None when they have nothing in common. The top of the list can
    stay where it is, so it looks where something from a bit lower came from."""
    if before.shape != after.shape:
        return None
    high, wide = before.shape[0] // 2, before.shape[1] // 2
    one, other = [cv2.resize(p, (wide, high), interpolation=cv2.INTER_AREA) for p in (before, after)]
    top, end = round(high * 0.16), round(high * 0.28)
    apart = cv2.matchTemplate(one[top:], other[top:end], cv2.TM_SQDIFF)[:, 0]
    about = 2 * int(apart.argmin())
    top, end = 2 * top, 2 * end
    strip = after[top:end].astype(np.int16)
    tries = {y: float(np.abs(before[top + y : end + y].astype(np.int16) - strip).mean()) for y in range(max(0, about - 3), about + 4) if end + y <= before.shape[0]}
    best = min(tries, key=tries.get)
    return best if tries[best] < 3 else None
