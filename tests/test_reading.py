"""Reading words, and finding the hive on the screen."""
import cv2
import numpy as np
import pytest

from bbscalc import comb
from bbscalc.check import _drawn
from bbscalc.reader import Reader


def test_words(app):
    reader = Reader()
    for text in ("Spicy Bee (Lvl 15)", "Photon Bee (Lvl 7)", "+22% Gather Amount", "132,364 / 450M"):
        assert reader.line(_drawn(text)).replace(" ", "") == text.replace(" ", "")


def draw_hive(wide, high, place, slots):
    """A hive like the game shows it: a golden honeycomb in front of a light blue board."""
    pixels = np.full((high, wide, 3), (209, 205, 155), np.uint8)
    zoom = high / 2160 * place[0]
    comb_edge = [(-74.5, -93), (74.5, -93), (148, 0), (74.5, 93), (-74.5, 93), (-148, 0)]
    cell = [(-40, -62), (40, -62), (78, 0), (40, 62), (-40, 62), (-78, 0)]
    for corners, colour in ((comb_edge, (20, 165, 240)), (cell, (110, 225, 255))):
        for column in range(5):
            for row in range(10 - slots[column], 10):
                middle = comb.middle_of(column, row, wide, high, place)
                cv2.fillPoly(pixels, [np.rint(np.multiply(corners, zoom) + middle).astype(np.int32)], colour)
    return pixels


@pytest.mark.parametrize("slots", [[10] * 5, [5] * 5, [6, 5, 5, 5, 5], [8, 8, 8, 7, 7], [10, 10, 9, 9, 9]])
@pytest.mark.parametrize("wide, high, place", [
    (3840, 2160, (0.985, 0, -12)),
    (1920, 1080, (1.01, 3, -10)),
    (1920, 1009, (0.94, 10, 20)),
    (1366, 705, (1.0, 0, 0)),
])  # fmt: skip
def test_the_hive_is_found(wide, high, place, slots):
    pixels = draw_hive(wide, high, place, slots)
    found = comb.find(pixels)
    assert found[3] > comb.CLEAR
    for column in range(5):
        for row in range(10):
            there = comb.middle_of(column, row, wide, high, place)
            assert np.hypot(*np.subtract(there, comb.middle_of(column, row, wide, high, found))) < 5 * high / 2160 + 0.5
    assert comb.slots(pixels, found) == slots
