"""Finds your hive on a picture of the game: how big it is, where it is, and which of its 50 slots are unlocked.

The game doesn't always show the hive at the same size, so the macro measures it every time.
"""
from __future__ import annotations

import cv2
import numpy as np

# The middle of the cells when the hive has its usual size, in a window that is 2160 high. Left and right are counted
# from the middle of the window. Every next row is 186 lower.
CELL_X = (-385, -193, -1, 191, 383)
CELL_Y = (381, 288, 381, 288, 381)
ROW = 186
USUAL = (1.0, 0.0, 0.0)  # size, right, down


def _at(pixels: np.ndarray, places: np.ndarray, size: float, right=0.0, down=0.0) -> np.ndarray:
    """The colours at places that are counted from the middle of the picture, for a hive of this size.

    `right` and `down` can also be lists, to look at many shifts at once.
    """
    high, wide = pixels.shape[:2]
    zoom = high / 2160
    x = np.rint(wide / 2 + np.add.outer(places[:, 0] * size, right) * zoom)
    y = np.rint(high / 2 + np.add.outer(places[:, 1] * size, down) * zoom)
    return pixels[np.clip(y, 0, high - 1).astype(int), np.clip(x, 0, wide - 1).astype(int)].astype(np.int16)


def _sides(out: float, rows) -> np.ndarray:
    """Points along the zigzag on the left and right side of some rows, `out` pixels to the outside."""
    points = []
    for row in rows:
        middle = CELL_Y[0] + ROW * row - 1080
        for part in np.linspace(0.12, 0.88, 12):
            across = -385 - (148 - 73.5 * part) - out * 0.78
            for up in (-1, 1):
                points += [(across, middle + up * 93 * part), (-across - 2, middle + up * 93 * part)]
    return np.array(points)


# The five lowest rows are always there: a hive starts with 25 slots, and new ones come on top.
_ROWS = _sides(-9, range(5, 10)), _sides(9, range(5, 10))
_BELOW = _sides(-9, [10]), _sides(9, [10])


def _edge(pixels: np.ndarray, size: float, right, down, where=_ROWS):
    """How well the edge of the hive fits here: its colour is another one than that of the board behind it."""
    inside, outside = (_at(pixels, places, size, right, down) for places in where)
    return (np.minimum(np.abs(inside - outside).max(axis=-1), 120) / 120).mean(axis=0)


def _search(pixels: np.ndarray, sizes, rights, downs, below: float = 0) -> tuple[float, float, float, float]:
    right, down = (v.ravel().astype(float) for v in np.meshgrid(rights, downs))
    best = (-1.0, *USUAL)
    for size in sizes:
        fits = _edge(pixels, size, right, down)
        if below:  # the rows all look the same, so make sure that there isn't another one below it
            fits = fits - below * _edge(pixels, size, right, down, _BELOW)
        i = int(fits.argmax())
        best = max(best, (float(fits[i]), float(size), float(right[i]), float(down[i])))
    return best


def _closer(pixels: np.ndarray, size: float, right: float, down: float) -> tuple[float, float, float, float]:
    """Looks around a place that is about right, with smaller and smaller steps."""
    for step in (6, 3, 1.5):
        sizes = [size + a * step / 1500 for a in (-1, 0, 1)]
        _, size, right, down = _search(pixels, sizes, [right - step, right, right + step], [down - step, down, down + step])
    return size, right, down, float(_edge(pixels, size, right, down))


def _in_daylight(pixels: np.ndarray) -> np.ndarray:
    """At night everything is darker in the game. This makes the hive as bright as by day."""
    high, wide = pixels.shape[:2]
    left, right = max(0, wide // 2 - high // 4), wide // 2 + high // 4
    bright = np.percentile(pixels[::12, left:right:12].max(axis=-1), 95)
    return cv2.convertScaleAbs(pixels, alpha=min(6.0, 250 / max(1.0, bright))) if bright < 215 else pixels


def find(pixels: np.ndarray) -> tuple[float, float, float, float]:
    """The size of the hive (1 is usual), how far it is to the right and lower than usual, and how well that fits (0 to 1)."""
    pixels = _in_daylight(pixels)
    shifts = range(-48, 49, 12)
    best = _closer(pixels, *_search(pixels, np.arange(0.80, 1.125, 0.01), shifts, shifts)[1:])
    if best[3] < 0.75:  # maybe the game shows it in a whole other way
        best = _closer(pixels, *_search(pixels, np.arange(0.5, 2.0, 0.015), range(-60, 61, 15), range(-700, 701, 14), 0.5)[1:])
    return best if best[3] > 0.6 else (*USUAL, best[3])


def middle_of(column: int, row: int, wide: int, high: int, place=USUAL) -> tuple[float, float]:
    """Where the middle of a cell is, in pixels of the game window."""
    size, right, down = place[:3]
    x, y = CELL_X[column], CELL_Y[column] + ROW * row - 1080
    return wide / 2 + (x * size + right) * high / 2160, high / 2 + (y * size + down) * high / 2160


def slots(pixels: np.ndarray, place=USUAL) -> list[int]:
    """How many slots are unlocked in each of the five columns. They are filled from the bottom to the top.

    Around a slot there is the golden edge of the honeycomb. Above the last slot there is only the board behind it, with
    your name on it.
    """
    pixels = _in_daylight(pixels)
    size, right, down = place[:3]
    ring = np.array([(118 * np.cos(a), 93 * np.sin(a)) for a in np.linspace(0, 2 * np.pi, 48, endpoint=False)]) * 0.80
    found = []
    for column in range(5):
        there = []
        for row in range(10):
            x, y = CELL_X[column], CELL_Y[column] + ROW * row - 1080
            beside = np.array([(side * far, y + up) for side in (-1, 1) for far in (570, 590, 610, 630) for up in (-20, 0, 20)])
            board = np.median(_at(pixels, beside, size, right, down), axis=0)
            around = _at(pixels, ring + (x, y), size, right, down)
            there.append(float((np.abs(around - board).max(axis=1) > 45).mean()))
        # the split that fits best: above it nothing, below it only slots
        scores = [sum(0.5 - v for v in there[:top]) + sum(v - 0.5 for v in there[top:]) for top in range(6)]
        found.append(10 - max(range(6), key=scores.__getitem__))
    return found
