"""Finds your hive on a picture of the game: how big it is, where it is, and which of its 50 slots are unlocked.

The game doesn't always show the hive at the same size, so the macro measures it every time.
"""
from __future__ import annotations

import cv2
import numpy as np

# The middle of the cells when the hive has its usual size, in a window that is 2160 high. Left and right are counted
# from the middle of the window. Every next row is 185.1 lower. Measured on real pictures, to a pixel exactly, because
# that is also how high the text about a bee stands.
CELL_X = (-385, -193, -1, 191, 383)
CELL_Y = (389.4, 296.9, 389.4, 296.9, 389.4)
ROW = 185.1
CORNER = 0.8  # the corners on the left and right side, compared with the middle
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
        middle = CELL_Y[0] + ROW * row + CORNER - 1080
        for part in np.linspace(0.12, 0.88, 12):
            across = -385 - (148 - 73.5 * part) - out * 0.78
            for up in (-1, 1):
                points += [(across, middle + up * 93 * part), (-across - 2, middle + up * 93 * part)]
    return np.array(points)


# The five lowest rows are always there: a hive starts with 25 slots, and new ones come on top.
_ROWS = _sides(-9, range(5, 10)), _sides(9, range(5, 10))
_BELOW = _sides(-9, [10]), _sides(9, [10])


def _different(one: np.ndarray, other: np.ndarray) -> np.ndarray:
    """How different the colours are, from 0 to 1, over all points together."""
    return (np.minimum(np.abs(one - other).max(axis=-1), 120) / 120).mean(axis=0)


def _edge(pixels: np.ndarray, size: float, right, down, where=_ROWS):
    """How well the edge of the hive fits here: its colour is another one than that of the board behind it, and the board
    has the same colour everywhere beside the hive. That also works for a yellow board."""
    inside, outside = (_at(pixels, places, size, right, down) for places in where)
    return _different(inside, outside) - _different(outside, np.median(outside, axis=0))


def _search(pixels: np.ndarray, sizes, rights, downs, below: float = 0) -> tuple[float, float, float, float]:
    right, down = (v.ravel().astype(float) for v in np.meshgrid(rights, downs))
    best = (-1.0, *USUAL)
    where = [points[::5] for points in _ROWS] if below else _ROWS  # there are a lot of places then
    for size in sizes:
        fits = _edge(pixels, size, right, down, where)
        if below:  # the rows all look the same, so make sure that there isn't another one below it
            fits = fits - below * _different(*(_at(pixels, places, size, right, down) for places in _BELOW))
        i = int(fits.argmax())
        best = max(best, (float(fits[i]), float(size), float(right[i]), float(down[i])))
    return best


def _closer(pixels: np.ndarray, size: float, right: float, down: float) -> tuple[float, float, float, float]:
    """Looks around a place that is about right, with smaller and smaller steps."""
    for step in (6, 3, 1.5):
        sizes = [size + a * step / 1500 for a in (-1, 0, 1)]
        _, size, right, down = _search(pixels, sizes, [right - step, right, right + step], [down - step, down, down + step])
    fits = float(_edge(pixels, size, right, down))
    return *_exact(pixels, size, right, down), fits


def _exact(pixels: np.ndarray, size: float, right: float, down: float) -> tuple[float, float, float]:
    """The place to about a pixel. It fits equally well at a few places next to each other, so this takes the middle of
    those, with points that are very close to the edge."""
    near = max(2.5, 1.5 * 2160 / pixels.shape[0])
    where = _sides(-near, range(5, 10)), _sides(near, range(5, 10))
    rights, downs = (v.ravel().astype(float) for v in np.meshgrid(np.arange(-7, 8) + right, np.arange(-12, 13) + down))
    tries = [(s, _edge(pixels, s, rights, downs, where)) for s in size + np.arange(-4, 5) * 0.002]
    best = max(float(fits.max()) for _, fits in tries)
    weights = np.array([np.clip(fits - best + 0.02, 0, None) for _, fits in tries])
    total = weights.sum()
    return (
        float((weights.sum(axis=1) * [s for s, _ in tries]).sum() / total),
        float((weights * rights).sum() / total),
        float((weights * downs).sum() / total),
    )


def _in_daylight(pixels: np.ndarray) -> np.ndarray:
    """At night everything is darker in the game. This makes the hive as bright as by day."""
    high, wide = pixels.shape[:2]
    left, right = max(0, wide // 2 - high // 4), wide // 2 + high // 4
    bright = np.percentile(pixels[::12, left:right:12].max(axis=-1), 95)
    return cv2.convertScaleAbs(pixels, alpha=min(6.0, 250 / max(1.0, bright))) if bright < 215 else pixels


CLEAR, POOR = 0.6, 0.22  # it fits at least this well when it's in front of a blue board, and when it isn't found


def find(pixels: np.ndarray) -> tuple[float, float, float, float]:
    """The size of the hive (1 is usual), how far it is to the right and lower than usual, and how well that fits (0 to 1)."""
    pixels = _in_daylight(pixels)
    shifts = range(-48, 49, 12)
    best = _closer(pixels, *_search(pixels, np.arange(0.80, 1.125, 0.01), shifts, shifts)[1:])
    if best[3] < POOR:  # maybe the game shows it in a whole other way
        other = _closer(pixels, *_search(pixels, np.arange(0.5, 2.0, 0.015), range(-60, 61, 15), range(-700, 701, 14), 0.5)[1:])
        best = max(best, other, key=lambda place: place[3])
    return best if best[3] > POOR else (*USUAL, best[3])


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
        # The split that fits best: above it nothing, below it only slots. Your name can look a bit like a slot, up to
        # 0.25, and a slot with a bee that has the colour of the board is still 0.45.
        scores = [sum(0.36 - v for v in there[:top]) + sum(v - 0.36 for v in there[top:]) for top in range(6)]
        found.append(10 - max(range(6), key=scores.__getitem__))
    return found


# Just inside the edges of a cell. Not at the left, because the level is there.
_INSIDE = np.array([
    (far * np.cos(np.radians(turn)), far * np.sin(np.radians(turn))) for turn in range(-144, 147, 4) for far in range(60, 81, 3)
])  # fmt: skip


def lit(pixels: np.ndarray, column: int, row: int, place=USUAL) -> bool:
    """Whether the edges of a cell light up. They do that when the bee in it is gifted."""
    cell = CELL_X[column], CELL_Y[column] + ROW * row - 1080
    blue, green, red = _at(pixels, _INSIDE + cell, *place[:3]).T
    return bool(((red > 225) & (green > 205) & (blue < 120)).mean() > 0.04)
