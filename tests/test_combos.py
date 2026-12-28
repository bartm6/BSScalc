"""The hive combos: the list that comes with the program, and their cards."""
import pytest
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QApplication

from bbscalc.combos import all_known, file_name
from bbscalc.draw import PICTURES
from bbscalc.facts import BEES, MUTATIONS
from bbscalc.hive import Combo

KNOWN = all_known()
RED_FACTION = [
    {"Column": 3, "Row": 7, "Bee": "Riley", "Combo": ["Red Faction"]},
    {"Column": 3, "Row": 8, "Bee": "Precise", "Combo": ["Red Faction"]},
    {"Column": 4, "Row": 7, "Bee": "Rad", "Combo": ["Red Faction"]},
]


@pytest.fixture
def combos(window):
    window.tabs.go(1)
    QApplication.processEvents()
    return window.combos


def test_the_list():
    assert len(KNOWN) == len({file_name(entry.name).lower() for entry in KNOWN}) == 204
    mutations = {bonus.after.strip(" %") for bonus in MUTATIONS} | {""}
    for entry in KNOWN:
        assert 3 <= len(entry.bees) <= 6 and {bee.removeprefix("Gifted ") for bee in entry.bees} <= set(BEES), entry.name
        assert entry.mutation in mutations and entry.reward and entry.amount > 0, entry.name
        assert entry.texts and not any("Hive Bonus" in text for text in entry.texts), entry.name


def test_the_icons(app):
    """Every icon belongs to a combo or a reward. What has no icon yet can still be drawn."""
    icons = {file.stem for file in (PICTURES / "combos").glob("*.png")}
    assert icons <= {file_name(entry.name) for entry in KNOWN}
    assert {file.stem for file in (PICTURES / "rewards").glob("*.png")} <= {file_name(entry.reward) for entry in KNOWN}
    for entry in KNOWN:
        if file_name(entry.name) in icons:
            assert not QPixmap(str(PICTURES / "combos" / f"{file_name(entry.name)}.png")).isNull(), entry.name
        else:
            assert len(entry.cells) == len(entry.bees), entry.name


def test_every_card(window, combos):
    grid, bar = combos.grid, combos._scroll.verticalScrollBar()
    assert len(grid.entries) == 204
    for wide, high in ((940, 600), (1387, 1040), (2400, 900)):
        window.resize(wide, high)
        QApplication.processEvents()
        places = grid._places
        assert len(places) == 204 and max(place.bottom() for place in places) <= grid.height() + 1
        assert not any(a.intersects(b) for i, a in enumerate(places) for b in places[:i])
        assert all(place.width() >= 270 and place.right() <= grid.width() + 0.01 for place in places)
        for place in range(0, bar.maximum() + 1, max(1, bar.pageStep())):
            bar.setValue(place)
            window.grab()
    assert len(grid._drawn) <= 80


def test_search(combos):
    names = lambda text: (combos.search.entry.setText(text), [entry.name for entry in combos.grid.entries])[1]
    assert names("red faction") == ["Red Faction"]
    assert set(names("music")) > {"Rock Star", "My Mixtape"} and names("MUSIC") == names("music")
    assert "Red Faction" in names("red extract") and "Rock Star" in names("critical chance mutation")
    assert names("zzz") == [] and "zzz" in combos.grid.words
    combos.grid.grab()
    assert len(names("")) == 204


def test_your_own_come_first(window, combos):
    for bee in RED_FACTION:
        window._on_row(dict(bee))
    assert combos.grid.entries[0].name == "Red Faction" and len(combos.grid.entries) == 204


def test_a_misread_name_and_a_new_combo(window, combos):
    cells = {(1, 2): {"Bee": "Puppy"}, (1, 3): {"Bee": "Riley"}, (2, 3): {"Bee": "Rad"}}
    combos.put([Combo("Red Factlon", ("[Hive Bonus] +1 Max Red Boost Stacks",), "#FFFA62", frozenset(cells))], cells)
    assert combos.grid.entries[0].name == "Red Faction" and combos.grid.entries[0].reward == "Red Extract"
    combos.put([Combo("Something New", ("[Hive Bonus] +5% Pollen",), "#FFFA62", frozenset(cells))], cells)
    new = combos.grid.entries[0]
    assert (new.name, new.texts, new.reward) == ("Something New", ("+5% Pollen",), "") and len(combos.grid.entries) == 205
    window.grab()
