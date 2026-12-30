"""The window always keeps its shape."""
import ctypes
import sys
from ctypes import wintypes

import pytest
from PySide6.QtCore import QRect
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget

from hivehub.shape import LEAST, SHAPE, Shape, biggest, dragged

LEFT, RIGHT, TOP, TOP_LEFT, TOP_RIGHT, BOTTOM, BOTTOM_LEFT, BOTTOM_RIGHT = range(1, 9)


def in_shape(wide, high):
    return abs(wide - high * SHAPE) <= 1


@pytest.mark.parametrize("room", [(1360, 1040), (3000, 900), (900, 3000), (1, 1)])
def test_the_biggest_that_fits(room):
    wide, high = biggest(*room)
    assert in_shape(wide, high) and wide <= room[0] and high <= room[1] and (wide == room[0] or high == room[1])


def test_dragging():
    """The other side follows. With a corner it's as big as the furthest of the two."""
    for edge, wide, high, wanted in (
        (RIGHT, 1500, 1040, 1500 / SHAPE), (LEFT, 1200, 1040, 1200 / SHAPE), (BOTTOM, 1360, 900, 900), (TOP, 1360, 1100, 1100),
        (BOTTOM_RIGHT, 1500, 1050, 1500 / SHAPE), (TOP_LEFT, 1300, 1200, 1200), (TOP_RIGHT, 1000, 700, 1000 / SHAPE), (BOTTOM_LEFT, 900, 800, 800),
        (RIGHT, 100, 1040, LEAST), (BOTTOM, 1360, 5000, 1300), (BOTTOM_RIGHT, 5000, 700, 1300),
    ):  # fmt: skip
        size = dragged(edge, wide, high, LEAST, 1300)
        assert in_shape(*size) and size[1] == round(wanted), (edge, wide, high)


@pytest.fixture
def shape(app):
    window = QWidget()
    window.setGeometry(40, 60, 510, 390)
    shape = Shape(window)
    window.show()
    QApplication.processEvents()
    yield shape
    window.close()


def test_maximise_and_back(shape):
    window, screen = shape._window, shape._window.screen().availableGeometry()
    before = window.geometry()
    shape.maximise()
    QTest.qWait(50)
    outer = window.frameGeometry()
    assert in_shape(window.width(), window.height()) and screen.contains(outer) and not window.isMaximized()
    assert outer.height() >= screen.height() - 2 or outer.width() >= screen.width() - 2
    shape.maximise()
    QTest.qWait(50)
    assert window.geometry() == before


def test_another_shape(shape):
    """Windows gives it one when you move it against the side of the screen, and when you really maximise it."""
    window = shape._window
    for size in ((1400, 700), (900, 1100)):
        window.resize(*size)
        QTest.qWait(50)
        assert (window.width(), window.height()) == biggest(*size)
    window.showMaximized()
    QTest.qWait(200)
    assert not window.isMaximized() and in_shape(window.width(), window.height())



@pytest.mark.skipif(sys.platform != "win32", reason="Windows does this")
def test_what_windows_asks(window):
    """The real messages. The side across from the one that you drag stays where it is."""
    window.shape = Shape(window)
    user32, number = ctypes.WinDLL("user32"), wintypes.HWND(int(window.winId()))
    user32.SendMessageW.argtypes, user32.SendMessageW.restype = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM], ctypes.c_ssize_t
    window.resize(1020, 780)
    QTest.qWait(100)
    whole, inside = wintypes.RECT(), wintypes.RECT()
    user32.GetWindowRect(number, ctypes.byref(whole))
    user32.GetClientRect(number, ctypes.byref(inside))
    sides, ends = whole.right - whole.left - inside.right, whole.bottom - whole.top - inside.bottom
    for edge, far in ((LEFT, (-90, 0)), (RIGHT, (90, 0)), (TOP, (0, -60)), (BOTTOM, (0, 60)), (TOP_LEFT, (-40, -90)), (BOTTOM_RIGHT, (70, 10)), (TOP_RIGHT, (30, -10)), (BOTTOM_LEFT, (-10, 50))):
        box = wintypes.RECT(whole.left + min(0, far[0]), whole.top + min(0, far[1]), whole.right + max(0, far[0]), whole.bottom + max(0, far[1]))
        assert user32.SendMessageW(number, 0x0214, edge, ctypes.addressof(box)) == 1
        assert in_shape(box.right - box.left - sides, box.bottom - box.top - ends), edge
        assert box.right == whole.right if edge in (LEFT, TOP_LEFT, BOTTOM_LEFT) else box.left == whole.left
        assert box.bottom == whole.bottom if edge in (TOP, TOP_LEFT, TOP_RIGHT) else box.top == whole.top
        assert box.right - box.left > whole.right - whole.left
    before = QRect(window.geometry())
    for high in (window.shape._most().height(), before.height()):  # the button to maximise, and again
        user32.SendMessageW(number, 0x0112, 0xF030, 0)
        QTest.qWait(150)
        assert not window.isMaximized() and abs(window.height() - high) <= 1 and in_shape(window.width(), window.height())
    assert window.geometry() == before
