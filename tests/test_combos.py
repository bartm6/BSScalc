"""The hive combos: the list that comes with the program, their shapes and their cards."""
import cv2
import numpy as np
import pytest
from PySide6.QtGui import QColor, QImage, QPixmap
from PySide6.QtWidgets import QApplication

from hivehub.comb import next_to
from hivehub.combos import BEE, BEES as BEES_WIDE, HIGH, ON_ICON, Cards, file_name, in_order, needs
from hivehub.draw import PICTURES, paper
from hivehub.facts import BEES, MUTATIONS, combo_named, combos_in, hive_combos, mutation_colour

KNOWN = in_order()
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
    assert len(KNOWN) == len({file_name(combo.name).lower() for combo in KNOWN}) == 204
    mutations = {bonus.after.strip(" %") for bonus in MUTATIONS} | {""}
    for combo in KNOWN:
        assert 3 <= len(combo.bees) <= 6 and {bee.removeprefix("Gifted ") for bee in combo.bees} <= set(BEES), combo.name
        assert combo.mutation in mutations and combo.reward and combo.amount > 0, combo.name
        assert combo.does and not any("Hive Bonus" in text for text in combo.does), combo.name


def test_the_icons(app):
    """There is one for every combo and every reward, and they fit on a card."""
    for combo in KNOWN:
        icon = QPixmap(str(PICTURES / "combos" / f"{file_name(combo.name)}.png"))
        assert not icon.isNull(), combo.name
        assert icon.width() * BEE / ON_ICON < BEES_WIDE, combo.name
        assert not QPixmap(str(PICTURES / "rewards" / f"{file_name(combo.reward)}.png")).isNull(), combo.reward


def test_the_icons_show_what_the_bees_need():
    """A gifted bee has a star at the top right, and a mutated one a sign at the bottom left, in the colour of that mutation."""
    colours = {bonus.after.strip(" %") for bonus in MUTATIONS}
    colours = {name: [int(mutation_colour(name)[i : i + 2], 16) for i in (5, 3, 1)] for name in colours}
    turns = np.radians([30, 90, 150, 210, 270, 330])
    for combo in KNOWN:
        icon = cv2.imread(str(PICTURES / "combos" / f"{file_name(combo.name)}.png")).astype(int)  # blue, green and red
        left, top = min(x for x, _ in combo.at), min(y for _, y in combo.at)
        for bee, (x, y) in zip(combo.bees, combo.at):
            x, y = 43.4 + 54.5 * (x - left), 38.1 + 31.7 * (y - top)  # its middle
            corner = icon[int(y - 28) + 8 : int(y - 28) + 14, int(x + 3) + 18 : int(x + 3) + 22]
            star = (np.abs(corner - (20, 110, 137)).max(axis=2) < 25).mean() > 0.18  # its dark edge
            assert star == bee.startswith("Gifted "), (combo.name, bee)
            sign = icon[(y + 16.2 + 6 * np.sin(turns)).astype(int), (x - 16.3 + 6 * np.cos(turns)).astype(int)]
            black, colour = sign[::2], sign[1::2]
            assert (colour.max(axis=1).min() - black.max() > 70) == bool(combo.mutation), (combo.name, bee)
            if combo.mutation:
                assert min(colours, key=lambda name: np.abs(np.median(colour, axis=0) - colours[name]).sum()) == combo.mutation, (combo.name, bee)


def test_every_combo_has_its_own_shape():
    """The bees are next to each other in the hive, and the bees alone already tell which combo it is."""
    for combo in hive_combos():
        assert len(combo.at) == len(combo.bees) and combo.at[0] == (0, 0)
        first = combo.bees[0].split()[-1]
        places = next(found[0] for row in range(3, 7) for column in range(5) if (found := combo.places(first, column, row)))
        assert sorted(places.values()) == sorted(combo.bees) and len(places) == len(combo.bees)
        group, check = set(), [next(iter(places))]
        while check:
            cell = check.pop()
            group.add(cell)
            check += [other for other in next_to(*cell) if other in places and other not in group]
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
        for combo, place in zip(grid.items, grid.places):
            name, corner, size, bonuses = Cards._lay(combo, place.width(), place.height())
            assert [" ".join(one.lines) for one in bonuses] == [*needs(combo), *combo.does] and size >= 11
            assert name.bottom() < corner.y() and corner.y() + bonuses[-1].box.bottom() < place.height()
            assert not any(a.box.intersects(b.box) for a, b in zip(bonuses, bonuses[1:]))
        for place in range(0, bar.maximum() + 1, max(1, bar.pageStep())):
            bar.setValue(place)
            window.grab()
        bar.setValue(bar.maximum())
        assert abs(max(place.bottom() for place in grid.places) - grid._shift - grid.viewport().height()) <= 1


def test_a_card_says_which_mutation_it_needs(app):
    """On one line above what it does, with the mutation in its own colour."""
    assert needs(combo_named("Crystal Snowballs")) == ["Requires *Convert Amount* Mutations"] and not needs(combo_named("Red Faction"))
    colours = {bonus.after.strip(" %"): QColor(mutation_colour(bonus.after)).getRgb()[:3] for bonus in MUTATIONS}
    ratio = 3  # so that the letters have a colour of their own, and not only edges
    for wide in (400, 600):
        for mutation in colours:
            combo = next(combo for combo in KNOWN if combo.mutation == mutation)
            _, corner, _, bonuses = Cards._lay(combo, wide, HIGH)
            box = bonuses[0].box.translated(corner)
            assert len(bonuses[0].lines) == 1 and not any("*" in line for one in bonuses[1:] for line in one.lines)
            drawn, p = paper(wide, HIGH, ratio)
            Cards.draw(p, combo, wide, HIGH, None)
            p.end()
            image = drawn.toImage().convertToFormat(QImage.Format.Format_RGB888)
            rows = np.frombuffer(image.constBits(), np.uint8).reshape(image.height(), image.bytesPerLine())
            pixels = rows[:, : image.width() * 3].reshape(image.height(), image.width(), 3).astype(int)
            line = pixels[int(box.top() * ratio) : int(box.bottom() * ratio), int(box.left() * ratio) : int(box.right() * ratio)]
            assert {name for name, colour in colours.items() if (np.abs(line - colour).max(axis=2) < 6).any()} == {mutation}, combo.name


def test_the_order(window, combos):
    """First the ones with the fewest bees, and those by their name. Without bars, and the ones of your own hive aren't different."""
    shown = combos.grid.items
    assert [len(combo.bees) for combo in shown] == sorted(len(combo.bees) for combo in shown) and not combos.grid.bars
    for many in (3, 4, 5, 6):
        some = [combo.name.lower().replace("'", "") for combo in shown if len(combo.bees) == many]
        assert some == sorted(some) and some
    for bee in RED_FACTION:
        window._on_row(dict(bee))
    assert window.hive.combos and combos.grid.items == KNOWN


def test_search(combos):
    grid = combos.grid
    found = lambda text: (combos.search.entry.setText(text), names(grid))[1]
    assert found("red faction") == ["Red Faction"]
    assert set(found("music")) > {"Rock Star", "My Mixtape"} and found("MUSIC") == found("music")
    assert "Red Faction" in found("red extract") and "Rock Star" in found("critical chance mutation")
    assert found("requires mutations") == [combo.name for combo in KNOWN if combo.mutation] and len(names(grid)) == 56
    assert found("zzz") == [] and "zzz" in grid.words
    grid.grab()
    assert len(found("")) == 204

