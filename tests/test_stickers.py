"""Collectables > Stickers, and reading the Sticker Book and the Index in the game."""
import threading

import cv2
import numpy as np
import pytest
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from hivehub import book, files
from hivehub.facts import stickers
from hivehub.macro import Macro
from hivehub.stickers import CHECK, Icon, StickerCard
from hivehub.tools import Tools

NAMES = [one.name for one in stickers()]
IN_INDEX = [name for name in NAMES if name not in ("Play Button", "Gamer Chat Icon")]  # the game keeps those two a secret
PICTURES = {name: cv2.imread(str(book._PICTURES / f"{name}.png"), cv2.IMREAD_UNCHANGED).astype(np.float32) for name in NAMES}
WHITE, RED, BAR = (255, 255, 255), (60, 75, 252), (64, 249, 255)


def draw(names, scale, index=False, stacked=(), see_through=()):
    """A piece of the Sticker Book, or of the Index, with these stickers in it. None is an empty cell."""
    cell, size, left, step, across = (54, 52, 9.3, 57.5, 5) if index else (61, 56, 21.3, 64.4, 4)
    high = round((step * ((len(names) + across - 1) // across) + 8) * scale)
    pixels = np.full((high, round(306 * scale), 3), book.PAPER, np.uint8)
    for i, name in enumerate(names):
        x, y = round((left + step * (i % across)) * scale), round((4 + step * (i // across)) * scale)
        wide, icon = round(cell * scale), round(size * scale)
        pixels[y : y + wide, x : x + wide] = book.CELL
        if name:
            inside = pixels[y + (wide - icon) // 2 :, x + (wide - icon) // 2 :][:icon, :icon]
            drawn = cv2.resize(PICTURES[name], (icon, icon), interpolation=cv2.INTER_AREA)
            solid = drawn[:, :, 3:] / 255 * (0.4 if name in see_through else 1)
            inside[:] = inside * (1 - solid) + drawn[:, :, :3] * solid
        if name in stacked:
            pixels[y + round(wide * 0.68) : y + wide, x + round(wide * 0.72) : x + wide] = book.CHECK
    return pixels


# ---------------------------------------------------------- what is known about them


def test_all_stickers_are_complete():
    assert len(NAMES) == len(set(NAMES)) == 293
    amounts = {kind: sum(one.kind == kind for one in stickers()) for kind in ("Cub Skin", "Hive Skin", "Voucher", "Sticker")}
    assert amounts == {"Cub Skin": 12, "Hive Skin": 14, "Voucher": 6, "Sticker": 261}
    for one in stickers():
        assert one.boost[0] in "+x" and one.reward[0].isdigit() and one.event in ("", "Beesmas", "Limited"), one
        assert one.ways or one.name == "Black Crowned Hive Skin", one
    bear = next(one for one in stickers() if one.name == "Shy Brown Bear")
    assert (bear.boost, bear.reward) == ("+0.25% Bee Ability Pollen", "5 Royal Jellies")
    assert bear.ways == ("Completing 123 Brown Bear Quests", "Sticker Printer (Gold Egg)")


# ---------------------------------------------------------- recognising them in the game


@pytest.mark.parametrize("scale", [1, 1.25, 1.5, 2])
def test_they_are_recognised(scale):
    assert [one.name for one in book.find(draw(NAMES, scale, see_through=NAMES[::4]), scale)] == NAMES
    found = book.find(draw(NAMES, scale, index=True, stacked=NAMES[::3]), scale)
    assert [one.name for one in found] == NAMES and [one.name for one in found if one.stacked] == NAMES[::3]


def test_letters_that_touch_a_cell():
    """In the Index a p or a y in the text above the vouchers comes down to the cells below it."""
    for scale in (1, 1.25, 1.5, 2):
        pixels = np.vstack([np.full((round(10 * scale), round(306 * scale), 3), book.PAPER, np.uint8), draw(IN_INDEX[26:32], scale, index=True)])
        for x in (30, 95, 160, 215, 270):
            pixels[: round(16 * scale), round(x * scale) : round((x + 2) * scale)] = 0
        assert [one.name for one in book.find(pixels, scale)] == IN_INDEX[26:32]


def test_what_isnt_a_sticker():
    assert not book.find(draw([None] * 8, 1), 1) and not book.find(np.full((300, 306, 3), 90, np.uint8), 1)
    strange = draw(["Red X", None, "Moai"], 1)
    strange[10:60, 90:140] = np.random.default_rng(1).integers(0, 255, (50, 50, 3))
    assert [one.name for one in book.find(strange, 1)] == ["Red X", "", "Moai"]
    assert [one.name for one in book.find(draw(NAMES[:12], 1)[30:170], 1)] == NAMES[4:8], "only the ones that are completely on it"


def test_how_far_a_list_went():
    whole = draw(NAMES, 1)
    for far in (0, 1, 37, 100, 555):
        assert book.moved(whole[200:1000], whole[200 + far : 1000 + far]) == far
    assert book.moved(whole[:800], whole[1500:2300]) is None and book.moved(whole[:800], whole[:700]) is None
    top = whole[:800].copy(), whole[90:890].copy()
    for one in top:
        one[:100] = 200  # that part stays where it is
    assert book.moved(*top) == 90


class Game:
    """The left side of the game, in a window of 1920 x 1080, with a click on anything that it may not touch as a mistake."""

    TOP, HIGH = 169, 840
    held, mouse_held = [], False
    find = in_front = bring_to_front = lambda self: True
    stop_key_pressed = lambda self: False
    let_go = close = lambda self: None
    area = lambda self: (0, 0, 1920, 1080)
    scale = lambda self: 1.0

    def __init__(self, have, stacked, notch):
        self.have, self.notch, self.open, self.down, self.at, self.asked = have, notch, "", 0, (0, 0), None
        head = np.full((150, 306, 3), book.PAPER, np.uint8)
        head[:44], head[8:38, 268:300] = BAR, RED
        self.lists = {
            "book": np.vstack([head, draw(have, 1)]), "index": np.vstack([head, draw(IN_INDEX, 1, True, stacked)]),
            "items": np.full((2000, 306, 3), 120, np.uint8),
        }  # fmt: skip

    def picture(self, x, y, wide, high):
        self.asked = x, y, wide, high
        pixels = np.full((1080, 1920, 3), 90, np.uint8)
        if self.open:
            pixels[113:137, 16:40] = WHITE  # the icon of the open tab
            shown = self.lists[self.open][self.down : self.down + self.HIGH]
            pixels[self.TOP : self.TOP + self.HIGH, :306] = book.PAPER
            pixels[self.TOP : self.TOP + len(shown), :306] = shown
        return pixels[y : y + high, x : x + wide].copy()

    def lines(self, *_):
        """What it says at the place that was looked at last."""
        x, y = self.asked[0] + self.asked[2] / 2, self.asked[1] + self.asked[3] / 2
        words = ""
        if not self.down:
            words = {"items": "Sticker Book" if 35 < x < 155 and 217 < y < 253 else "", "book": self._on_the_book(x, y)}.get(self.open, "")
        return [(words, 0, 0, 9, 9)] if words else []

    def _on_the_book(self, x, y):
        return "Index" if 217 < x < 291 and 252 < y < 276 else f"Slots {len(self.have)}/ Filled: 260" if x < 100 and 284 < y < 318 else ""

    def move_mouse(self, x, y):
        self.at = x, y

    def scroll(self, notches):
        assert self.at[0] < 306 and self.at[1] > self.TOP
        self.down = min(max(0, len(self.lists[self.open]) - self.HIGH), max(0, self.down - notches * self.notch))

    def mouse_down(self):
        x, y = self.at
        self.asked = x, y, 0, 0
        if abs(x - 28) < 12 and abs(y - 125) < 12:
            self.open = "" if self.open else "items"
        else:
            self.open = {"Sticker Book": "book", "Index": "index"}[self.lines()[0][0]]
        self.down = 0

    mouse_up = lambda self: None


@pytest.mark.parametrize("amount, notch", [(3, 60), (104, 25), (250, 130)])
def test_going_through_the_sticker_book(amount, notch):
    have = sorted((NAMES[(i * 7) % 90] for i in range(amount)), key=NAMES.index)
    game, seen = Game(have, IN_INDEX[::4], notch), {}
    tools = Tools(game, game, game, threading.Event(), lambda name, **details: seen.update(details.get("values", {})))
    macro = files.built_in().split("# ---------- what it does")[0] + "hive, combos, seen = None, None, {}\nadd(Worked=collect_stickers())\n"
    Macro(macro, Tools.names()).play(tools.words(), lambda: tools.wait(0), tools.close)
    assert seen["Book"] == {name: have.count(name) for name in have}
    assert seen["Stack"] == {name: name in IN_INDEX[::4] for name in IN_INDEX} and seen["Worked"] and not game.open and not tools.mishaps


def ask(says, question):
    """What the macro makes of these lines of text."""
    game, seen = Game([], [], 60), {}
    game.lines = lambda *_: [(text, 0, 20 * i, 250, 20 * i + 15) for i, text in enumerate(says)]
    tools = Tools(game, game, game, threading.Event(), lambda name, **details: seen.update(details.get("values", {})))
    macro = files.built_in().split("# ---------- what it does")[0] + f"hive, combos, seen = None, None, {{}}\n{question}\n"
    Macro(macro, Tools.names()).play(tools.words(), lambda: tools.wait(0), tools.close)
    return seen


def test_what_the_game_says_in_the_index():
    """Above every part it says how many of those you have. It's only used when that could be read for all four parts."""
    says = ["You have 2/12 Cub Skins types in your Sticker Book", "You have 1/12 Cub Skins types in your Sticker Stack", "Cub Skins",
            "You have 3/14 Hive Skins types in your Sticker Book", "You have O/14 Hive Skins types in your Sticker Stack",
            "You have 1/6 Vou chers types in your Sticker Book", "You have 1/6 Vouchers types in your Sticker Book",
            "You have 84/259 Hive Stickers types in your Sticker Book"]  # fmt: skip
    assert ask(says, "counts_on(look())\nadd(Book=told_in('Book'), Stack=told_in('Stack'))") == {"Book": 90, "Stack": "None"}


@pytest.mark.parametrize(
    "says, filled",
    [("Slots 104 / Filled: 104", 104), ("Slots 97| Filled: 104", 97), ("Slots 971 Filled: 104", 97), ("Slots 01 Filled: 16", 0),
     ("Slots O/ Filled: 16", 0), ("Slots 45 1 Filled: 48", 45), ("Slots 111 Filled: 120", "None"), ("Upgrade", "None")],
)  # fmt: skip
def test_how_many_stickers_you_have(says, filled):
    """The slash can look like a 1. It would rather not know it than say something that isn't true."""
    assert ask([says], "add(Filled=slots_filled())") == {"Filled": filled}


# ---------------------------------------------------------- the page


@pytest.fixture
def tab(window):
    window.resize(1360, 1000)
    window.tabs.go(1)
    window.collectables.tabs.go(1)
    QApplication.processEvents()
    return window.stickers


def names(tab):
    return [one.sticker.name for one in tab.grid.items]


def click(tab, name):
    """Click one of the small icons."""
    grid = tab.grid
    place = grid.places[names(tab).index(name)]
    grid.verticalScrollBar().setValue(round((place.top() - 50) * grid._ratio))
    QTest.mouseClick(grid.viewport(), Qt.MouseButton.LeftButton, pos=(place.center() - QPointF(0, grid._shift)).toPoint())
    QApplication.processEvents()


def test_small_icons(window, tab):
    """In the order of the game, with the same bars in between."""
    grid, bar = tab.grid, tab.grid.verticalScrollBar()
    assert names(tab) == NAMES and [group.name for _, group in grid.bars] == ["Cub Skins", "Hive Skins", "Vouchers", "Stickers"]
    for wide, high in ((940, 600), (1360, 1040), (2400, 900)):
        window.resize(wide, high)
        QApplication.processEvents()
        everything = grid.places + [place for place, _ in grid.bars]
        assert not any(a.intersects(b) for i, a in enumerate(everything) for b in everything[max(0, i - 40) : i])
        assert all(60 < place.width() < 78 and place.width() == place.height() and place.right() <= grid.viewport().width() for place in grid.places)
        assert grid.geometry().right() < tab.width() - StickerCard.WIDE
        for place in range(0, bar.maximum() + 1, max(1, bar.pageStep())):
            bar.setValue(place)
            window.grab()


def test_a_click_shows_its_card(window, tab):
    card, page = tab.card, tab.shelf.rect()
    assert not card.isVisible()
    for name in ("Brown Cub Skin", "Basic White Hive Skin", "Shy Brown Bear", NAMES[-1]):
        click(tab, name)
        assert card.isVisible() and card.values["Sticker"].name == name == tab.grid.chosen.sticker.name
        assert page.contains(card.geometry()) and card.x() > tab.grid.geometry().right()
    card.grab()
    QTest.mouseClick(card, Qt.MouseButton.LeftButton, pos=dict(card._spots)["close"].boundingRect().center().toPoint())
    assert not card.isVisible() and tab.grid.chosen is None
    click(tab, "Moai")
    window.setFocus()
    QTest.keyClick(window, Qt.Key.Key_Escape)
    assert not card.isVisible()
    for size in ((940, 600), (1360, 1040)):
        window.resize(*size)
        for one in stickers():
            tab.open(Icon(one))
            card.grab()
            assert tab.shelf.rect().contains(card.geometry()), one.name


def test_a_check_for_what_is_in_your_sticker_stack(window, tab, make_window):
    """At the bottom right of the icon, like in the Index of the game."""

    def checked(tab):
        """What you see: the name of every icon on the first screen with the green of a check in it."""
        grid, found = tab.grid, []
        for number, one in enumerate(grid.items[:40]):
            drawn = grid._card(number).toImage()
            wide, green = drawn.width(), QColor(CHECK).rgb()
            seen = [(x / wide, y / wide) for x in range(0, wide, 2) for y in range(0, wide, 2) if drawn.pixel(x, y) == green]
            assert all(x > 0.65 and y > 0.65 for x, y in seen) or not one.check
            if one.check:
                assert len(seen) > 10
                found.append(one.sticker.name)
        return found

    assert checked(tab) == [] and not any(one.check for one in tab.grid.items)
    window._on_row({"Book": {"Moai": 2}, "Stack": {NAMES[1]: True, NAMES[2]: False, NAMES[30]: True, NAMES[-1]: True}})
    assert checked(tab) == [NAMES[1], NAMES[30]] and [one.sticker.name for one in tab.grid.items if one.check] == [NAMES[1], NAMES[30], NAMES[-1]]
    window._on_row({"Stack": {NAMES[1]: False}})
    assert checked(tab) == [NAMES[30]]
    window.close()
    again = make_window()
    again.tabs.go(1)
    again.collectables.tabs.go(1)
    assert [one.sticker.name for one in again.stickers.grid.items if one.check] == [NAMES[30], NAMES[-1]]


def test_search(tab):
    search = lambda text: (tab.search.entry.setText(text), names(tab))[1]
    click(tab, "Shy Brown Bear")
    assert "Brown Cub Skin" in search("brown bear quests") and search("shy brown") == ["Shy Brown Bear"] and tab.card.isVisible()
    assert search("no such thing") == [] and tab.grid.words == "Nothing found for \u201cno such thing\u201d." and not tab.card.isVisible()
    assert search("limited") and search("") == NAMES
