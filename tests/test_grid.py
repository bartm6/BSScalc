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
from hivehub.theme import game_font
from hivehub.widgets import Glide

BACK = "#102030"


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
    grid = Grid(Cards(), BACK, choosing=True)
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


def test_everything_is_in_its_place(grid):
    bar = grid.verticalScrollBar()
    for place in (0, 1, 37, 1234, bar.maximum()):
        bar.setValue(place)
        pixels = look(grid.viewport())
        for box in grid.places:
            x, y = round(box.center().x()), round(box.center().y() - grid._shift)
            if 0 <= y < len(pixels):
                assert tuple(pixels[y, x]) == (0, 128, 0) and tuple(pixels[y, round(box.right()) + 2]) == (0x10, 0x20, 0x30)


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
    """It fits on the page, also at the left side, and it goes away again."""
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
    QTest.mouseClick(grid.viewport(), Qt.MouseButton.LeftButton, pos=QPoint(2, 2))
    assert picked == [0, across - 1, None] and (look(grid.viewport()) == before).all()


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
