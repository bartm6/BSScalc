"""The tab User: your own beequips and stickers."""

import pytest
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from hivehub import cards, files
from hivehub import user as user_file
from hivehub.draw import picture
from hivehub.facts import BEEQUIPS, BEES

SCARF = {
    "Column": 4, "Row": 7, "Bee": "Rad", "Level": 15, "Beequip": "Warm Scarf", "BeequipLevel": 5, "BeequipColor": "Any", "BeequipLimit": 3,
    "BeequipTag": "Beesmas", "Potential": "1/5", "OnlyFor": ["Basic", "Rad"], "Modifiers": ["+29% Convert Amount (28+1)", "+26% Energy"],
    "Waxes": 1, "WaxKinds": ["Soft Wax"],
}  # fmt: skip
KEPT = {"Beequip": "Warm Scarf", "BeequipTag": "Beesmas", "Potential": "2/5", "Modifiers": ["+3% Convert Amount"], "Waxes": 0, "WaxKinds": []}
CANDY = {"Column": 1, "Row": 2, "Bee": "Fuzzy", "Level": 14, "Beequip": "Candy Ring", "Modifiers": ["+2% Ability Rate"]}


@pytest.fixture
def user(window):
    window.resize(1360, 1000)
    window.tabs.go(4)
    QApplication.processEvents()
    return window.user


def names(page):
    return [one.name for one in page.grid.items]


def collect(window, *bees, how="done"):
    """What the macro reads, from the start to the end."""
    window._go()
    for bee in bees:
        window._on_row(dict(bee))
    window._on_finished(how, "", "")
    window.tabs.go(4)
    QApplication.processEvents()


# ---------------------------------------------------------- beequips


def test_the_beequips_of_your_bees(window, user, monkeypatch):
    page, seen, written = window.your_beequips, [], []
    assert page.isVisible() and not names(page) and page.grid.words == "Press Inspect hive to see your beequips here."
    collect(window, SCARF, CANDY, CANDY | {"Row": 3}, {"Column": 2, "Row": 2, "Bee": "Rage", "Level": 3})
    assert names(page) == ["Candy Ring", "Candy Ring", "Warm Scarf"] and [group.name for _, group in page.grid.bars] == ["Non-event", "Beesmas"]
    monkeypatch.setattr(user_file, "picture", lambda kind, name: seen.append((kind, name)) or picture(kind, name))
    page.grid._drawn.clear()
    page.grid.grab()
    assert {("faces", "Rad"), ("faces", "Fuzzy")} == set(seen), "the bee that wears it is in the corner"
    monkeypatch.setattr(cards, "picture", lambda kind, name: seen.append((kind, name)) or picture(kind, name))
    monkeypatch.setattr(cards, "write", lambda p, text, *_, **__: written.append(text))
    page.open(page.grid.items[2])
    page.card.grab()
    assert {("faces", "Rad"), ("rewards", "Soft Wax")} < set(seen) and ("faces", "Basic") not in seen
    assert {"Warm Scarf", "Worn by:", "Rad Bee", "+29% Convert Amount (28+1)", "Waxes Used: 1", "X"} < set(written)
    page.open(page.grid.items[1])  # two bees with exactly the same: every beequip has its own place
    assert page.grid.items.index(page.grid.chosen) == 1


def test_the_beequips_that_no_bee_wears(window, user, make_window, monkeypatch):
    """The ones in your Beequip Case and in the Beequip Storage are here too, without a bee in the corner."""
    page, seen = window.your_beequips, []
    kept = {"Case": [KEPT | {"Beequip": "Beret"}, KEPT], "Storage": [KEPT, KEPT | {"Beequip": "Something Else"}, "?"]}
    window._go()
    window._on_row(dict(SCARF))
    for name, all_ in kept.items():
        window._on_row({name: all_})
    window._on_finished("done", "", "")
    window.tabs.go(4)
    QApplication.processEvents()
    assert names(page) == ["Beret", "Warm Scarf", "Warm Scarf", "Warm Scarf"] and [one.place for one in page.grid.items[1:]] == [(4, 7), (0, 2), (0, 3)]
    monkeypatch.setattr(user_file, "picture", lambda kind, name: seen.append((kind, name)) or picture(kind, name))
    page.grid._drawn.clear()
    page.grid.grab()
    assert seen == [("faces", "Rad")]
    written = []
    monkeypatch.setattr(cards, "write", lambda p, text, *_, **__: written.append(text))
    for i, words in ((1, "Worn by:"), (2, "In your Beequip Case"), (3, "In your Beequip Storage")):
        page.open(page.grid.items[i])
        written.clear()
        page.card.grab()
        assert words in written and ("+3% Convert Amount" in written) == (i > 1)
    found = lambda text: (page.search.entry.setText(text), names(page))[1]
    assert found("storage") == ["Warm Scarf"] and found("beequip case") == ["Beret", "Warm Scarf"] and len(found("")) == 4
    window.close()
    again = make_window()
    again.tabs.go(4)
    assert names(again.your_beequips) == ["Beret", "Warm Scarf", "Warm Scarf", "Warm Scarf"]
    again._on_row({"Storage": []})  # and now that one is empty. In the Case it didn't look this time
    assert names(again.your_beequips) == ["Beret", "Warm Scarf", "Warm Scarf"] and again.mine.kept["Storage"] == []
    collect(again, CANDY)
    assert names(again.your_beequips) == ["Beret", "Candy Ring", "Warm Scarf"]


def test_only_what_was_collected(window, user, make_window):
    """What you change in the hive isn't yours in the game."""
    page = window.your_beequips
    collect(window, SCARF, CANDY)
    window.hive.change((3, 6), Beequip="Toy Horn", Modifiers=[])
    window.hive.change((4, 4), Bee="Rage", Level=15, Beequip="Bandage")
    window.hive.remove((0, 1))
    assert names(page) == ["Candy Ring", "Warm Scarf"]
    window.tabs.go(0)
    QTest.mouseClick(window.clear, Qt.MouseButton.LeftButton)
    assert not window.hive.cells and names(page) == ["Candy Ring", "Warm Scarf"]
    collect(window, SCARF | {"Beequip": "Kazoo"}, how="failed")
    assert names(page) == ["Candy Ring", "Warm Scarf"], "that one stopped halfway"
    window.close()
    again = make_window()
    again.tabs.go(4)
    assert names(again.your_beequips) == ["Candy Ring", "Warm Scarf"] and [bee["Beequip"] for bee in again.hive.cells.values()] == ["Kazoo"]
    collect(again, CANDY)
    assert names(again.your_beequips) == ["Candy Ring"]


def test_every_beequip_has_a_card(window, user):
    page = window.your_beequips
    bees = [{"Column": i % 5 + 1, "Row": i // 5 + 1, "Bee": bee, "Level": 15, "Beequip": name, "Potential": "5/5", "Waxes": 0, "Modifiers": [bonus.texts[-1] for bonus in one.bonuses]}
            for i, (bee, (name, one)) in enumerate(zip(list(BEES) * 2, list(BEEQUIPS.items())))]  # fmt: skip
    collect(window, *bees)
    assert len(names(page)) == 41
    for wide, high in ((940, 600), (1360, 1040), (2400, 900)):
        window.resize(wide, high)
        QApplication.processEvents()
        for one in page.grid.items:
            page.open(one)
            assert page.shelf.rect().contains(page.card.geometry()), one.name
        window.grab()


def test_the_bar_is_always_there(window, user):
    """It's between the icons and the card. When everything fits, its handle is as high as the bar."""
    collect(window, SCARF, CANDY)
    window._on_row({"Book": {"Moai": 2, "Red X": 1}})
    for tab, section, pages in ((4, window.user, (window.your_beequips, window.your_stickers)), (1, window.collectables, (None, window.stickers, window.beequips))):
        window.tabs.go(tab)
        for number, page in enumerate(pages):
            if not page:
                continue
            section.tabs.go(number)
            for wide, high in ((1360, 1000), (3000, 2400), (940, 600)):
                window.resize(wide, high)
                QApplication.processEvents()
                grid, bar = page.grid, page.grid.verticalScrollBar()
                fits = max(place.bottom() for place in grid.places) + grid.EDGE <= grid.viewport().height() + 1
                assert bar.isVisible() and bar.height() == grid.height() and (bar.maximum() == 0) == fits, (page, wide)
                assert tab == 1 or fits
                assert high < 2400 or fits  # there is room for all of them here
                page.open(grid.items[0])
                assert bar.mapTo(page.shelf, QPoint(bar.width(), 0)).x() <= page.card.x()
                bar.setValue(bar.maximum())
                assert (grid._shift > 0) == (not fits)
                window.grab()


def test_search_your_beequips(window, user):
    collect(window, SCARF, CANDY)
    page = window.your_beequips
    found = lambda text: (page.search.entry.setText(text), names(page))[1]
    assert found("rad") == found("convert") == found("beesmas") == found("soft wax") == ["Warm Scarf"] and found("fuzzy") == ["Candy Ring"]
    assert found("zzz") == [] and page.grid.words == "Nothing found for \u201czzz\u201d." and len(found("")) == 2
    assert [group.name for _, group in page.grid.bars] == ["Non-event", "Beesmas"] and [len(group.items) for _, group in page.grid.bars] == [1, 1]
    collect(window, SCARF)
    assert [len(group.items) for _, group in page.grid.bars] == [0, 1]  # the names of those stay


# ---------------------------------------------------------- stickers


def shown(page):
    return [(one.sticker.name, one.amount) for one in page.grid.items]


def test_your_sticker_book(window, user, make_window):
    """The ones in your Sticker Stack aren't here, but in Collectables with a check."""
    user.tabs.go(1)
    page = window.your_stickers
    assert page.isVisible() and not page.grid.items and page.grid.words == "Press Inspect hive to see your stickers here."
    window._on_row({"Book": {"Moai": 2, "Red X": 1, "Nothing Like It": 4}, "Stack": {"Red X": True, "Saturn": True, "Moai": False, "Nothing Like It": True}})
    assert shown(page) == [("Red X", 1), ("Moai", 2)], "in the order of the game"
    kinds = ["Cub Skins", "Hive Skins", "Vouchers", "Stickers"]
    assert [group.name for _, group in page.grid.bars] == kinds and not any(one.check for one in page.grid.items)  # also of what you don't have
    page.search.entry.setText("moai")
    assert [group.name for _, group in page.grid.bars] == kinds and shown(page) == [("Moai", 2)]
    page.search.entry.clear()
    window._on_row({"Book": {"Moai": 2, "Red X": 1, "Brown Cub Skin": 1, "Basic Red Hive Skin": 1}})
    assert [group.name for _, group in page.grid.bars] == kinds, "like in Collectables"
    window._on_row({"Book": {"Moai": 2, "Red X": 1}})
    window.grab()
    window.close()
    again = make_window()
    album = again.mine.album
    assert album.book == {"Moai": 2, "Red X": 1} and album.stack == {"Red X": True, "Saturn": True, "Moai": False}
    again._on_row({"Book": {}, "Stack": {"Moai": True, "TNT": False}})  # and then you gave them away
    assert album.book == {} and album.stack == {"Red X": True, "Saturn": True, "Moai": True, "TNT": False}


def test_the_card_of_your_sticker(window, user):
    user.tabs.go(1)
    page, grid = window.your_stickers, window.your_stickers.grid
    window._on_row({"Book": {"Moai": 2, "Red X": 1}, "Stack": {"Red X": True}})
    for name, says in (("Moai", ("In Book: 2",)), ("Red X", ("In Book: 1",))):
        number = [one.sticker.name for one in grid.items].index(name)
        place = grid.places[number].center() - QPointF(0, grid._shift)
        QTest.mouseClick(grid.viewport(), Qt.MouseButton.LeftButton, pos=place.toPoint())
        assert page.card.isVisible() and page.card.values["Sticker"].name == name and page.card.values["Yours"] == says
        assert grid.chosen is grid.items[number]
        window.grab()
    window.setFocus()
    QTest.keyClick(window, Qt.Key.Key_Escape)
    assert not page.card.isVisible() and grid.chosen is None
    page.search.entry.setText("moai")
    assert shown(page) == [("Moai", 2)]


@pytest.mark.parametrize("text", ["{oops", "[]", "5", '{"hive": 5, "book": 3}', '{"hive": [5, {}], "book": {"Moai": "x"}, "stack": [], "owner": "", "when": "a", "saved": 0}'])
def test_a_file_that_is_broken(make_window, text):
    files.save("mine", text)
    window = make_window()
    assert not window.mine.hive.cells and not window.mine.album.book and not window.mine.album.stack
