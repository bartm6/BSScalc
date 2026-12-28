"""The hive combos: the list that comes with the program, and their cards."""
import time

import pytest
from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QMouseEvent, QPixmap
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from bbscalc.combos import BEE, ICON, ON_ICON, SIDE, Cards, all_known, file_name
from bbscalc.draw import PICTURES
from bbscalc.facts import BEES, MUTATIONS
from bbscalc.grid import BETWEEN, GAP
from bbscalc.hive import Combo

KNOWN = all_known()
RED_FACTION = [
    {"Column": 3, "Row": 7, "Bee": "Riley", "Combo": ["Red Faction"]},
    {"Column": 3, "Row": 8, "Bee": "Precise", "Combo": ["Red Faction"]},
    {"Column": 4, "Row": 7, "Bee": "Rad", "Combo": ["Red Faction"]},
]


@pytest.fixture
def combos(window):
    window.resize(1360, 1000)
    window.tabs.go(1)
    QApplication.processEvents()
    return window.combos


def names(grid):
    return [item.name for item in grid.items]


def number(grid, name):
    return names(grid).index(name)


def mouse(grid, spot, kind=QEvent.Type.MouseMove, button=Qt.MouseButton.NoButton):
    where = grid.viewport().mapToGlobal(spot)
    QApplication.sendEvent(grid.viewport(), QMouseEvent(kind, spot, where, button, button, Qt.KeyboardModifier.NoModifier))


def middle(grid, name):
    """Of a card, as a place on the window."""
    return grid.places[number(grid, name)].center() - QPointF(0, grid.verticalScrollBar().value())


def point_at(grid, name):
    mouse(grid, middle(grid, name))
    end = time.monotonic() + 10
    while (grid.over is None or grid._grow.currentValue() < 1) and time.monotonic() < end:
        QTest.qWait(10)
    grid.grab()


def click(grid, name):
    mouse(grid, middle(grid, name), QEvent.Type.MouseButtonPress, Qt.MouseButton.LeftButton)
    grid.grab()


def test_the_list():
    assert len(KNOWN) == len({file_name(entry.name).lower() for entry in KNOWN}) == 204
    mutations = {bonus.after.strip(" %") for bonus in MUTATIONS} | {""}
    for entry in KNOWN:
        assert 3 <= len(entry.bees) <= 6 and {bee.removeprefix("Gifted ") for bee in entry.bees} <= set(BEES), entry.name
        assert entry.mutation in mutations and entry.reward and entry.amount > 0, entry.name
        assert entry.texts and not any("Hive Bonus" in text for text in entry.texts), entry.name


def test_the_icons(app):
    """There is one for every combo and every reward, and those of the combos fit on a card."""
    for entry in KNOWN:
        icon = QPixmap(str(PICTURES / "combos" / f"{file_name(entry.name)}.png"))
        assert not icon.isNull(), entry.name
        assert icon.width() * BEE / ON_ICON <= Cards.WIDE - 2 * SIDE and icon.height() * BEE / ON_ICON <= ICON, entry.name
        assert not QPixmap(str(PICTURES / "rewards" / f"{file_name(entry.reward)}.png")).isNull(), entry.reward


def test_every_card_is_equally_big(window, combos):
    grid, bar = combos.grid, combos.grid.verticalScrollBar()
    for wide, high in ((940, 600), (1387, 1040), (2400, 900)):
        window.resize(wide, high)
        QApplication.processEvents()
        assert len(grid.places) == 204 and len({(place.width(), place.height()) for place in grid.places}) == 1
        assert not any(a.intersects(b) for i, a in enumerate(grid.places) for b in grid.places[:i])
        assert all(place.width() >= Cards.WIDE - 1 and place.right() <= grid.viewport().width() for place in grid.places)
        for place in range(0, bar.maximum() + 1, max(1, bar.pageStep())):
            bar.setValue(place)
            window.grab()
        bar.setValue(bar.maximum())
        assert abs(grid.places[-1].bottom() - bar.maximum() - grid.viewport().height()) <= 1 or not bar.maximum()


def test_cards_are_ready_before_you_scroll_to_them(combos):
    end = time.monotonic() + 30
    while combos.grid._todo and time.monotonic() < end:
        QApplication.processEvents()
    assert set(combos.grid._parts) == set(combos.grid.items)


def test_open_and_keep_open(combos):
    """It opens under the mouse, on top of the others. After a click it stays open, and the ones below it move down."""
    grid = combos.grid
    before = [place.y() for place in grid.places]
    point_at(grid, "Aphid Hunters")
    one = number(grid, "Aphid Hunters")
    assert grid.over == one and grid.place_of_open().height() == Cards.height(grid.items[one], grid._wide) > Cards.HIGH + 60
    assert [place.y() for place in grid.places] == before
    mouse(grid, middle(grid, "Baby Hate"))
    assert grid.over is None
    point_at(grid, "Aphid Hunters")
    click(grid, "Aphid Hunters")
    QApplication.sendEvent(grid.viewport(), QEvent(QEvent.Type.Leave))
    assert grid.over is None and grid.is_open(one) and grid.places[one].height() > Cards.HIGH
    moved = [new.y() - old for new, old in zip(grid.places, before)]
    below = [i for i, place in enumerate(grid.places) if place.x() == grid.places[one].x() and i > one]
    row = Cards.HIGH + GAP
    down = (grid.places[one].height() + GAP) // row * row  # it takes whole rows, so the others stay next to each other
    assert down and all(moved[i] == (down if i in below else 0) for i in range(204)), moved[:20]
    assert not any(a.intersects(b) for i, a in enumerate(grid.places) for b in grid.places[:i])
    click(grid, "Aphid Hunters")
    assert not grid.is_open(one) and [place.y() for place in grid.places] == before
    QTest.qWait(150)
    mouse(grid, middle(grid, "Aphid Hunters") + QPointF(3, 3))
    QTest.qWait(150)
    assert grid.over is None  # you just closed it, so the mouse has to go somewhere else first
    mouse(grid, middle(grid, "Baby Hate"))
    point_at(grid, "Aphid Hunters")
    assert grid.over == one


def test_a_card_at_the_bottom_opens_upwards(combos):
    grid, bar = combos.grid, combos.grid.verticalScrollBar()
    bar.setValue(bar.maximum())
    QTest.qWait(300)
    last = names(grid)[-1]
    point_at(grid, last)
    place = grid.place_of_open()
    assert place.contains(grid.places[-1]) and place.top() < grid.places[-1].top() and place.bottom() <= bar.value() + grid.viewport().height() + 1
    on_window = place.top() - bar.value()
    click(grid, last)
    assert grid.is_open(203) and abs(grid.places[-1].top() - bar.value() - on_window) <= 1


def test_a_quick_click_brings_it_into_view(combos):
    grid, bar = combos.grid, combos.grid.verticalScrollBar()
    bar.setValue(400)
    low = max(i for i, place in enumerate(grid.places) if place.top() < bar.value() + grid.viewport().height() - 20)
    spot = grid.places[low].topLeft() + QPointF(20, 10 - bar.value())
    mouse(grid, spot, QEvent.Type.MouseButtonPress, Qt.MouseButton.LeftButton)
    end = time.monotonic() + 10
    while grid._glide.state() == grid._glide.State.Running and time.monotonic() < end:
        QTest.qWait(10)
    assert grid.is_open(low) and abs(grid.places[low].bottom() - bar.value() - grid.viewport().height()) <= 1


def test_nothing_opens_while_it_scrolls(combos):
    grid = combos.grid
    point_at(grid, "Baby Hate")
    grid.verticalScrollBar().setValue(300)
    assert grid.over is None
    mouse(grid, QPointF(400, 300))
    QTest.qWait(120)
    assert grid.over is None
    grid.grab()


def test_search(combos):
    grid = combos.grid
    found = lambda text: (combos.search.entry.setText(text), names(grid))[1]
    assert found("red faction") == ["Red Faction"]
    assert set(found("music")) > {"Rock Star", "My Mixtape"} and found("MUSIC") == found("music")
    assert "Red Faction" in found("red extract") and "Rock Star" in found("critical chance mutation")
    assert found("zzz") == [] and "zzz" in grid.words
    grid.grab()
    assert len(found("")) == 204


def test_your_own_are_on_top_with_a_gap(window, combos):
    grid = combos.grid
    assert not grid._lines and number(grid, "Red Faction") > 100
    for bee in RED_FACTION:
        window._on_row(dict(bee))
    assert names(grid)[0] == "Red Faction" and len(grid.items) == len(set(names(grid))) == 204
    assert grid.places[1].y() - grid.places[0].bottom() == BETWEEN and grid.places[1].x() == 0
    assert grid.places[0].bottom() < grid._lines[0] < grid.places[1].y()
    window.grab()


def test_a_misread_name_and_a_new_combo(window, combos):
    cells = {(1, 2): {"Bee": "Puppy"}, (1, 3): {"Bee": "Riley"}, (2, 3): {"Bee": "Rad"}}
    combos.put([Combo("Red Factlon", ("[Hive Bonus] +1 Max Red Boost Stacks",), "#FFFA62", frozenset(cells))], cells)
    assert combos.grid.items[0].name == "Red Faction" and combos.grid.items[0].reward == "Red Extract"
    combos.put([Combo("Something New", ("[Hive Bonus] +5% Pollen",), "#FFFA62", frozenset(cells))], cells)
    new = combos.grid.items[0]
    assert (new.name, new.texts, new.reward) == ("Something New", ("+5% Pollen",), "") and len(combos.grid.items) == 205
    point_at(combos.grid, "Something New")
    window.grab()
