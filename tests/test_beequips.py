"""Collectables > Beequips: what is known about them, and their cards."""
import pytest
from PySide6.QtWidgets import QApplication, QWidget

from bbscalc.beequips import Cards, ink, written
from bbscalc.cards import BeequipCard
from bbscalc.draw import picture
from bbscalc.facts import BEEQUIPS, BEES
from bbscalc.grid import BETWEEN


@pytest.fixture
def beequips(window):
    window.resize(1360, 1000)
    window.tabs.go(1)
    window.collectables.tabs.go(2)
    QApplication.processEvents()
    return window.beequips


def names(grid):
    return [item.name for item in grid.items]


def by_level(names):
    return sorted(names, key=lambda name: (BEEQUIPS[name].level, name))


NON_EVENT = by_level(name for name, one in BEEQUIPS.items() if not one.beesmas)
BEESMAS = by_level(name for name, one in BEEQUIPS.items() if one.beesmas)


# ---------------------------------------------------------- what is known about them


def test_all_beequips_are_complete(app):
    assert len(NON_EVENT) == 22 and len(BEESMAS) == 19
    for name, one in BEEQUIPS.items():
        assert picture("beequips", name) and set(one.bees) <= set(BEES) and all(picture("faces", bee) for bee in one.bees), name
        assert one.level and one.limit and one.color in ("Any", "Red", "Blue"), name
        odds = sum(bonus.odds for bonus in one.bonuses)
        assert odds == pytest.approx(100, abs=0.5), (name, odds)  # one of them gets the wax point
        for bonus in one.bonuses:
            low, high = bonus.chance
            assert 0 <= low <= high <= 100 and bonus.low <= bonus.high and (high or bonus.times), (name, bonus)
            assert bool(bonus.times) == bool(bonus.odds) and (bonus.times or not bonus.caustic), (name, bonus)
            assert bool(bonus.high) == bool(high and bonus.has_amount), (name, bonus)
            assert all(one.bonus(text) is bonus for text in bonus.texts), (name, bonus)


def test_how_a_bonus_is_written():
    """In front of it is what it can be. What only comes from wax starts at one wax point."""
    texts = lambda name: [written(bonus) for bonus in BEEQUIPS[name].bonuses]
    assert texts("Thimble") == ["+20\u201340 Convert Amount", "+1\u20135% Convert Amount", "+1% Convert Rate", "x1.01 Convert Rate"]
    assert texts("Lump Of Coal")[:3] == ["-70 to -80% Energy", "-40 to -50% Movespeed", "+1\u20132% Bomb Pollen"]
    assert texts("Icicles")[-1] == "-1% Monster Respawn Time" and "+10,000\u201315,000 Capacity" in texts("Festive Wreath")
    assert "+Ability: Buzz, Red or Blue Bomb+" in texts("Bang Snap") and "x1.03\u20131.05 Pepper Patch Pollen" in texts("Camphor Lip Balm")
    colours = {written(bonus): ink(bonus)[0] for bonus in BEEQUIPS["Demon Talisman"].bonuses}
    green, yellow, red = [colours[text] for text in ("+50\u201370% Bee Attack", "+7\u201313% Flame Pollen", "x0.5 Blue Pollen")]
    assert len({green, yellow, red}) == 3 and colours["+Ability: Inferno"] == green and colours["-5 Player Movespeed"] == red
    assert BEEQUIPS["Festive Wreath"].bonuses[6].adds == "+1,000\u20135,000"


def test_what_only_comes_from_a_caustic_wax():
    lizard, lei, snap = BEEQUIPS["Bead Lizard"], BEEQUIPS["Lei"], BEEQUIPS["Bang Snap"]
    assert lizard.bonus("+Ability: Token Link").only_caustic and not lizard.bonus("+25% Convert Amount (21+4)").only_caustic
    assert lei.bonus("+Ability: Blue Boost").only_caustic and lei.bonus("+Ability: Red Boost") is lei.bonus("+Ability: Blue Boost")
    assert snap.bonus("+Ability: Red Bomb+").only_caustic and not snap.bonus("+Ability: Red Bomb").only_caustic
    assert not BEEQUIPS["Candy Ring"].bonus("+2% Ability Rate").only_caustic  # you can also have that without any wax
    assert BEEQUIPS["Bandage"].bonus("+1 Attack").only_caustic and not BEEQUIPS["Bandage"].bonus("+2% Attack").only_caustic
    assert lizard.bonus("+5% Something Else") is None


def test_your_own_beequip_shows_it_too(app):
    around = QWidget()
    card = BeequipCard(around)
    card.put({"Beequip": "Whistle", "Modifiers": ["+9% Movespeed", "+Ability: Melody", "[Hive Bonus] +3% Super-Crit Power"]})
    assert [caustic for _, _, caustic in card._bonuses()] == [False, True, True]
    card.changing = True
    assert "+Ability: Haste" in card._to_add() and "+Ability: Melody" not in card._to_add()
    card.put({"Beequip": "Lei", "Modifiers": []})
    assert {"+Ability: Red Boost", "+Ability: Blue Boost"} <= set(card._to_add())
    card.fit(1, 0, 0)
    around.show()
    card.show()
    card.grab()


# ---------------------------------------------------------- the page


def test_all_of_them_have_a_card(window, beequips):
    grid, bar = beequips.grid, beequips.grid.verticalScrollBar()
    assert names(grid) == NON_EVENT + BEESMAS and [group.tag for _, group in grid.bars] == ["Non-event", "Beesmas"]
    for wide, high in ((940, 600), (1360, 1040), (2400, 900)):
        window.resize(wide, high)
        QApplication.processEvents()
        everything = grid.places + [place for place, _ in grid.bars]
        assert not any(a.intersects(b) for i, a in enumerate(everything) for b in everything[:i])
        assert all(place.right() <= grid.viewport().width() for place in everything)
        for one, place in zip(grid.items, grid.places):
            rows = [row for row, _ in Cards._rows(one, place.width())]
            assert len(rows) == len(one.bonuses) and rows[-1].bottom() < place.height(), one.name
            assert not any(a.intersects(b) for a, b in zip(rows, rows[1:])), one.name
        for place in range(0, bar.maximum() + 1, max(1, bar.pageStep())):
            bar.setValue(place)
            window.grab()


def test_your_own_are_on_top(window, beequips):
    grid = beequips.grid
    for row, name in enumerate(("Toy Horn", "Bandage", "Toy Horn", "Nothing Like It", "")):
        window._on_row({"Column": 1, "Row": row + 1, "Bee": "Rage", "Level": 15, "Beequip": name})
    assert names(grid) == ["Bandage", "Toy Horn", *(name for name in NON_EVENT + BEESMAS if name not in ("Bandage", "Toy Horn"))]
    assert [(group.name, group.tag, group.yours) for _, group in grid.bars] == [
        ("Used", "Non-event", True), ("Used", "Beesmas", True), ("Not used", "Non-event", False), ("Not used", "Beesmas", False),
    ]  # fmt: skip
    assert grid.bars[2][0].top() - grid.places[1].bottom() == pytest.approx(BETWEEN, abs=1)
    window.grab()


def test_search(beequips):
    found = lambda text: (beequips.search.entry.setText(text), names(beequips.grid))[1]
    assert found("pinecone") == ["Pinecone"] and "Toy Horn" in found("rage") and "Icicles" in found("blue bomb")
    assert set(found("beesmas red")) >= {"Electric Candle", "Festive Wreath"} and "Thimble" in found("caustic")
    assert found("zzz") == [] and "zzz" in beequips.grid.words
    assert len(found("")) == 41
