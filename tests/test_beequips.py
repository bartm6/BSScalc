"""Collectables > Beequips."""
import pytest
from PySide6.QtWidgets import QApplication

from bbscalc.draw import picture
from bbscalc.facts import BEEQUIPS, BEES, Bonus


@pytest.fixture
def beequips(window):
    window.resize(1360, 1000)
    window.tabs.go(1)
    window.collectables.tabs.go(2)
    QApplication.processEvents()
    return window.beequips


def names(grid):
    return [item.name for item in grid.items]


def test_all_of_them_have_a_card(window, beequips):
    grid, bar = beequips.grid, beequips.grid.verticalScrollBar()
    assert names(grid) == sorted(BEEQUIPS) and len(grid.items) == 41
    for name, one in BEEQUIPS.items():
        assert picture("beequips", name) and set(one.bees) <= set(BEES) and all(picture("faces", bee) for bee in one.bees), name
        assert one.bonuses and one.level and one.limit and one.color in ("Any", "Red", "Blue"), name
    for wide, high in ((940, 600), (1360, 1040), (2400, 900)):
        window.resize(wide, high)
        QApplication.processEvents()
        assert not any(a.intersects(b) for i, a in enumerate(grid.places) for b in grid.places[:i])
        assert all(place.right() <= grid.viewport().width() for place in grid.places)
        for place in range(0, bar.maximum() + 1, max(1, bar.pageStep())):
            bar.setValue(place)
            window.grab()


def test_how_a_bonus_is_written():
    for bonus, text in (
        (Bonus("+", "% Convert Amount", 20, 70), "+Convert Amount%"), (Bonus("+", " Gather Amount", 5, 55), "+Gather Amount"),
        (Bonus("[Hive Bonus] +", "% Pine Tree Forest Pollen", 5, 20), "+Pine Tree Forest Pollen%"),
        (Bonus("[Hive Bonus] x", " Pepper Patch Pollen", 1.03, 1.08), "xPepper Patch Pollen"), (Bonus("-", "% Energy", 10, 20), "-Energy%"),
        (Bonus("+Ability: ", "Melody"), "+Ability: Melody"),
    ):  # fmt: skip
        assert bonus.name == text
    assert [bonus.name for bonus in BEEQUIPS["Pinecone"].bonuses] == [
        "+Convert Amount%", "+Ability Rate%", "+Pine Tree Forest Capacity%", "+Pine Tree Forest Pollen%",
    ]  # fmt: skip


def test_your_own_are_on_top(window, beequips):
    grid = beequips.grid
    for row, name in enumerate(("Toy Horn", "Bandage", "Toy Horn", "Nothing Like It", "")):
        window._on_row({"Column": 1, "Row": row + 1, "Bee": "Rage", "Level": 15, "Beequip": name})
    assert names(grid)[:2] == ["Bandage", "Toy Horn"] and len(grid.items) == len(set(names(grid))) == 41
    assert len(grid._lines) == 1 and names(grid)[2:] == sorted(set(BEEQUIPS) - {"Bandage", "Toy Horn"})


def test_search(beequips):
    found = lambda text: (beequips.search.entry.setText(text), names(beequips.grid))[1]
    assert found("pinecone") == ["Pinecone"] and "Toy Horn" in found("rage") and "Icicles" in found("blue bomb")
    assert set(found("beesmas red")) >= {"Electric Candle", "Festive Wreath"}
    assert found("zzz") == [] and "zzz" in beequips.grid.words
    assert len(found("")) == 41
