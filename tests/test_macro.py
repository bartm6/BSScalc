"""The macro that is in the program, and what a macro isn't allowed to do."""
import threading

import cv2
import numpy as np
import pytest

from bbscalc import files
from bbscalc.macro import Macro, NotAMacro
from bbscalc.tools import Tools


def test_the_macro_is_fine():
    Macro(files.built_in(), Tools.names())


@pytest.mark.parametrize("line", ["import os", "open('a')", "().__class__", "look().pixels", "unknown_word()", "while"])
def test_a_macro_can_only_use_its_own_words(line):
    with pytest.raises(NotAMacro):
        Macro(f"# BBScalc\n{line}\n", Tools.names())


def test_another_file_is_not_a_macro():
    with pytest.raises(NotAMacro):
        Macro("print('hello')", Tools.names())


class Picture:
    """A game that is only one picture, in a window of 1920 x 1080."""

    def __init__(self, pixels):
        self.pixels = pixels

    find = in_front = bring_to_front = lambda self: True
    stop_key_pressed = lambda self: False
    let_go = close = lambda self: None
    area = lambda self: (0, 0, 1920, 1080)
    scale = lambda self: 1.0
    move_mouse = lambda self, x, y: None

    def picture(self, x, y, wide, high):
        return self.pixels[y : y + high, x : x + wide].copy()


def text_about_a_bee(flown=1.0, with_mutation=True):
    """The text about the first bee, while it grows and flies from its cell to the left side of the hive."""
    box = np.full((70, 202, 3), (10, 17, 18), np.uint8)
    box[:32] = (51, 88, 97)
    box[2:30, 2:-2] = (93, 232, 255)
    box[38:62, 8:-8] = (57, 99, 39)
    if not with_mutation:
        box = box[:32]
    size = 0.3 + 0.7 * flown
    small = cv2.resize(box, None, fx=size, fy=size, interpolation=cv2.INTER_AREA)
    pixels = np.full((1080, 1920, 3), (209, 205, 155), np.uint8)
    pixels[:, 693:1227] = (20, 165, 240)  # the hive
    cell, place = np.array([767.5, 194.7]), np.array([693.5 - 101, 194.7])
    left, top = np.rint(cell + (place - cell) * flown - (small.shape[1] / 2, 35 * size)).astype(int)
    pixels[top : top + small.shape[0], left : left + small.shape[1]] = small
    return pixels


def what_it_sees(pixels):
    seen = {}
    game = Picture(pixels)
    tools = Tools(game, game, None, threading.Event(), lambda name, **details: seen.update(details.get("values", {})))
    macro = files.built_in().split("# ---------- what it does")[0]
    macro += "hive, combos, seen = None, None, {}\ntip = tooltip(-1, middle_of(0, 0)[1]) or {}\n"
    macro += "add(Complete=tip.get('complete', False), Usable=tip.get('usable', False), Mutation=bool(tip.get('mutation')))\n"
    Macro(macro, Tools.names()).play(tools.words(), lambda: None)
    return seen["Complete"], seen["Usable"], seen["Mutation"]


def test_a_text_that_is_in_its_place():
    assert what_it_sees(text_about_a_bee()) == (True, True, True)


@pytest.mark.parametrize("flown", [0.3, 0.6, 0.7, 0.8, 0.9])
def test_a_text_that_still_moves_is_not_read(flown):
    complete, usable, _ = what_it_sees(text_about_a_bee(flown))
    assert not complete and not usable


def test_a_name_without_the_rest_is_not_complete():
    assert what_it_sees(text_about_a_bee(with_mutation=False)) == (False, True, False)
