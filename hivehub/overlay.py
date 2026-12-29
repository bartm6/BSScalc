"""What you see on top of the game while the macro runs: not to touch anything, what it is doing and how far it is.

Clicks go through it, and screenshots leave it out. So the game and the macro don't notice it.
"""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QWidget

from .cards import fill_box, framed
from .draw import lines_of, write

EDGE, YELLOW, INK, RED, GREEN = "#4A3A12", "#FFE85D", "#1B2A35", "#C62F24", "#2E8B47"
WARNING = "PLEASE DON'T TOUCH THE MOUSE OR KEYBOARD WHILE RUNNING"
FIRST = 2.4  # seconds that the big warning stays


class Overlay(QWidget):
    """Big in the middle at first, and then a smaller one at the right side of the game."""

    moved = Signal()  # it just went from the middle to the side

    def __init__(self, game) -> None:
        super().__init__(
            None,
            Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool
            | Qt.WindowType.WindowTransparentForInput | Qt.WindowType.WindowDoesNotAcceptFocus | Qt.WindowType.NoDropShadowWindowHint,
        )  # fmt: skip
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self._game = game
        self.seen_by_macro = False  # whether it shows up on the pictures that the macro takes
        self._look = self._title = self._detail = ""
        self._part, self._count = 0.0, ""  # how full the bar is, and the words in it
        self._later = QTimer(self, singleShot=True)
        self._later.timeout.connect(self._next)

    # ---------------------------------------------------------- where it is

    def _place(self, look: str) -> bool:
        """Put it on the game. Gives False when there is no room for it."""
        _, _, width, height = self._game.area()
        s = self._game.scale()
        if look == "warning":
            wide, high = min(width * 0.62, 900 * s), min(height * 0.4, 330 * s)
            left, top = (width - wide) / 2, (height - high) / 2
        else:
            # The macro looks at the hive and at the texts next to it. Right of those is room for the overlay.
            free = width / 2 - 533 * height / 2160 - 440 * s
            wide = min(430 * s, (free if self.seen_by_macro else max(free, 330 * s)) - 24 * s)
            high = wide * 0.68
            if wide < 190 * s:
                return False
            left, top = width - wide - 14 * s, height * 0.5 - high / 2
        self.seen_by_macro = not self._game.cover(int(self.winId()), round(left), round(top), round(wide), round(high)) or self.seen_by_macro
        return True

    def _change(self, look: str) -> None:
        self._look = look
        if look and self._place(look):
            self.show()
            self._place(look)  # Windows only accepts everything once it shows
            self.update()
        else:
            self.hide()

    # ---------------------------------------------------------- what it says

    def begin(self) -> None:
        self.seen_by_macro = False
        self.step("Starting", "", None)
        self._change("warning")
        self._later.start(round(FIRST * 1000))

    def _next(self) -> None:
        if self._look == "warning":
            self._change("working")
            self.moved.emit()
        else:
            self._change("")

    def step(self, title: str, detail: str, part: float | None) -> None:
        """With a part (0 to 1) the detail is in the bar, such as 14 / 50."""
        self._title = title
        if part is None:
            self._detail, self._part, self._count = detail, 0.0, ""
        else:
            self._detail, self._part, self._count = "Hive slots checked", part, detail
        self.update()

    def pause(self) -> None:
        self._later.stop()
        self._change("paused")

    def resume(self) -> None:
        self._change("working")

    def free(self) -> None:
        """You can use the mouse again."""
        self._change("done")
        self._later.start(3500)

    def end(self) -> None:
        if self._look != "done":  # that one goes away by itself
            self._later.stop()
            self._change("")

    # ---------------------------------------------------------- drawing

    def paintEvent(self, _) -> None:
        p = QPainter(self)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
        p.fillRect(self.rect(), Qt.GlobalColor.transparent)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        if self._look == "warning":
            p.scale(self.width() / 900, self.width() / 900)
            self._draw_warning(p, self.height() * 900 / self.width())
        elif self._look:
            p.scale(self.width() / 430, self.width() / 430)
            self._draw_working(p, self.height() * 430 / self.width())

    def _draw_warning(self, p: QPainter, high: float) -> None:
        framed(p, QRectF(0, 0, 900, high), EDGE, YELLOW, 7)
        self._draw_hands_off(p, QPointF(132, high / 2 - 16), 1.0)
        lines = lines_of(WARNING, 58, 600, "title")
        y = high / 2 - 18 - (len(lines) - 1) * 31
        for line in lines:
            write(p, line, 252, y, 58, INK, side="left", room=625)
            y += 62
        fill_box(p, QRectF(7, high - 51, 886, 44), EDGE)
        write(p, "Starting soon. Press F3 to stop", 450, high - 29, 25, "white", room=860)

    def _draw_working(self, p: QPainter, high: float) -> None:
        head = {"paused": "PAUSED", "done": "DONE"}.get(self._look, "DON'T TOUCH THE MOUSE OR KEYBOARD")
        framed(p, QRectF(0, 0, 430, high), EDGE, YELLOW, 5)
        fill_box(p, QRectF(5, 5, 420, 54), GREEN if self._look == "done" else INK if self._look == "paused" else RED)
        write(p, head, 215, 33, 27, "white", room=398)
        if self._look == "paused":
            title, detail = "ROBLOX ISN'T IN FRONT", "Click on Roblox to go on."
        elif self._look == "done":
            title, detail = "YOUR DATA IS COLLECTED", "You can use your mouse and keyboard again."
        else:
            title, detail = self._title.upper(), self._detail
        lower = 40 if self._look == "done" else 0
        write(p, title, 215, 104 + lower, 37, INK, room=392)
        write(p, detail, 215, 145 + lower, 24, "#4C4320", room=392)
        if self._look == "done":
            return
        bar = QRectF(22, 176, 386, 50)
        framed(p, bar, "#2C4A38", "#476846", 4)
        if self._part:
            fill_box(p, QRectF(bar.x() + 4, bar.y() + 4, (bar.width() - 8) * min(1, self._part), bar.height() - 8), "#3CFF55")
        if self._count:
            write(p, self._count, 215, bar.center().y(), 29, "white", "bold", room=360, edge="#E0303540", thick=4)
        write(p, "Press F3 to stop", 215, high - 33, 22, "#4C4320", room=392)

    @staticmethod
    def _draw_hands_off(p: QPainter, middle: QPointF, k: float) -> None:
        """A mouse with a red line through it."""
        p.save()
        p.translate(middle)
        p.scale(k, k)
        p.setPen(QPen(QColor(INK), 8))
        p.setBrush(QColor("white"))
        p.drawRoundedRect(QRectF(-34, -55, 68, 110), 34, 34)
        p.drawLine(QPointF(0, -52), QPointF(0, -12))
        p.drawLine(QPointF(-33, -8), QPointF(33, -8))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(RED), 14))
        p.drawEllipse(QPointF(0, 0), 86, 86)
        p.drawLine(QPointF(-60, -60), QPointF(60, 60))
        p.restore()
