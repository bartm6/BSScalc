"""The hive combos: the list that comes with the program, their shapes and their cards."""
import time

import pytest
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QApplication

from bbscalc.combos import BEE, BEES as BEES_WIDE, HIGH, ON_ICON, Cards, all_known, file_name
from bbscalc.draw import PICTURES
from bbscalc.facts import BEES, MUTATIONS, combo_named, combos_in, hive_combos
from bbscalc.grid import BETWEEN
from bbscalc.hive import Combo, Hive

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


def test_the_list():
    assert len(KNOWN) == len({file_name(entry.name).lower() for entry in KNOWN}) == 204
    mutations = {bonus.after.strip(" %") for bonus in MUTATIONS} | {""}
    for entry in KNOWN:
        assert 3 <= len(entry.bees) <= 6 and {bee.removeprefix("Gifted ") for bee in entry.bees} <= set(BEES), entry.name
        assert entry.mutation in mutations and entry.reward and entry.amount > 0, entry.name
        assert entry.texts and not any("Hive Bonus" in text for text in entry.texts), entry.name


def test_the_icons(app):
    """There is one for every combo and every reward, and they fit on a card."""
    for entry in KNOWN:
        icon = QPixmap(str(PICTURES / "combos" / f"{file_name(entry.name)}.png"))
        assert not icon.isNull(), entry.name
        assert icon.width() * BEE / ON_ICON < BEES_WIDE, entry.name
        assert not QPixmap(str(PICTURES / "rewards" / f"{file_name(entry.reward)}.png")).isNull(), entry.reward


def test_every_combo_has_its_own_shape():
    """The bees are next to each other in the hive, and the bees alone already tell which combo it is."""
    without = [combo.name for combo in hive_combos() if not combo.at]
    assert without == ["Honey Buds"]  # its icon isn't known yet
    for combo in hive_combos():
        if combo.name in without:
            continue
        assert len(combo.at) == len(combo.bees) and combo.at[0] == (0, 0)
        first = combo.bees[0].split()[-1]
        places = next(found[0] for row in range(3, 7) for column in range(5) if (found := combo.places(first, column, row)))
        assert sorted(places.values()) == sorted(combo.bees) and len(places) == len(combo.bees)
        group, check = set(), [next(iter(places))]
        while check:
            cell = check.pop()
            group.add(cell)
            check += [other for other in Hive._neighbours(*cell) if other in places and other not in group]
        assert group == set(places), combo.name
        assert combos_in({cell: bee.split()[-1] for cell, bee in places.items()}) == [(combo, places)], combo.name


def test_one_bee_tells_where_the_others_are():
    red = combo_named("Red Factlon")
    assert red.name == "Red Faction" and combo_named("Nothing Like It") is None
    there = {(2, 7): "Gifted Precise", (2, 6): "Gifted Riley", (3, 6): "Gifted Rad"}
    for bee, column, row in (("Riley", 2, 6), ("Precise", 2, 7), ("Rad", 3, 6)):
        assert red.places(bee, column, row) == [there]
    assert not red.places("Rad", 0, 5) and not red.places("Riley", 2, 9) and not red.places("Basic", 2, 6)  # outside the hive
    assert len(combo_named("Anger Unmanagement").places("Rage", 2, 4)) == 2  # it has two of them


def test_what_a_card_shows(window, combos):
    """Its icon, the reward, its name and all that it does. The cards are all equally big."""
    grid, bar = combos.grid, combos.grid.verticalScrollBar()
    for wide, high in ((940, 600), (1360, 1040), (2400, 900)):
        window.resize(wide, high)
        QApplication.processEvents()
        assert len(grid.places) == 204 and len({round(place.width(), 2) for place in grid.places}) == 1
        assert {round(place.height()) for place in grid.places} == {HIGH}
        assert not any(a.intersects(b) for i, a in enumerate(grid.places) for b in grid.places[:i])
        assert all(place.width() >= Cards.WIDE - 1 and place.right() <= grid.viewport().width() for place in grid.places)
        for entry, place in zip(grid.items, grid.places):
            name, corner, size, bonuses = Cards._lay(entry, grid.wide)
            assert [" ".join(one.lines) for one in bonuses] == list(entry.texts) and size >= 11
            assert name.bottom() < corner.y() and corner.y() + bonuses[-1].box.bottom() < place.height()
            assert not any(a.box.intersects(b.box) for a, b in zip(bonuses, bonuses[1:]))
            assert len(Cards.parts(entry, grid.wide, 1.0)) == 3
        for place in range(0, bar.maximum() + 1, max(1, bar.pageStep())):
            bar.setValue(place)
            window.grab()
        bar.setValue(bar.maximum())
        assert abs(max(place.bottom() for place in grid.places) - bar.maximum() - grid.viewport().height()) <= 1


def test_first_the_ones_with_the_fewest_bees(combos):
    entries = combos.grid.items
    assert [len(entry.bees) for entry in entries] == sorted(len(entry.bees) for entry in entries)
    for many in (3, 4, 5, 6):
        some = [entry.name.lower().replace("'", "") for entry in entries if len(entry.bees) == many]
        assert some == sorted(some) and some


def test_cards_are_ready_before_you_scroll_to_them(combos):
    end = time.monotonic() + 30
    while combos.grid._todo and time.monotonic() < end:
        QApplication.processEvents()
    assert set(combos.grid._parts) == set(combos.grid.items)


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
    assert [(group.name, group.tag) for _, group in grid.bars] == [("Not used", f"{many} bees") for many in (3, 4, 5, 6)]
    assert names(grid).index("Red Faction") > 50
    for bee in RED_FACTION:
        window._on_row(dict(bee))
    assert names(grid)[0] == "Red Faction" and len(grid.items) == len(set(names(grid))) == 204
    (yours, first), (others, second) = grid.bars[:2]
    assert (first.name, first.yours, second.name, second.yours) == ("Used", True, "Not used", False)
    assert yours.bottom() < grid.places[0].top() and grid.places[0].bottom() + BETWEEN == others.top() and others.bottom() < grid.places[1].top()
    assert grid.places[1].x() == 0
    window.grab()


def test_a_misread_name_and_a_new_combo(window, combos):
    cells = {(1, 2): {"Bee": "Puppy"}, (1, 3): {"Bee": "Riley"}, (2, 3): {"Bee": "Rad"}}
    combos.put([Combo("Red Factlon", ("[Hive Bonus] +1 Max Red Boost Stacks",), "#FFFA62", frozenset(cells))], cells)
    assert combos.grid.items[0].name == "Red Faction" and combos.grid.items[0].reward == "Red Extract"
    combos.put([Combo("Something New", ("[Hive Bonus] +5% Pollen",), "#FFFA62", frozenset(cells))], cells)
    new = combos.grid.items[0]
    assert (new.name, new.texts, new.reward) == ("Something New", ("+5% Pollen",), "") and len(combos.grid.items) == 205
    window.grab()
