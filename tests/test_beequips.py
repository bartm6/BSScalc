"""Collectables > Beequips: what is known about them, their small pictures and their cards."""
import json
from pathlib import Path

import pytest
from PySide6.QtCore import QPointF, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget

from hivehub import beequips as beequips_file
from hivehub import cards
from hivehub.beequips import WIDTH, Everything, Pictures
from hivehub.cards import BeequipCard, written
from hivehub.draw import paper, picture
from hivehub.facts import BEEQUIPS, BEES, as_possible, changed, known_mutation, stickers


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


def test_a_long_name_fits_below_its_picture(app):
    """There is room for two lines, so its letters are a bit smaller. But never so small that nobody can read them."""
    for wide in (96, 100, 130):
        for name in [*BEEQUIPS, *(one.name for one in stickers())]:
            lines, size = Pictures.lines(name, wide)
            assert len(lines) <= 2 and " ".join(lines) == name and 10.5 < size <= Pictures.LETTERS, (wide, name)
    assert Pictures.lines("Black Crowned Hive Skin", 100)[0] == ["Black Crowned", "Hive Skin"] and Pictures.lines("Moai", 100) == (["Moai"], Pictures.LETTERS)


def test_how_a_bonus_is_written():
    """In front of it is what it can be. What only comes from wax starts at one wax point."""
    texts = lambda name: [bonus.possible for bonus in BEEQUIPS[name].bonuses]
    assert texts("Thimble")[1:3] == ["+1\u20135% Convert Amount", "[Hive Bonus] +1% Convert Rate"] and texts("Thimble")[3] == "[Hive Bonus] x1.01 Convert Rate"
    assert texts("Lump Of Coal")[:3] == ["-70 to -80% Energy", "-40 to -50% Movespeed", "+1\u20132% Bomb Pollen"]
    assert texts("Icicles")[-1] == "[Hive Bonus] -1% Monster Respawn Time" and "[Hive Bonus] +10,000\u201315,000 Capacity" in texts("Festive Wreath")
    assert "+Ability: Buzz, Red or Blue Bomb+" in texts("Bang Snap") and "[Hive Bonus] x1.03\u20131.05 Pepper Patch Pollen" in texts("Camphor Lip Balm")
    colours = {bonus.possible.removeprefix("[Hive Bonus] "): written(bonus.possible)[0] for bonus in BEEQUIPS["Demon Talisman"].bonuses}
    green, yellow, red = [colours[text] for text in ("+50\u201370% Bee Attack", "+7\u201313% Flame Pollen", "x0.5 Blue Pollen")]
    assert len({green, yellow, red}) == 3 and colours["+Ability: Inferno"] == green and colours["-5 Player Movespeed"] == red
    assert BEEQUIPS["Festive Wreath"].bonuses[6].adds == "+1,000\u20135,000"


def test_what_the_game_calls_it_for_one_bee():
    """That can be shorter than in the list."""
    for name, said, real in (("Toy Drum", "+4% Attack", "+4% Bee Attack"), ("Elf Cap", "+13% Convert At Hive", "+13% Convert Rate At Hive")):
        assert BEEQUIPS[name].bonus(said) is BEEQUIPS[name].bonus(real) is not None
    assert BEEQUIPS["Elf Cap"].bonus("+13% Convert At Hive") is not BEEQUIPS["Elf Cap"].bonus("[Hive Bonus] +1% Convert Rate At Hive")


def test_what_only_comes_from_a_caustic_wax():
    lizard, lei, snap = BEEQUIPS["Bead Lizard"], BEEQUIPS["Lei"], BEEQUIPS["Bang Snap"]
    assert lizard.bonus("+Ability: Token Link").only_caustic and not lizard.bonus("+25% Convert Amount (21+4)").only_caustic
    assert lei.bonus("+Ability: Blue Boost").only_caustic and lei.bonus("+Ability: Red Boost") is lei.bonus("+Ability: Blue Boost")
    assert snap.bonus("+Ability: Red Bomb+").only_caustic and not snap.bonus("+Ability: Red Bomb").only_caustic
    assert not BEEQUIPS["Candy Ring"].bonus("+2% Ability Rate").only_caustic  # you can also have that without any wax
    assert BEEQUIPS["Bandage"].bonus("+1 Attack").only_caustic and not BEEQUIPS["Bandage"].bonus("+2% Attack").only_caustic
    assert lizard.bonus("+5% Something Else") is None


def test_the_limits():
    """No more than the best roll with all the wax that can go to it, and no less than the worst roll."""
    limits = lambda name, text: BEEQUIPS[name].bonus(text).limits
    assert limits("Elf Cap", "+38 Convert Amount") == (25, 110) and limits("Elf Cap", "[Hive Bonus] +2% Convert Rate At Hive") == (1, 13)
    assert limits("Beesmas Top", "-20% Energy") == limits("Beesmas Top", "+5% Energy") == (-25, 135), "wax makes it better"
    assert limits("Icicles", "[Hive Bonus] -1% Monster Respawn Time") == (-5, -1)
    assert limits("Bandage", "[Hive Bonus] x1.01 Bee Attack") == (1.01, 1.01) and limits("Pink Eraser", "-90% Mark Duration") == (-90, -90)
    for name, one in BEEQUIPS.items():
        for bonus in one.bonuses:
            low, high = bonus.limits
            assert low <= high and changed(bonus.texts[0], bonus) == bonus.texts[0], (name, bonus)
            if bonus.has_amount and low < high:
                assert low <= bonus.typical <= high and one.bonus(bonus.text(low)) is one.bonus(bonus.text(high)) is bonus, (name, bonus)


def test_another_amount():
    """With the buttons, or a number that you type. It stops at the limits."""
    cap, top, talisman = BEEQUIPS["Elf Cap"], BEEQUIPS["Beesmas Top"], BEEQUIPS["Demon Talisman"]
    rate, energy, slow = cap.bonuses[2], top.bonuses[2], talisman.bonuses[5]
    assert changed("[Hive Bonus] +118% Convert Rate At Hive", rate) == "[Hive Bonus] +13% Convert Rate At Hive"
    assert changed("[Hive Bonus] +12% Convert Rate At Hive", rate, 5) == "[Hive Bonus] +13% Convert Rate At Hive"
    assert changed("[Hive Bonus] +1% Convert Rate At Hive", rate, -1) == "[Hive Bonus] +1% Convert Rate At Hive"
    typed = lambda text: changed("[Hive Bonus] +2% Convert Rate At Hive", rate, typed=text)
    assert [typed(text)[14:16] for text in ("7", "+7%", "99", "[Hive Bonus] +4% Convert Rate At Hive", "", "no number")] == ["7%", "7%", "13", "4%", "2%", "2%"]
    assert changed("-1% Energy", energy, 2) == "+1% Energy" and changed("-20% Energy", energy, typed="24") == "-24% Energy"
    assert changed("-35% Movespeed", slow, typed="38") == "-38% Movespeed" and changed("-35% Movespeed", slow, 50) == "-30% Movespeed"
    assert changed("+29% Convert Amount (28+1)", BEEQUIPS["Pinecone"].bonuses[0], 1) == "+30% Convert Amount"
    assert changed("[Hive Bonus] +50,000 Capacity", BEEQUIPS["Autumn Sunhat"].bonuses[4], 1) == "[Hive Bonus] +51,000 Capacity"
    assert changed("+Ability: Buzz Bomb", BEEQUIPS["Bang Snap"].bonuses[2], -1) == "+Ability: Blue Bomb"
    assert changed("+5% Something New", None, 1) == "+6% Something New" and changed("x1.02 Something New", None, -1) == "x1.01 Something New"
    for text, level, most in (("+2 Attack", 15, "+2 Attack"), ("+19% Attack", 20, "+20% Attack"), ("+20% Attack", 21, "+22% Attack")):
        assert changed(changed(text, known_mutation(text, level), 1), known_mutation(text, level), 1) == most


def test_what_a_beequip_always_has():
    cap = BEEQUIPS["Elf Cap"]
    assert cap.complete([]) == ["+38 Convert Amount", "+15% Convert Rate At Hive", "[Hive Bonus] +2% Convert Rate At Hive"]
    old = {"Beequip": "Elf Cap", "Modifiers": ["[Hive Bonus] +118% Convert Rate At Hive", "[Hive Bonus] +3% Honey At Hive", "+68 Convert Amount"]}
    assert as_possible(old)["Modifiers"] == [
        "+68 Convert Amount", "+15% Convert Rate At Hive", "[Hive Bonus] +13% Convert Rate At Hive", "[Hive Bonus] +3% Honey At Hive",
    ]  # fmt: skip
    assert as_possible(old | {"Waxes": 0}) == old | {"Waxes": 0}, "that one was read in the game"


def test_a_beequip_that_you_change(app):
    around = QWidget()
    card = BeequipCard(around)
    card.put({"Beequip": "Whistle", "Modifiers": ["+9% Movespeed", "+Ability: Melody", "[Hive Bonus] +3% Super-Crit Power"]})
    rows = card._bonuses()
    assert [row.known.only_caustic for row in rows] == [False, True, True] and not any(row.buttons for row in rows) and not card._to_add()
    card.changing = True
    assert [row.buttons for row in card._bonuses()] == ["-+", "x", "x-+"], "what it always has can't be removed"
    assert [row.text for _, row in card._to_add()] == [
        "+15\u201325% Critical Power", "-45 to -55% Energy", "+Ability: Haste", "[Hive Bonus] x1.01 Player Movespeed", "[Hive Bonus] +1% Bee Movespeed",
    ]  # fmt: skip
    around.resize(700, 900)
    around.show()
    for name, one in BEEQUIPS.items():
        for bonuses in ([], one.complete([]), [bonus.texts[-1] for bonus in one.bonuses]):
            card.put({"Beequip": name, "Modifiers": bonuses})
            card.fit(0.5, 0, 0)
            card.show()
            card.grab()
            assert len(card._to_add()) + len(bonuses) == len(one.bonuses), name


# ---------------------------------------------------------- the page


def test_all_of_them_are_there(window, beequips):
    """First the ones that you can always get and then those of Beesmas, both from the lowest level to the highest one."""
    grid, bar = beequips.grid, beequips.grid.verticalScrollBar()
    assert names(grid) == NON_EVENT + BEESMAS and [group.name for _, group in grid.bars] == ["Non-event", "Beesmas"]
    window.resize(1360, 1040)
    QApplication.processEvents()
    assert not bar.maximum(), "without scrolling, in the window that you start with"
    for wide, high in ((940, 600), (1360, 1040), (2400, 900)):
        window.resize(wide, high)
        QApplication.processEvents()
        everything = grid.places + [place for place, _ in grid.bars]
        assert not any(a.intersects(b) for i, a in enumerate(everything) for b in everything[:i])
        assert all(place.right() <= grid.viewport().width() for place in everything)
        assert len({(place.width(), place.height()) for place in grid.places}) == 1, "they are all equally big"
        for place in range(0, bar.maximum() + 1, max(1, bar.pageStep())):
            bar.setValue(place)
            window.grab()


def test_only_a_name_below_the_pictures(beequips, monkeypatch):
    """A number there looks like how many you have."""
    written = []
    monkeypatch.setattr(beequips_file, "write", lambda p, text, *_, **__: written.append(text))
    for number in range(len(beequips.grid.items)):
        beequips.grid._drawn.clear()
        beequips.grid._card(number)
    assert " ".join(written) == " ".join(names(beequips.grid))


def click(page, name):
    grid = page.grid
    place = grid.places[names(grid).index(name)]
    grid.verticalScrollBar().setValue(round((place.top() - 50) * grid._ratio))
    QTest.mouseClick(grid.viewport(), Qt.MouseButton.LeftButton, pos=(place.center() - QPointF(0, grid._shift)).toPoint())
    QApplication.processEvents()


def test_a_click_shows_its_card(window, beequips):
    card, shelf = beequips.card, beequips.shelf
    assert not card.isVisible()
    for name in ("Bandage", "Demon Talisman", "Festive Wreath", "Lump Of Coal"):
        click(beequips, name)
        assert card.isVisible() and card.values["Beequip"].name == name == beequips.grid.chosen.name and card.x() > beequips.grid.geometry().right()
    card.grab()
    QTest.mouseClick(card, Qt.MouseButton.LeftButton, pos=dict(card._spots)["close"].boundingRect().center().toPoint())
    assert not card.isVisible() and beequips.grid.chosen is None
    click(beequips, "Kazoo")
    window.setFocus()
    QTest.keyClick(window, Qt.Key.Key_Escape)
    assert not card.isVisible()
    for size in ((940, 600), (1360, 1040), (2400, 900)):
        window.resize(*size)
        QApplication.processEvents()
        for one in beequips.grid.items:
            beequips.open(one)
            rows = [row.box for row in Everything._rows(one)]
            assert len(rows) == len(one.bonuses) and not any(a.intersects(b) for a, b in zip(rows, rows[1:])), one.name
            assert card.room()[0] == WIDTH and 25 < card.room()[1] - rows[-1].bottom() < 40, f"{one.name} ends right below its last bonus"
            assert shelf.rect().contains(card.geometry()), one.name


def test_your_own_are_not_shown_in_another_way(window, beequips):
    before = names(beequips.grid)
    for row, name in enumerate(("Toy Horn", "Bandage")):
        window._on_row({"Column": 1, "Row": row + 1, "Bee": "Rage", "Level": 15, "Beequip": name})
    assert names(beequips.grid) == before


def test_only_a_caustic_wax_has_an_icon(app, monkeypatch):
    """Because that is the only one that can add something."""
    card, seen = Everything(None), []
    monkeypatch.setattr(cards, "picture", lambda kind, name: seen.append(name) if kind == "rewards" else picture(kind, name))
    for one in BEEQUIPS.values():
        card.put({"Beequip": one})
        _, p = paper(*card.room(), 1)
        card.draw(p)
        p.end()
        assert seen == ["Caustic Wax"] * sum(bonus.only_caustic for bonus in one.bonuses), one.name
        seen.clear()
    assert {one.name for one in BEEQUIPS.values() if not any(bonus.only_caustic for bonus in one.bonuses)} > {"Pinecone", "Paper Angel"}


def test_search(beequips):
    found = lambda text: (beequips.search.entry.setText(text), names(beequips.grid))[1]
    assert found("pinecone") == ["Pinecone"] and "Toy Horn" in found("rage") and "Icicles" in found("blue bomb")
    assert set(found("beesmas red")) >= {"Electric Candle", "Festive Wreath"} and len(found("non-event")) == 22
    assert "Thimble" in found("caustic") and "Pinecone" not in found("caustic")
    assert found("zzz") == [] and "zzz" in beequips.grid.words
    assert len(found("")) == 41


def test_what_a_beequip_needs_to_have():
    """The Market on Cloudflare has to say the same, so that has a test with this file too."""
    for name, wish, about, good in json.loads(Path(__file__).with_name("needs.json").read_text(encoding="utf-8")):
        assert BEEQUIPS[name].meets(wish or {}, about) == good, (name, wish, about)


def test_what_every_one_of_them_has():
    """So of one that you want you only say how much of that. And what is no more than that, doesn't have to be said."""
    for one in BEEQUIPS.values():
        every = one.at_least([])
        assert [one.bonus(text) for text in every] == [bonus for bonus in one.bonuses if bonus.always] and one.extra(every) == []
        assert one.meets({"Modifiers": one.extra(every)}, {"Potential": "0/5", "Modifiers": []})
    kazoo, needs = BEEQUIPS["Kazoo"], ["-50% Energy", "[Hive Bonus] +2% Critical Power"]
    assert kazoo.at_least(needs) == ["+20% Convert Amount", "+20% Critical Power", needs[0], "+Ability: Melody", needs[1]]
    assert kazoo.extra(kazoo.at_least(needs)) == needs

    snap, texts = BEEQUIPS["Bang Snap"], []  # with one of three abilities, and first that can be any of them
    row = snap.at_least([])
    for _ in range(5):
        texts.append(row[2].removeprefix("+Ability: "))
        row = snap.changed(row, "+bonus:2", least=True)
    assert texts == ["Buzz, Red or Blue Bomb", "Buzz Bomb", "Red Bomb", "Blue Bomb", "Buzz, Red or Blue Bomb"]
    assert snap.changed(snap.at_least([]), "-bonus:2", least=True)[2] == "+Ability: Blue Bomb" and snap.extra(row) == ["+Ability: Buzz Bomb"]
