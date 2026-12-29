"""The tab User: your own beequips and stickers."""
import pytest
from PySide6.QtCore import QPointF, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from hivehub import cards, files
from hivehub.draw import picture
from hivehub.facts import BEEQUIPS, BEES

SCARF = {
    "Column": 4, "Row": 7, "Bee": "Rad", "Level": 15, "Beequip": "Warm Scarf", "BeequipLevel": 5, "BeequipColor": "Any", "BeequipLimit": 3,
    "BeequipTag": "Beesmas", "Potential": "1/5", "OnlyFor": ["Basic", "Rad"], "Modifiers": ["+29% Convert Amount (28+1)", "+26% Energy"],
    "Waxes": 1, "WaxKinds": ["Soft Wax"],
}  # fmt: skip
CANDY = {"Column": 1, "Row": 2, "Bee": "Fuzzy", "Level": 14, "Beequip": "Candy Ring", "Modifiers": ["+2% Ability Rate"]}


@pytest.fixture
def user(window):
    window.resize(1360, 1000)
    window.tabs.go(4)
    QApplication.processEvents()
    return window.user


def names(page):
    return [one.name for one in page.grid.items]


# ---------------------------------------------------------- beequips


def test_the_beequips_of_your_bees(window, user, monkeypatch):
    page, seen = window.your_beequips, []
    assert page.isVisible() and not names(page) and page.grid.words == "Press Collect data to see the beequips of your bees here."
    window._on_row(dict(SCARF))
    window._on_row(dict(CANDY))
    window._on_row(CANDY | {"Row": 3, "Bee": "Precise"})
    window._on_row({"Column": 2, "Row": 2, "Bee": "Rage", "Level": 3})
    assert names(page) == ["Candy Ring", "Candy Ring", "Warm Scarf"] and [group.name for _, group in page.grid.bars] == ["Non-event", "Beesmas"]
    monkeypatch.setattr(cards, "picture", lambda kind, name: seen.append((kind, name)) or picture(kind, name))
    written = []
    monkeypatch.setattr(cards, "write", lambda p, text, *_, **__: written.append(text))
    page.grid._drawn.clear()
    page.grid.grab()
    assert {("faces", "Rad"), ("faces", "Fuzzy"), ("faces", "Precise"), ("rewards", "Soft Wax")} < set(seen) and ("faces", "Basic") not in seen
    assert {"Warm Scarf", "Worn by:", "Rad Bee", "+29% Convert Amount (28+1)", "Waxes Used: 1"} < set(written) and "X" not in written


def test_another_beequip(window, user):
    page = window.your_beequips
    window._on_row(dict(SCARF))
    window._on_row(SCARF | {"Beequip": "Toy Horn", "Modifiers": []})
    assert names(page) == ["Toy Horn"]
    window._reset()
    assert not names(page)
    window._undo()
    assert names(page) == ["Toy Horn"]
    window.tabs.go(0)
    window.hive.remove((3, 6))
    assert names(page) == ["Toy Horn"], "it only looks again when you do"
    window.tabs.go(4)
    assert not names(page)


def test_every_beequip_fits_on_its_card(window, user):
    page = window.your_beequips
    cells = {(i % 5, i // 5): {"Bee": bee, "Level": 15, "Beequip": name, "Potential": "5/5", "Waxes": 0, "Modifiers": [bonus.texts[-1] for bonus in one.bonuses]}
             for i, (bee, (name, one)) in enumerate(zip(list(BEES) * 2, list(BEEQUIPS.items())))}  # fmt: skip
    window.hive.fill(cells)
    assert len(names(page)) == 41
    for wide, high in ((940, 600), (1360, 1040), (2400, 900)):
        window.resize(wide, high)
        QApplication.processEvents()
        grid, bar = page.grid, page.grid.verticalScrollBar()
        everything = grid.places + [place for place, _ in grid.bars]
        assert not any(a.intersects(b) for i, a in enumerate(everything) for b in everything[:i])
        assert all(place.right() <= grid.viewport().width() for place in everything)
        for place in range(0, bar.maximum() + 1, max(1, bar.pageStep())):
            bar.setValue(place)
            window.grab()


def test_search_your_beequips(window, user):
    window._on_row(dict(SCARF))
    window._on_row(dict(CANDY))
    page = window.your_beequips
    found = lambda text: (page.search.entry.setText(text), names(page))[1]
    assert found("rad") == found("convert") == found("beesmas") == found("soft wax") == ["Warm Scarf"] and found("fuzzy") == ["Candy Ring"]
    assert found("zzz") == [] and page.grid.words == "Nothing found for \u201czzz\u201d." and len(found("")) == 2


# ---------------------------------------------------------- stickers


def shown(page):
    """What is in the book and in the stack."""
    found = {group.name: [(one.sticker.name, one.amount) for one in group.items] for _, group in page.grid.bars}
    return found.get("Sticker Book", []), found.get("Sticker Stack", [])


def test_your_stickers(window, user, make_window):
    user.tabs.go(1)
    page = window.your_stickers
    assert page.isVisible() and not page.grid.items and page.grid.words == "Press Collect data to see your stickers here."
    window._on_row({"Book": {"Moai": 2, "Red X": 1, "Nothing Like It": 4}, "Stack": {"Red X": True, "Saturn": True, "Moai": False, "Nothing Like It": True}})
    assert shown(page) == ([("Red X", 1), ("Moai", 2)], [("Red X", 0), ("Saturn", 0)]), "in the order of the game"
    window.grab()
    window.close()
    again = make_window()
    assert again.your_stickers.book == {"Moai": 2, "Red X": 1} and again.your_stickers.stack == {"Red X": True, "Saturn": True, "Moai": False}
    again._on_row({"Book": {}, "Stack": {"Moai": True, "TNT": False}})  # and then you gave them away
    assert again.your_stickers.book == {} and again.your_stickers.stack == {"Red X": True, "Saturn": True, "Moai": True, "TNT": False}


def test_the_card_of_your_sticker(window, user):
    user.tabs.go(1)
    page, grid = window.your_stickers, window.your_stickers.grid
    window._on_row({"Book": {"Moai": 2, "Red X": 1}, "Stack": {"Red X": True}})
    for name, amount, says in (("Moai", 2, ("In Book: 2", "In Stack: No")), ("Red X", 0, ("In Book: 1", "In Stack: Yes"))):
        number = next(i for i, one in enumerate(grid.items) if (one.sticker.name, one.amount) == (name, amount))
        place = grid.places[number].center() - QPointF(0, grid._shift)
        QTest.mouseClick(grid.viewport(), Qt.MouseButton.LeftButton, pos=place.toPoint())
        assert page.card.isVisible() and page.card.values["Sticker"].name == name and page.card.values["Yours"] == says
        assert grid.chosen is grid.items[number]
        window.grab()
    window.setFocus()
    QTest.keyClick(window, Qt.Key.Key_Escape)
    assert not page.card.isVisible() and grid.chosen is None
    page.search.entry.setText("moai")
    assert shown(page) == ([("Moai", 2)], [])


def test_a_file_that_is_broken(make_window):
    files.save("stickers", "{oops")
    window = make_window()
    assert window.your_stickers.book is None and window.your_stickers.stack is None
