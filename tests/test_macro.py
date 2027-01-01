"""The macro that is in the program, and what a macro isn't allowed to do."""
import threading
import weakref

import cv2
import numpy as np
import pytest

from hivehub import files
from hivehub.check import _drawn
from hivehub.macro import Macro, NotAMacro
from hivehub.reader import Reader
from hivehub.tools import Finished, Stopped, Tools


def test_the_macro_is_fine():
    Macro(files.built_in(), Tools.names())


@pytest.mark.parametrize("line", ["import os", "open('a')", "().__class__", "look().pixels", "unknown_word()", "while"])
def test_a_macro_can_only_use_its_own_words(line):
    with pytest.raises(NotAMacro):
        Macro(f"# HiveHub\n{line}\n", Tools.names())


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


def ask_the_macro(pixels, question, reader=None, **different):
    """What the parts of the macro make of a picture. The rest of the game can be different too."""
    seen = {}
    game = Picture(pixels)
    vars(game).update(different)
    tools = Tools(game, game, reader, threading.Event(), lambda name, **details: seen.update(details.get("values", {})))
    macro = files.built_in().split("# ---------- what it does")[0]
    Macro(macro + "hive, combos, seen = None, None, {}\n" + question, Tools.names()).play(tools.words(), lambda: None)
    return seen


def what_it_sees(pixels):
    seen = ask_the_macro(
        pixels,
        "y = middle_of(0, 0)[1]\ntext = find_text(-1, y - 75, y + 75, y) or {}\n"
        "add(Complete=text.get('complete', False), Usable=text.get('usable', False), Mutation=bool(text.get('mutation')))\n",
    )
    return seen["Complete"], seen["Usable"], seen["Mutation"]


def test_a_text_that_is_in_its_place():
    assert what_it_sees(text_about_a_bee()) == (True, True, True)


@pytest.mark.parametrize("flown", [0.3, 0.6, 0.7, 0.8, 0.85])
def test_a_text_that_still_moves_is_not_read(flown):
    complete, _, _ = what_it_sees(text_about_a_bee(flown))
    assert not complete


def test_a_name_without_the_rest_is_not_complete():
    assert what_it_sees(text_about_a_bee(with_mutation=False)) == (False, True, False)


def text_about_a_combo(side, outside, with_combo=True):
    """For a bee in a hive combo the text is next to another bee of it, with the combo below that. `outside` is how many
    pixels it is outside of the hive. Everything is like on a real picture, but for a display scaling of 100%."""
    pixels = np.full((1080, 1920, 3), (209, 205, 155), np.uint8)
    pixels[:, 693:1227] = (20, 165, 240)
    box = np.full((70, 200, 3), (10, 17, 18), np.uint8)
    box[:32] = (51, 88, 97)
    box[2:30, 2:-2] = (93, 232, 255)
    box[38:62, 8:-8] = (57, 99, 39)
    star, combo = (slice(9, 23), slice(12, 27)), np.full((68, 260, 3), (243, 230, 210), np.uint8)
    box[star] = (51, 172, 255)
    combo[7:33, 7:-7] = (72, 62, 52)
    combo[37:60, 7:-7] = (208, 197, 180)
    for part, top in ((box, 640), (combo, 717))[: 1 + with_combo]:
        left = 1227 + outside if side > 0 else 693 - outside - part.shape[1]
        pixels[top : top + part.shape[0], left : left + part.shape[1]] = part
    return pixels


@pytest.mark.parametrize("side", [-1, 1])
@pytest.mark.parametrize("outside", [-2, 0, 2, 5, 7, 9, 12])
def test_the_text_about_a_hive_combo(side, outside):
    """It's found on both sides, also when the hive was measured a few pixels wrong."""
    question = f"text = find_text({side}, 500, 1000) or {{}}\nadd(Complete=text.get('complete', False), Combos=len(text.get('combos', [])), Mutation=bool(text.get('mutation')))\n"
    assert ask_the_macro(text_about_a_combo(side, outside), question) == {"Complete": True, "Combos": 1, "Mutation": True}
    assert ask_the_macro(text_about_a_combo(side, outside, with_combo=False), question)["Complete"] is False  # that one is still coming
    assert ask_the_macro(text_about_a_combo(-side, outside), question)["Complete"] is False  # on the other side


@pytest.mark.parametrize("scaling", [1, 1.25, 1.5, 1.75, 2, 2.25, 2.5, 3])
def test_the_game_notices_the_mouse_but_you_do_not(scaling):
    """When no text comes, the mouse moves a tiny bit: just more than one of the pixels that the game counts in."""
    places = []
    question = "combos = [[None] * 10 for column in range(5)]\nadd(Text=point_at(1, 4, 0.9) is not None)\n"
    nothing = np.full((1080, 1920, 3), (20, 165, 240), np.uint8)
    assert ask_the_macro(nothing, question, scale=lambda: scaling, move_mouse=lambda x, y: places.append((x, y))) == {"Text": False}
    steps = {abs(after[0] - before[0]) for before, after in zip(places, places[1:])}
    assert len(places) == 3 and len({x for x, _ in places}) == 2 and len({y for _, y in places}) == 1
    assert min(steps) > scaling and max(steps) <= scaling + 1


def test_it_knows_the_other_bees_of_a_combo():
    question = (
        "combos = [[None] * 10 for column in range(5)]\nfor c, r in [[2, 6], [2, 7], [3, 6], [3, 7]]:\n    combos[c].insert(r, [1, 2, 3])\n    combos[c].pop(r + 1)\n"
        "fill_in({'name': 'Riley', 'column': 2, 'row': 6, 'combos': ['Red Faction']})\n"
        "add(Around=[f'{c} {r} {in_combo[(c, r)][1]}' for c, r in in_combo], Group=len(group_of(2, 6)))\n"
    )
    seen = ask_the_macro(text_about_a_bee(), question)
    assert sorted(seen["Around"]) == ["2 6 Gifted Riley", "2 7 Gifted Precise", "3 6 Gifted Rad"] and seen["Group"] == 4


def test_pictures_are_read_while_it_goes_on():
    """In the order in which they were made, by another thread that can't touch the game."""
    told, game = [], Picture(np.zeros((1080, 1920, 3), np.uint8))
    tools = Tools(game, game, None, threading.Event(), lambda name, **details: told.append((details["values"], threading.current_thread().name)))
    macro = "# HiveHub\nfor i in range(20):\n    later(lambda i=i: add(Number=i))\nlater(lambda: look())\nlater(lambda: add(Number=20))\nwhile to_read():\n    wait(0.01)\n"
    Macro(macro, Tools.names()).play(tools.words(), lambda: tools.wait(0))
    assert [values["Number"] for values, _ in told] == list(range(21)) and {name for _, name in told} == {"read pictures"}
    assert tools.mishaps == 1  # look() can't be used there
    tools.close()
    assert not tools._helper.is_alive()


def test_it_stops_reading_when_you_stop():
    game, stop, told = Picture(np.zeros((1080, 1920, 3), np.uint8)), threading.Event(), []
    tools = Tools(game, game, None, stop, lambda name, **details: told.append(name))
    tools.later(lambda: stop.wait(10))
    for _ in range(5):
        tools.later(lambda: (tools.wait(0), tools.add(Number=1)))
    stop.set()
    with pytest.raises(Stopped):
        tools.to_read()
    tools.close()
    assert not told and not tools._helper.is_alive() and not tools.mishaps


def test_no_picture_can_be_saved():
    assert not {word for word in Tools.names() if "photo" in word or "save" in word or "write" in word}
    game, told = Picture(np.zeros((1080, 1920, 3), np.uint8)), {}
    tools = Tools(game, game, None, threading.Event(), lambda name, **details: told.update(details["values"]))
    tools.add(Row=1, Column=1, Picture=tools.look(0, 0, 9, 9), More=[tools.look(0, 0, 9, 9)])
    assert isinstance(told["Picture"], str) and all(isinstance(one, str) for one in told["More"])


@pytest.mark.parametrize(
    "ending, problem",
    [("", None), ("done('ok')\n", Finished), ("fail('no')\n", Finished), ("later(lambda: wait(9))\nstop_soon()\nwait(5)\n", Stopped)],
)
def test_pictures_are_gone_when_it_ends(ending, problem):
    """Also the ones that it still remembers, and also when it stops halfway."""
    seen = []

    def run():
        game, stop = Picture(np.zeros((1080, 1920, 3), np.uint8)), threading.Event()
        tools = Tools(game, game, None, stop, lambda name, **details: None)

        def look():
            picture = tools.look()
            seen.append(weakref.ref(picture))
            return picture

        macro = """# HiveHub
last = None
def remember():
    global last
    last = [look(), look()]
    later(lambda p=look(): colour(p, 1, 1))
remember()
"""
        words = {"look": look, "stop_soon": lambda: threading.Timer(0.1, stop.set).start()}
        try:
            Macro(macro + ending, {*Tools.names(), *words}).play(tools.words() | words, lambda: tools.wait(0), tools.close)
        except (Finished, Stopped) as end:
            assert isinstance(end, problem)
        else:
            assert problem is None
        assert not tools._helper.is_alive() and not tools.mishaps

    run()
    assert len(seen) == 3 and not [one for one in seen if one() is not None]


@pytest.mark.parametrize("buttons, clicked", [
    ({"Beequip": (75, 235), "Case": (75, 257), "Sticker": (225, 235), "Book": (225, 257)}, (225, 246)),  # on the other side
    ({"Sticker Book": (150, 300)}, (150, 300)),  # the only one, and lower
    ({"Beequip Case": (150, 235), "Sticker": (75, 300)}, None),
    ({}, None),
])  # fmt: skip
def test_a_button_that_is_somewhere_else(app, buttons, clicked):
    """Not everybody has the same buttons above their items. It only clicks where it can read the right words."""
    pixels = np.full((1080, 1920, 3), (243, 230, 210), np.uint8)
    for words, (x, y) in buttons.items():
        drawn = cv2.resize(_drawn(words)[:, 210 - 9 * len(words) : 210 + 9 * len(words)], None, fx=0.6, fy=0.6, interpolation=cv2.INTER_AREA)
        high, wide = drawn.shape[:2]
        pixels[y - 11 : y + 11, x - wide // 2 : x - wide // 2 + wide] = drawn[high // 2 - 11 : high // 2 + 11]
    question = 'def click(x, y):\n    add(At=[x, y])\nadd(Found=word_button("Sticker Book", ["Beequip", "Case"], 175, 180))\n'
    seen = ask_the_macro(pixels, question, Reader())
    assert seen["Found"] == (clicked is not None)
    assert not clicked or np.hypot(*np.subtract(seen["At"], clicked)) < 6
