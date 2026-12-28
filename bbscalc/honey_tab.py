"""The tab Honey: how much you have and make, and a graph of it."""
from __future__ import annotations

import math
import time
from bisect import bisect_left

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from . import theme
from .draw import write
from .widgets import Counters, Panel, Tabs, frame, wide_of

PERIODS = (("Last hour", 3600), ("Today", 0), ("7 days", 7 * 86400), ("Everything", 1e12))
APART = 600  # with more seconds between two readings you weren't playing
_NAMES = ("", "K", "M", "B", "T", "Qa", "Qi", "Sx")


# ---------------------------------------------------------- how numbers and times are written


def full(n: int) -> str:
    return f"{n:,}"


def short(n: float) -> str:
    """1234567 becomes 1.23M. Below ten thousand a number is written in full."""
    sign, n = "\u2212" if n < 0 else "", abs(n)
    if n < 10_000:
        return f"{sign}{round(n):,}"
    power = min(int(math.log10(n) // 3), len(_NAMES) - 1)
    value = n / 1000**power
    if round(value) >= 1000 and power < len(_NAMES) - 1:
        value, power = value / 1000, power + 1
    text = f"{value:.{max(0, 3 - len(str(int(value))))}f}"
    return f"{sign}{text.rstrip('0').rstrip('.') if '.' in text else text}{_NAMES[power]}"


def length(seconds: float) -> str:
    """How long: 45 min, or 3 h 20 min."""
    minutes = max(1, round(seconds / 60))
    return f"{minutes} min" if minutes < 60 else f"{minutes // 60} h" + (f" {minutes % 60} min" if minutes % 60 else "")


def _steps(high: float, about: int = 4) -> list[float]:
    """Round numbers for the side of the graph, from 0 to at least `high`."""
    rough = max(1.0, high) / about
    size = 10 ** math.floor(math.log10(rough))
    step = next(m * size for m in (1, 2, 2.5, 5, 10) if m * size >= rough * 0.999)
    return [i * step for i in range(math.ceil(max(1.0, high) / step - 1e-9) + 1)]


def _moments(start: float, end: float, about: int) -> list[tuple[float, str]]:
    """Round times for the bottom of the graph, with how to write them."""
    for step in (60, 120, 300, 600, 900, 1800, 3600, 7200, 10800, 21600, 43200, 86400, 172800, 604800, 2592000, 7776000, 31536000):
        if (end - start) / step <= about:
            break
    zone = time.localtime(start).tm_gmtoff
    first = math.ceil((start + zone) / step) * step - zone
    how = "%H:%M" if step < 43200 else "%d %b"
    return [(at, time.strftime(how, time.localtime(at)).lstrip("0" if how == "%d %b" else "")) for at in range(int(first), int(end) + 1, step)]


class Made:
    """What you made in a period. Spending honey doesn't take anything off it."""

    def __init__(self, readings: list[tuple[float, int]]) -> None:
        self.points: list[tuple[float, float, int]] = []  # time, made since the start, honey at that time
        self.total = self.playing = self.while_playing = 0.0
        for i, (at, honey) in enumerate(readings):
            if i:
                more, passed = max(0, honey - readings[i - 1][1]), at - readings[i - 1][0]
                self.total += more
                if passed <= APART:
                    self.playing += passed
                    self.while_playing += more
            self.points.append((at, self.total, honey))

    @property
    def per_hour(self) -> float | None:
        return self.while_playing / self.playing * 3600 if self.playing >= 55 else None


# ---------------------------------------------------------- the graph


class Graph(QWidget):
    LEFT, TOP, RIGHT, BOTTOM = 72, 26, 96, 44

    def __init__(self) -> None:
        super().__init__()
        self.setMinimumHeight(180)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setAccessibleName("Honey made over time")
        self._points: list[tuple[float, float, int]] = []
        self._at: int | None = None  # the reading under the mouse

    def show_points(self, points: list[tuple[float, float, int]]) -> None:
        self._points = points
        if self._at is not None and self._at >= len(points):
            self._at = None
        self.update()

    def _plot(self) -> QRectF:
        return QRectF(self.rect()).adjusted(self.LEFT, self.TOP, -self.RIGHT, -self.BOTTOM)

    def mouseMoveEvent(self, event) -> None:
        if len(self._points) > 1:
            times, plot = [p[0] for p in self._points], self._plot()
            wanted = times[0] + (event.position().x() - plot.left()) / max(1, plot.width()) * (times[-1] - times[0])
            i = min(bisect_left(times, wanted), len(times) - 1)
            self._look(i - 1 if i and abs(times[i - 1] - wanted) < abs(times[i] - wanted) else i)

    def leaveEvent(self, _) -> None:
        self._look(None)

    def focusOutEvent(self, event) -> None:
        self._look(None)
        super().focusOutEvent(event)

    def keyPressEvent(self, event) -> None:
        step = {Qt.Key.Key_Left: -1, Qt.Key.Key_Right: 1}.get(event.key())
        if step and self._points:
            last = len(self._points) - 1
            self._look(last if self._at is None else min(last, max(0, self._at + step)))
        else:
            super().keyPressEvent(event)

    def _look(self, i: int | None) -> None:
        if i != self._at:
            self._at = i
            self.update()

    def paintEvent(self, _) -> None:
        p, plot, points = QPainter(self), self._plot(), self._points
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor(theme.INK), 2) if self.hasFocus() else Qt.PenStyle.NoPen)
        p.setBrush(QColor(theme.BOX))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 12, 12)
        p.setBrush(Qt.BrushStyle.NoBrush)
        if len(points) < 2:
            words = "Nothing yet. Play with Roblox in front, and your honey shows up here." if not points else "The line starts with the next reading."
            p.setPen(QColor(theme.SOFT))
            p.setFont(theme.font(18))
            p.drawText(QRectF(self.rect()), Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap, words)
            return
        start, end = points[0][0], points[-1][0]
        steps = _steps(max(points[-1][1], 100))
        place = lambda at, made: QPointF(
            plot.left() + (at - start) / max(1, end - start) * plot.width(), plot.bottom() - made / steps[-1] * plot.height()
        )

        for step in steps:
            y = round(place(start, step).y()) + 0.5
            p.setPen(QPen(QColor(theme.INK if step == 0 else theme.STRIPE), 2 if step == 0 else 1.5))
            p.drawLine(QPointF(plot.left(), y), QPointF(plot.right(), y))
            write(p, short(step), self.LEFT - 12, y, 15, theme.SOFT, side="right")
        for at, words in _moments(start, end, max(2, int(plot.width() // 110))):
            write(p, words, place(at, 0).x(), plot.bottom() + 20, 15, theme.SOFT)

        area = QPainterPath(place(start, 0))
        for at, made, _ in points:
            area.lineTo(place(at, made))
        area.lineTo(place(end, 0))
        p.fillPath(area, QColor("#FFD84A"))
        for before, after in zip(points, points[1:]):  # a dotted line for when you weren't playing
            away = after[0] - before[0] > APART
            pen = QPen(QColor(theme.SOFT if away else theme.GOLD_DEEP), 2 if away else 3.5, Qt.PenStyle.DotLine if away else Qt.PenStyle.SolidLine)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(pen)
            p.drawLine(place(*before[:2]), place(*after[:2]))

        last = place(end, points[-1][1])
        self._dot(p, last)
        write(p, short(points[-1][1]), last.x() + 13, last.y(), 19, theme.INK, side="left")
        if self._at is not None:
            self._draw_reading(p, plot, place(*points[self._at][:2]), points[self._at])

    @staticmethod
    def _dot(p: QPainter, where: QPointF) -> None:
        p.setPen(QPen(QColor(theme.INK), 2))
        p.setBrush(QColor(theme.GOLD))
        p.drawEllipse(where, 6, 6)
        p.setBrush(Qt.BrushStyle.NoBrush)

    def _draw_reading(self, p: QPainter, plot: QRectF, spot: QPointF, point: tuple[float, float, int]) -> None:
        """An upright line with the numbers of one reading next to it."""
        at, made, honey = point
        p.setPen(QPen(QColor(theme.SOFT), 1))
        p.drawLine(QPointF(spot.x(), plot.top()), QPointF(spot.x(), plot.bottom()))
        self._dot(p, spot)
        # the same box as the text next to a bee in the game
        rows = (f"You had {full(honey)}", time.strftime("%d %b, %H:%M", time.localtime(at)).lstrip("0"))
        title = f"{short(made)} made"
        wide = max(wide_of(title, 18), *(wide_of(text, 15, "code") for text in rows)) + 28
        left = spot.x() + 14 if spot.x() + 14 + wide < self.width() else spot.x() - 14 - wide
        top = min(max(4, spot.y() - 46), self.height() - 96)
        frame(p, QRectF(left, top, wide, 32), theme.YELLOW)
        write(p, title, left + wide / 2, top + 16.5, 18, theme.INK)
        p.fillRect(QRectF(left, top + 32, wide, 54), QColor("#12110A"))
        for i, text in enumerate(rows):
            write(p, text, left + wide / 2, top + 46 + 23 * i, 15, "#FFF5E1", "code")


# ---------------------------------------------------------- the page


class HoneyTab(QWidget):
    def __init__(self, readings: list[tuple[float, int]]) -> None:
        """`readings` is the list that keeps growing, with (time, honey)."""
        super().__init__()
        self._readings = readings
        self.head = Counters("Honey", "Made", "Per hour")
        self.periods = Tabs([name for name, _ in PERIODS], 16, 34, 116)
        self.periods.now = 1
        self.periods.changed.connect(lambda _: self.refresh())
        title, self.words = QLabel("Honey made"), QLabel()
        title.setFont(theme.font(24))
        self.words.setFont(theme.font(16))
        self.words.setObjectName("quiet")
        left = QVBoxLayout()
        left.setSpacing(3)
        left.addWidget(title)
        left.addWidget(self.words)
        above = QHBoxLayout()
        above.addLayout(left, 1)
        above.addWidget(self.periods, 0, Qt.AlignmentFlag.AlignTop)

        self.graph = Graph()
        inside = QWidget()
        rows = QVBoxLayout(inside)
        rows.setContentsMargins(0, 0, 0, 0)
        rows.setSpacing(14)
        rows.addLayout(above)
        rows.addWidget(self.graph, 1)
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.addWidget(Panel(inside, 18))
        self.refresh()

    def tell(self, problem: str) -> None:
        self.words.setText(self.about(problem))

    def about(self, problem: str = "") -> str:
        """How long ago your honey was read. When that should have been sooner, `problem` tells why it wasn't."""
        if not self._readings:
            return f"{problem} " * bool(problem) + "Your honey shows up here once it has been read."
        ago = time.time() - self._readings[-1][0]
        seconds = max(0, round(ago))
        when = f"{seconds} second{'s' * (seconds != 1)} ago" if seconds < 90 else f"{length(ago)} ago"
        if ago > 86400:
            when = "on " + time.strftime("%d %b, %H:%M", time.localtime(self._readings[-1][0])).lstrip("0")
        return f"Your honey was read {when}." + f" {problem}" * bool(problem and ago > 32)

    def refresh(self) -> None:
        now, (name, period) = time.time(), PERIODS[self.periods.now]
        since = now - period if period else time.mktime(time.localtime(now)[:3] + (0, 0, 0, 0, 0, -1))
        made = Made(self._readings[bisect_left(self._readings, (since, 0)) :])
        if self._readings:
            self.head.put("Honey", full(self._readings[-1][1]))
        self.head.put("Made", short(made.total) if len(made.points) > 1 else "", f"{full(round(made.total))}, {name.lower()}")
        hour = made.per_hour
        self.head.put("Per hour", short(hour) if hour is not None else "", f"In {length(made.playing)} of playing" if hour is not None else "")
        self.graph.show_points(made.points)
