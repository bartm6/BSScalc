"""Reading words, and finding the hive on the screen."""
import cv2
import numpy as np
import pytest

from bbscalc import comb
from bbscalc.check import _drawn
from bbscalc.draw import PICTURES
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


@pytest.mark.parametrize("name", ["Soft Wax", "Hard Wax", "Swirled Wax", "Caustic Wax"])
@pytest.mark.parametrize("zoom", [0.67, 1.0, 1.33])
def test_waxes(name, zoom):
    """In a slot of the beequip screen, with the green check over a corner of it."""
    slot = np.full((73, 69, 3), (148, 136, 125), np.uint8)
    icon = cv2.imdecode(np.frombuffer((PICTURES / "rewards" / f"{name}.png").read_bytes(), np.uint8), cv2.IMREAD_UNCHANGED)
    wide = round(65 * icon.shape[1] / icon.shape[0])
    icon = cv2.resize(icon, (wide, 65), interpolation=cv2.INTER_AREA)
    left, solid = 33 - wide // 2, icon[:, :, 3:] / 255
    slot[4:69, left : left + wide] = icon[:, :, :3] * solid + slot[4:69, left : left + wide] * (1 - solid)
    cv2.polylines(slot, [np.array([(41, 51), (52, 64), (69, 38)])], False, (14, 182, 32), 9)
    reader = Reader()
    assert reader.wax(cv2.resize(slot, None, fx=zoom, fy=zoom, interpolation=cv2.INTER_AREA)) == name
    assert reader.wax(np.full((73, 69, 3), (148, 136, 125), np.uint8)) == ""


def test_the_edges_of_a_gifted_bee_light_up():
    place = (0.985, 0, -12)
    pixels = draw_hive(3840, 2160, place, [10] * 5)
    pixels[(pixels == (110, 225, 255)).all(axis=2)] = (255, 180, 205)  # what is in the cells
    x, y = comb.middle_of(3, 4, 3840, 2160, place)
    cv2.polylines(pixels, [np.rint([(x - 45, y + 70), (x + 45, y + 70), (x + 80, y)]).astype(np.int32)], False, (70, 255, 255), 9)
    assert [(c, r) for c in range(5) for r in range(10) if comb.lit(pixels, c, r, place)] == [(3, 4)]
