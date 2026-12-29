"""What is known about the bees, and the card of a bee."""
import time
from pathlib import Path

import pytest
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QColor, QFontInfo, QPixmap, QRawFont, QRegion, QWheelEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget

from hivehub import cards, theme
from hivehub.cards import KINDS, BeeCard
from hivehub.draw import picture
from hivehub.facts import BEES, kinds_of_bees
from hivehub.widgets import Glide, wide_of


@pytest.fixture
def card(app):
    around = QWidget()
    around.resize(1100, 1500)
    card = BeeCard(around)
    around.show()
    yield card
    around.close()


def test_all_bees_are_complete(app):
    known = kinds_of_bees()
    assert set(known) == set(BEES) and len(known) == 46
    for bee, one in known.items():
        assert one.bonus[0] in "+-x" and picture("models", bee) and picture("models", f"Gifted {bee}"), bee
        assert set(BEES[bee].split()) <= set(KINDS), bee
        for name, text in one.abilities:
            assert name.split(": ")[0] in ("Passive", "Gifted Ability", name) and text[-1] in ".!", (bee, name)
            assert text.count("*") % 2 == 0 and "  " not in text, (bee, name)
    assert not known["Basic"].abilities and not known["Brave"].abilities
    assert [name for name, _ in known["Tadpole"].abilities] == ["Blue Boost", "Summon Frog", "Gifted Ability: Baby Love", "Passive: Gathering Bubbles+"]
    assert known["Tadpole"].abilities[2][1] == known["Baby"].abilities[0][1] and known["Rage"].bonus == "+10% Bee Attack"


def test_the_fonts(app):
    """They all come with the program, so that it looks the same on every computer."""
    for kind, family in theme.GAME.items():
        assert QFontInfo(theme.game_font(kind, 20)).family().startswith(family)
    font = QRawFont(str(Path(theme.__file__).parent / "fonts" / "BeeSans.ttf"), 20)
    letters = sorted({letter for one in kinds_of_bees().values() for name, text in one.abilities for letter in name + text} - {"\n"})
    assert "\u263a" in letters and not [letter for letter in letters if font.glyphIndexesForString(letter) in ([], [0])]
    assert font.glyphIndexesForString("\u4e2d") == [0], "that one isn't in it"


@pytest.mark.parametrize("wide", [443, 429])
def test_everything_fits_on_the_card(app, wide):
    for bee, one in kinds_of_bees().items():
        abilities = cards._abilities(bee, wide)
        assert [name for name, _, _ in abilities.boxes] == ([name for name, _ in one.abilities] or [""])
        for (_, lines, _), (_, text) in zip(abilities.boxes, one.abilities):
            assert " ".join(" ".join(lines).split()) == " ".join(text.split())
            assert all(wide_of(line.replace("*", ""), 20, "text") <= wide for line in lines), bee
        drawn = cards._draw_abilities(bee, wide, 0.5, 1.0)
        assert (drawn.width(), drawn.height()) == (round(wide * 0.5), round(abilities.high * 0.5))


def test_the_abilities_scroll_when_they_dont_fit(card):
    bar = card._bar
    for bee in BEES:
        card.put({"Bee": bee, "Level": 15, "Type": BEES[bee], "Bond": "1M / 5M"})
        for most in (cards.math.inf, 700, 300):
            card.fit(0.6, 0, 0, most)
            card.show()
            card.grab()
            whole, view = cards._abilities(bee, 443).high, card._list()[0]
            assert card.room(most)[1] <= max(most, card.LIST + card.LEAST + 60)
            assert bar.isVisible() == (whole > view.height()) and (bar.maximum() > 0) == bar.isVisible(), (bee, most)
            assert not bar.isVisible() or most < 1000
    card.put({"Bee": "Digital", "Level": 15, "Type": "Event"})
    card.fit(0.6, 0, 0, 700)
    middle = QPointF(card.rect().center())
    for turn, there in ((-120, Glide.NOTCH), (-1200, bar.maximum()), (2400, 0)):
        QApplication.sendEvent(
            card, QWheelEvent(middle, card.mapToGlobal(middle), QPoint(), QPoint(0, turn), Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase, False)
        )  # fmt: skip
        end = time.monotonic() + 10
        while card._glide.moving:
            assert time.monotonic() < end
            QTest.qWait(10)
        assert bar.value() == there
    for there in (0, 33, bar.maximum()):  # while it scrolls only the abilities are drawn again, and that gives the same picture
        bar.setValue(there)
        QApplication.processEvents()
        some, whole = QPixmap(card.size()), QPixmap(card.size())
        for drawn, part in ((some, card._where), (whole, None)):
            drawn.fill(QColor("white"))
            card.render(drawn, card._where.topLeft() if part else QPoint(), QRegion(part) if part else QRegion())
        assert some.copy(card._where).toImage() == whole.copy(card._where).toImage()
    bar.setValue(40)
    card.put(card.values | {"Level": 16})
    assert bar.value() == 40, "another level doesn't move it"
    card.put({"Bee": "Precise", "Level": 15, "Type": "Red Mythic"})
    assert bar.value() == 0, "another bee starts at the top"
    card.changing = True
    card.fit(0.6, 0, 0, 700)
    assert not bar.isVisible()


def test_a_bee_that_is_new_in_the_game(card):
    """The macro can read a name that isn't in the list yet."""
    card.put({"Bee": "Something", "Level": 3, "Bond": "5 / 10"})
    for changing in (False, True):
        card.changing = changing
        card.fit(0.6, 0, 0)
        card.show()
        card.grab()
