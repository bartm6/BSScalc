"""The cards in rows: scrolling, the mouse, and how text is drawn on them."""
import time

import numpy as np
import pytest
from PySide6.QtCore import QEvent, QPoint, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QImage, QMouseEvent, QPainterPath, QWheelEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from hivehub.draw import paper, round_pen, write
from hivehub.grid import Grid, Group
from hivehub.theme import INSIDE, game_font
from hivehub.widgets import Glide


class Cards:
    """Plain ones, that remember what was drawn."""

    WIDE, GAP = 60, 6

    def __init__(self):
        self.drawn = []

    height = staticmethod(lambda _, wide: wide)
    size = staticmethod(lambda _, wide: (wide, wide))

    def draw(self, p, item, wide, high, over):
        self.drawn.append((item, over))
        p.fillRect(QRectF(0, 0, wide, high), QColor("red" if over else "green"))


@pytest.fixture
def grid(app):
    grid = Grid(Cards(), choosing=True)
    grid.resize(500, 400)
    grid.put([Group(list(range(200)), "Some"), Group(list(range(200, 300)), "Others")], "")
    grid.show()
    QApplication.processEvents()
    yield grid
    grid.close()


def turn(grid, notches, on=None):
    on = on or grid.viewport()
    middle = QPointF(on.rect().center())
    angle = QPoint(0, round(120 * notches))
    QApplication.sendEvent(
        on, QWheelEvent(middle, on.mapToGlobal(middle), QPoint(), angle, Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase, False)
    )  # fmt: skip


def wait(true, seconds=10):
    end = time.monotonic() + seconds
    while not true():
        assert time.monotonic() < end
        QTest.qWait(1)


def look(widget):
    """The colours of its pixels, as red, green and blue."""
    image = widget.grab().toImage().convertToFormat(QImage.Format.Format_RGB32)
    return np.frombuffer(image.constBits(), np.uint8).reshape(image.height(), image.width(), 4)[:, :, 2::-1].astype(int)


# ---------------------------------------------------------- scrolling


def test_the_mouse_wheel(grid):
    """It goes smoothly, but starts right away. A next notch goes on from where the one before it would end."""
    bar, places = grid.verticalScrollBar(), []
    bar.valueChanged.connect(places.append)
    turn(grid, -1)
    assert len(places) == 1 and 0 < places[0] < Glide.NOTCH, "it moves before the next picture"
    turn(grid, -1)
    wait(lambda: not grid._glide.moving)
    assert places == sorted(places) and len(places) > 4 and bar.value() == 2 * Glide.NOTCH
    turn(grid, 100)
    wait(lambda: not grid._glide.moving)
    assert bar.value() == 0
    turn(grid, -1, on=bar)
    wait(lambda: not grid._glide.moving)
    assert bar.value() == Glide.NOTCH, "also with the mouse on the bar itself"
    turn(grid, -1)
    grid.put([Group(list(range(50)))], "")
    assert not grid._glide.moving and bar.value() == 0


def test_scrolling_draws_no_card_again(grid):
    wait(lambda: not grid._idle.isActive())
    cards, bar = grid.cards, grid.verticalScrollBar()
    assert sorted(cards.drawn) == [(i, "") for i in range(300)], "all of them are ready before you get there"
    for place in range(0, bar.maximum() + 1, 37):
        bar.setValue(place)
        grid.grab()
    assert len(cards.drawn) == 300


def test_it_can_wait_with_that(grid):
    """Because something else has to go smoothly for a moment. What you see is there right away."""
    wait(lambda: not grid._idle.isActive())
    cards = grid.cards
    cards.drawn.clear()
    grid.rest(1)
    grid.put([Group(list(range(300, 600)))], "")
    grid.grab()
    seen = len(cards.drawn)
    for _ in range(5):
        QApplication.processEvents()
    assert 0 < seen == len(cards.drawn) < 100
    wait(lambda: not grid._idle.isActive())
    assert len(cards.drawn) == 300


def test_everything_is_in_its_place(grid):
    bar, behind = grid.verticalScrollBar(), QColor(INSIDE).getRgb()[:3]
    for place in (0, 1, 37, 1234, bar.maximum()):
        bar.setValue(place)
        pixels = look(grid.viewport())
        for box in grid.places:
            x, y = round(box.center().x()), round(box.center().y() - grid._shift)
            if 0 <= y < len(pixels):
                assert tuple(pixels[y, x]) == (0, 128, 0) and tuple(pixels[y, round(box.right()) + 2]) == behind


def test_it_scrolls_to_a_card(grid):
    """Only when you don't see it, and not further than that takes."""
    bar, seen = grid.verticalScrollBar(), lambda number: grid.places[number].translated(0, -bar.value())
    grid.reveal(3)
    assert bar.value() == 0
    grid.reveal(250)
    down = bar.value()
    assert down > 0 and abs(seen(250).bottom() + grid.EDGE - grid.viewport().height()) < 1
    grid.reveal(249)
    assert bar.value() == down
    grid.reveal(9)
    assert abs(seen(9).top() - grid.EDGE) < 1


# ---------------------------------------------------------- the mouse


def test_only_the_card_below_the_mouse_changes(grid):
    wait(lambda: not grid._idle.isActive())
    cards, view = grid.cards, grid.viewport()
    cards.drawn.clear()
    spot = lambda number: (grid.places[number].center() - QPointF(0, grid._shift)).toPoint()
    for number in (3, 4, 3):
        there = QPointF(spot(number))  # not with QTest.mouseMove(), because then the real mouse can get in between
        QApplication.sendEvent(view, QMouseEvent(QEvent.Type.MouseMove, there, view.mapToGlobal(there), Qt.MouseButton.NoButton, Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier))
        pixels = look(view)
        red = {i for i in range(20) if tuple(pixels[spot(i).y(), spot(i).x()]) == (255, 0, 0)}
        assert red == {number} and view.cursor().shape() == Qt.CursorShape.PointingHandCursor
    assert cards.drawn == [(3, "all"), (4, "all")], "and nothing is drawn twice"
    across = sum(box.top() == grid.places[0].top() for box in grid.places)
    grid.verticalScrollBar().setValue(round(grid.places[across].top() - grid.places[0].top()))
    assert grid._over[0] == 3 + across, "the mouse didn't move, but the cards did"
    grid.leaveEvent(None)
    assert grid._over == (-1, "")


def test_the_line_around_the_chosen_card(grid):
    """It fits on the page, also at the left side. A click next to the cards changes nothing."""
    picked = []
    grid.picked.connect(lambda item: (picked.append(item), grid.choose(item)))
    before = look(grid.viewport())
    across = sum(box.top() == grid.places[0].top() for box in grid.places)
    for number in (0, across - 1):
        box = grid.places[number]
        QTest.mouseClick(grid.viewport(), Qt.MouseButton.LeftButton, pos=box.center().toPoint())
        grid.leaveEvent(None)
        pixels = look(grid.viewport())
        rows, columns = np.where((pixels != before).any(axis=2))
        assert columns.min() == round(box.left()) - 2 >= 2 and columns.max() == round(box.right()) + 1 < grid.viewport().width() - 1
        assert rows.min() == round(box.top()) - 2 and rows.max() == round(box.bottom()) + 1
        line = pixels[round(box.center().y())]
        assert line[round(box.left()) + 1].min() > 200 and line[round(box.right()) - 2].min() > 200, "white, on both sides"
    for beside in (QPoint(2, 2), QPoint(round(grid.places[0].right()) + 2, round(grid.places[0].center().y())), QPoint(100, round(grid.bars[0][0].center().y()))):
        QTest.mouseClick(grid.viewport(), Qt.MouseButton.LeftButton, pos=beside)
        grid.leaveEvent(None)
        assert picked == [0, across - 1] and grid.chosen == across - 1 and (look(grid.viewport()) == pixels).all()
    grid.choose(None)
    assert (look(grid.viewport()) == before).all()


class Kinds(Cards):
    """Of two kinds. The ones with a letter don't need a whole column."""

    LEAST = 25
    narrow = staticmethod(lambda item, wide: Kinds.LEAST if isinstance(item, str) else wide)


def test_as_many_next_to_each_other_as_fit(app):
    """At every width of the page. The bars above them are always as wide as all columns together."""
    grid = Grid(Kinds(), choosing=True)
    grid.put([Group(list(range(40)), "Numbers"), Group(list("abcdefghijklmnopqrstuvwxyz"), "Letters")], "")
    gap, across = Cards.GAP, lambda boxes: sum(box.top() == boxes[0].top() for box in boxes)
    for wide in range(100, 1500, 7):
        grid.resize(wide, 400)
        grid._arrange()
        room = wide - grid.verticalScrollBar().sizeHint().width() - 2 * Grid.EDGE
        numbers, letters, bar = grid.places[:40], grid.places[40:], grid.bars[0][0]
        assert across(numbers) == min(40, max(1, (room + gap) // (Cards.WIDE + gap))) and grid.bars[1][0].width() == bar.width() <= room
        assert numbers[0].left() == letters[0].left() == bar.left() == Grid.EDGE and letters[0].width() >= Kinds.LEAST - 1
        assert across(letters) == min(26, (bar.width() + gap) // (Kinds.LEAST + gap)) >= across(numbers)
        for boxes in (numbers, letters):
            row = boxes[: across(boxes)]
            assert all(abs(after.left() - before.right() - gap) <= 1 for before, after in zip(row, row[1:]))
            assert len(row) == len(boxes) or abs(row[-1].right() - bar.right()) <= 1, "they fill the row"


class Buttons(Cards):
    """With two buttons on every card, next to each other."""

    @staticmethod
    def parts(_, wide, high):
        return [("yes", QRectF(0, 0, wide / 2, high)), ("no", QRectF(wide / 2, 0, wide / 2, high))]


def test_a_button_goes_down(app):
    """It does something when you let go of it, and not when the mouse went somewhere else by then."""
    grid, pressed = Grid(Buttons(), choosing=True), []
    grid.resize(500, 400)
    grid.put([Group([1, 2, 3])], "")
    grid.pressed.connect(lambda item, part: pressed.append((item, part)))
    grid.show()
    grid.grab()
    view, (yes, no) = grid.viewport(), [grid.places[1].topLeft() + QPointF(x, 20) for x in (10, grid.wide - 10)]

    def mouse(kind, there, button=Qt.MouseButton.LeftButton):
        QApplication.sendEvent(view, QMouseEvent(kind, there, view.mapToGlobal(there), button, button, Qt.KeyboardModifier.NoModifier))
        grid.grab()
        return grid.cards.drawn[-1]

    move, press, release = QEvent.Type.MouseMove, QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonRelease
    assert mouse(move, yes) == (2, "yes") and mouse(press, yes) == (2, "yes!") and pressed == []
    mouse(release, yes)
    assert pressed == [(2, "yes")] and grid._down is None
    mouse(press, yes)
    assert mouse(move, no) == (2, "no")
    mouse(release, no)
    assert pressed == [(2, "yes")]
    mouse(press, yes, Qt.MouseButton.RightButton)
    mouse(release, yes)
    assert pressed == [(2, "yes")]
    mouse(move, yes)
    mouse(press, yes)
    grid.put([Group([7])], "")  # it's gone while you hold the button
    mouse(release, yes)
    assert pressed == [(2, "yes")]
    grid.close()


# ---------------------------------------------------------- groups


def test_the_names_of_empty_groups_stay(app):
    """And below those it says why there is nothing."""
    grid = Grid(Cards())
    grid.resize(500, 400)
    grid.show()
    grid.put([Group([], "One"), Group([1, 2], "Two"), Group([], "Three"), Group([])], "Nothing")
    tops = [box.top() for box, _ in grid.bars]
    assert [group.name for _, group in grid.bars] == ["One", "Two", "Three"] and tops == sorted(tops) and tops[0] == 0
    assert grid.bars[0][0].bottom() + 8 == tops[1] < grid.places[0].top() and not grid.verticalScrollBar().maximum()  # with nothing in between
    assert grid.places[-1].bottom() + 40 <= tops[2]
    for groups in ([Group([], "One"), Group([], "Two")], []):
        for high in (400, 60):  # it can always be read, if necessary after scrolling
            grid.put([], "")
            grid.resize(500, high)
            grid.put(groups, "")
            bar = grid.verticalScrollBar()
            bar.setValue(bar.maximum())
            before = look(grid.viewport())
            grid.words = "Nothing"
            rows = np.where((look(grid.viewport()) != before).any(axis=(1, 2)))[0]
            assert len(rows) and rows.min() > (grid.bars[-1][0].bottom() - grid._shift if groups else 0) and rows.max() < high - 5
    grid.close()


# ---------------------------------------------------------- text


@pytest.mark.parametrize("ratio", [1.0, 1.5])
@pytest.mark.parametrize("font, spacing", [("title", 0), ("bold", 0), ("text", 0), ("code", 0), ("plain", 5.6)])
def test_letter_by_letter_looks_the_same(app, font, spacing, ratio):
    """As when Qt draws the whole text at once, which takes five times as long."""
    text, size, thick = "+15\u201320% To Wa(1) AV", 22, 3

    def whole(p, x, y):
        fine, letters = 100 / size, game_font(font, 100)
        letters.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
        letters.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, spacing * fine)
        path = QPainterPath()
        path.addText(0, 0, letters, text)
        p.translate(x, y + QFontMetricsF(letters).capHeight() / 2 / fine)
        p.scale(1 / fine, 1 / fine)
        p.strokePath(path, round_pen("#2D503B", thick * fine))
        p.fillPath(path, QColor("#C5FFCA"))

    pictures = []
    for draw in (whole, lambda p, x, y: write(p, text, x, y, size, "#C5FFCA", font, "left", edge="#2D503B", thick=thick, spacing=spacing)):
        drawn, p = paper(420, 40, ratio, QColor("#96A5AD"))
        draw(p, 10, 20)
        p.end()
        image = drawn.toImage().convertToFormat(QImage.Format.Format_RGB32)
        pictures.append(np.frombuffer(image.constBits(), np.uint8).reshape(image.height(), image.width(), 4)[:, :, :3].astype(int))
    apart = np.abs(pictures[0] - pictures[1]).max(axis=2)
    assert (pictures[0] != pictures[0][0, 0]).any(axis=2).sum() > 1500 and apart.max() < 70 and (apart > 30).sum() < 12
