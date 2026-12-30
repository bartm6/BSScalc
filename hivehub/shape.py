"""The shape of the window: it always is as wide as it has to be for its height.

Windows tells a window with messages what you do with its edges, and then the window can change that. So while you drag an edge or a
corner, the rest follows right away. The button to maximise makes the window as big as the screen has room for, in the same shape.
Windows can also give it another shape itself, like when you move it against the side of the screen. Then it takes the biggest size
that fits in there.
"""
from __future__ import annotations

import ctypes
from ctypes import wintypes

from PySide6.QtCore import QEvent, QObject, QRect, QTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QWidget

SHAPE = 1360 / 1040  # how wide it is for a height of 1, without the title bar
LEAST = 640  # the lowest that it can be

_SIZING, _COMMAND, _MAXIMISE = 0x0214, 0x0112, 0xF030  # you drag an edge, and you clicked something in the title bar
_LEFT, _RIGHT, _TOP, _TOP_LEFT, _TOP_RIGHT, _BOTTOM, _BOTTOM_LEFT, _BOTTOM_RIGHT = range(1, 9)  # what you can drag


def biggest(wide: float, high: float) -> tuple[int, int]:
    """The biggest size in this shape that fits in there."""
    high = min(high, wide / SHAPE)
    return round(high * SHAPE), round(high)


def dragged(edge: int, wide: float, high: float, least: float, most: float) -> tuple[int, int]:
    """The size of the window when you drag this edge or corner, and it would become this wide and high. With `least` and `most` as
    the lowest and the highest that it can be."""
    if edge in (_LEFT, _RIGHT):
        high = wide / SHAPE
    elif edge not in (_TOP, _BOTTOM):
        high = max(high, wide / SHAPE)
    high = max(least, min(most, high))
    return round(high * SHAPE), round(high)


class Shape(QObject):
    """Keeps a window in that shape."""

    OFF = 3  # so many pixels it can be off, because of rounding

    def __init__(self, window: QWidget) -> None:
        super().__init__(window)
        self._window = window
        self._before: QRect | None = None  # where it was before you maximised it
        self._soon = QTimer(self, interval=0, singleShot=True)
        self._soon.timeout.connect(self.correct)
        window.installEventFilter(self)

    def _around(self) -> tuple[int, int, int, int]:
        """How much the title bar and the edges add at the left, the top, the right and the bottom."""
        inner, outer = self._window.geometry(), self._window.frameGeometry()
        return inner.left() - outer.left(), inner.top() - outer.top(), outer.right() - inner.right(), outer.bottom() - inner.bottom()

    def _most(self) -> QRect:
        """As big as it can be on its screen, in the middle of that."""
        there = QGuiApplication.screenAt(self._window.frameGeometry().center()) or QGuiApplication.primaryScreen()
        screen, (left, top, right, bottom) = there.availableGeometry(), self._around()
        wide, high = biggest(screen.width() - left - right, screen.height() - top - bottom)
        x = screen.left() + left + (screen.width() - left - right - wide) // 2
        return QRect(x, screen.top() + top + (screen.height() - top - bottom - high) // 2, wide, high)

    # ---------------------------------------------------------- what Windows says

    def hears(self, message) -> bool:
        """A message of Windows to the window. Gives whether that is done now, so that Windows doesn't do anything with it."""
        about = wintypes.MSG.from_address(int(message))
        if about.message == _SIZING:
            self._drag(wintypes.HWND(about.hWnd), about.wParam, wintypes.RECT.from_address(about.lParam))
            return True
        if about.message == _COMMAND and about.wParam & 0xFFF0 == _MAXIMISE:
            self.maximise()
            return True
        return False

    def _drag(self, window, edge: int, box) -> None:
        """Puts the right size in `box`: the whole window, in the pixels of the screen. The side across from the one that you drag
        stays where it is."""
        whole, inside, ratio = wintypes.RECT(), wintypes.RECT(), self._window.devicePixelRatioF()
        ctypes.windll.user32.GetWindowRect(window, ctypes.byref(whole))
        ctypes.windll.user32.GetClientRect(window, ctypes.byref(inside))
        sides, ends = whole.right - whole.left - inside.right, whole.bottom - whole.top - inside.bottom  # the title bar and the edges
        least, most = self._window.minimumHeight() * ratio, self._most().height() * ratio
        wide, high = dragged(edge, box.right - box.left - sides, box.bottom - box.top - ends, least, most)
        if edge in (_LEFT, _TOP_LEFT, _BOTTOM_LEFT):
            box.left = box.right - wide - sides
        else:
            box.right = box.left + wide + sides
        if edge in (_TOP, _TOP_LEFT, _TOP_RIGHT):
            box.top = box.bottom - high - ends
        else:
            box.bottom = box.top + high + ends

    # ---------------------------------------------------------- as big as it can be

    def maximise(self) -> None:
        """Or back to how it was, when it's that big already."""
        window, most = self._window, self._most()
        if window.isMinimized():
            window.showNormal()
        if self._before and abs(window.height() - most.height()) <= self.OFF:
            window.setGeometry(self._before)
            self._before = None
        else:
            self._before = window.geometry()
            window.setGeometry(most)

    # ---------------------------------------------------------- when Windows gives it another shape

    def eventFilter(self, _, event) -> bool:
        if event.type() in (QEvent.Type.Resize, QEvent.Type.WindowStateChange):
            self._soon.start()
        return False

    def correct(self) -> None:
        """Back in its shape, inside of where it is now."""
        window = self._window
        if window.isMinimized() or not window.isVisible():
            return
        if window.isMaximized() or window.isFullScreen():
            window.showNormal()
            window.setGeometry(self._most())
            return
        wide, high = biggest(window.width(), window.height())
        if max(window.width() - wide, window.height() - high) > self.OFF:
            window.resize(wide, high)
