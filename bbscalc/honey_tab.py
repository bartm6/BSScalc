"""The tab Honey: how much honey you have, and a graph of that over time."""
from __future__ import annotations

import math
import time
from bisect import bisect_left

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from . import theme
from .draw import round_pen, write
from .widgets import Counters, Panel, Tabs, frame, wide_of

PERIODS = (("Last hour", 3600), ("Today", 0), ("7 days", 7 * 86400), ("Everything", 1e12))
APART = 600  # with more seconds between two readings you weren't playing
_NAMES = ("", "K", "M", "B", "T", "Qa", "Qi", "Sx")


# ---------------------------------------------------------- how numbers and times are written


def full(n: int) -> str:
    return f"{n:,}"


def on_side(steps: list[float]) -> list[str]:
    """How to write round numbers, all in the same way: 156.8B, 157.0B and 157.2B."""
    power = min(int(math.log10(steps[-1]) // 3), len(_NAMES) - 1) if steps[-1] >= 10_000 else 0
    apart = (steps[1] - steps[0]) / 1000**power
    decimals = next((n for n in range(6) if abs(apart * 10**n - round(apart * 10**n)) < 1e-6), 6) if power else 0
    return [f"{step / 1000**power:,.{decimals}f}{_NAMES[power]}" if step else "0" for step in steps]


def length(seconds: float) -> str:
    """How long: 45 min, or 3 h 20 min."""
    minutes = max(1, round(seconds / 60))
    return f"{minutes} min" if minutes < 60 else f"{minutes // 60} h" + (f" {minutes % 60} min" if minutes % 60 else "")


def _steps(low: float, high: float, about: int = 4) -> list[float]:
    """Round numbers for the side of the graph, from at most `low` to at least `high`."""
    rough = max(1.0, (high - low) / about)
    size = 10 ** math.floor(math.log10(rough))
    step = next(m * size for m in (1, 2, 2.5, 5, 10) if m * size >= rough * 0.999)
    return [i * step for i in range(math.floor(low / step + 1e-9), math.ceil(high / step - 1e-9) + 1)]


def _between(low: int, high: int) -> tuple[float, float]:
    """What the graph shows. Not always from 0, because then you can't see what you made on top of a lot of honey."""
    if low < high * 0.2 or high < 100:
        return 0, max(high, 100)
    more = max(0, high * 0.0005 - (high - low)) / 2  # a tiny difference doesn't look like a big one
    return low - more, high + more


def _moments(start: float, end: float, about: int) -> list[tuple[float, str]]:
    """Round times for the bottom of the graph, with how to write them."""
    for step in (60, 120, 300, 600, 900, 1800, 3600, 7200, 10800, 21600, 43200, 86400, 172800, 604800, 2592000, 7776000, 31536000):
        if (end - start) / step <= about:
            break
    zone = time.localtime(start).tm_gmtoff
    first = math.ceil((start + zone) / step) * step - zone
    how = "%H:%M" if step < 43200 else "%d %b"
    return [(at, time.strftime(how, time.localtime(at)).lstrip("0" if how == "%d %b" else "")) for at in range(int(first), int(end) + 1, step)]


def runs_of(readings: list[tuple[float, int]]) -> list[list[tuple[float, int]]]:
    """The readings, cut where you weren't playing."""
    runs = []
    for one in readings:
        if not runs or one[0] - runs[-1][-1][0] > APART:
            runs.append([])
        runs[-1].append(one)
    return runs


def _thin(run: list[tuple[float, int]], every: float) -> list[tuple[float, int]]:
    """A week has thousands of readings, so of every few seconds only the first, the last, the lowest and the highest."""
    if len(run) < 5 or every <= 0:
        return run
    parts = {}
    for one in run:
        parts.setdefault(int((one[0] - run[0][0]) / every), []).append(one)
    honey = lambda one: one[1]
    return [one for part in parts.values() for one in sorted({part[0], part[-1], min(part, key=honey), max(part, key=honey)})]


# ---------------------------------------------------------- the graph


class Graph(QWidget):
    TOP, RIGHT, BOTTOM = 26, 34, 44

    def __init__(self) -> None:
        super().__init__()
        self.setMinimumHeight(180)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setAccessibleName("Your total honey over time")
        self.points: list[tuple[float, int]] = []  # time and honey
        self._runs: list[list[tuple[float, int]]] = []
        self._lines: list[list[QPointF]] = []  # the same as places on the graph
        self.steps: list[float] = [0, 1]
        self._names: list[str] = ["0", "1"]
        self._left = 60.0  # the room for those
        self._at: int | None = None  # the reading under the mouse

    def put(self, readings: list[tuple[float, int]]) -> None:
        self.points, self._runs = readings, runs_of(readings)
        if readings:
            honey = [one for _, one in readings]
            self.steps = _steps(*_between(min(honey), max(honey)))
            self._names = on_side(self.steps)
            self._left = max(wide_of(name, 15) for name in self._names) + 30
        if self._at is not None and self._at >= len(readings):
            self._at = None
        self._lines = []
        self.update()

    def resizeEvent(self, _) -> None:
        self._lines = []

    def _plot(self) -> QRectF:
        return QRectF(self.rect()).adjusted(self._left, self.TOP, -self.RIGHT, -self.BOTTOM)

    def place(self, at: float, honey: float) -> QPointF:
        plot, start, end = self._plot(), self.points[0][0], self.points[-1][0]
        low, high = self.steps[0], self.steps[-1]
        return QPointF(plot.left() + (at - start) / max(1, end - start) * plot.width(), plot.bottom() - (honey - low) / (high - low) * plot.height())

    def mouseMoveEvent(self, event) -> None:
        if len(self.points) > 1:
            plot, start, end = self._plot(), self.points[0][0], self.points[-1][0]
            wanted = start + (event.position().x() - plot.left()) / max(1, plot.width()) * (end - start)
            i = min(bisect_left(self.points, (wanted, 0)), len(self.points) - 1)
            self._look(i - 1 if i and wanted - self.points[i - 1][0] < self.points[i][0] - wanted else i)

    def leaveEvent(self, _) -> None:
        self._look(None)

    def focusOutEvent(self, event) -> None:
        self._look(None)
        super().focusOutEvent(event)

    def keyPressEvent(self, event) -> None:
        step = {Qt.Key.Key_Left: -1, Qt.Key.Key_Right: 1}.get(event.key())
        if step and self.points:
            last = len(self.points) - 1
            self._look(last if self._at is None else min(last, max(0, self._at + step)))
        else:
            super().keyPressEvent(event)

    def _look(self, i: int | None) -> None:
        if i != self._at:
            self._at = i
            self.update()

    def paintEvent(self, _) -> None:
        p, plot, points = QPainter(self), self._plot(), self.points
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
        for step, name in zip(self.steps, self._names):
            y = round(self.place(start, step).y()) + 0.5
            p.setPen(QPen(QColor(theme.INK if step == 0 else theme.STRIPE), 2 if step == 0 else 1.5))
            p.drawLine(QPointF(plot.left(), y), QPointF(plot.right(), y))
            write(p, name, self._left - 12, y, 15, theme.SOFT, side="right")
        for at, words in _moments(start, end, max(2, int(plot.width() // 110))):
            write(p, words, self.place(at, 0).x(), plot.bottom() + 20, 15, theme.SOFT)

        self._lines = self._lines or [[self.place(*one) for one in _thin(run, (end - start) / max(1, plot.width()))] for run in self._runs]
        lines = self._lines
        below = QLinearGradient(plot.topLeft(), plot.bottomLeft())
        below.setColorAt(0, QColor("#FFD84A"))
        below.setColorAt(1, QColor("#FFF3C4" if self.steps[0] else "#FFD84A"))  # it fades when the bottom isn't 0
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(below)
        p.drawPolygon(QPolygonF([QPointF(plot.left(), plot.bottom()), *(spot for line in lines for spot in line), QPointF(plot.right(), plot.bottom())]))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(theme.SOFT), 2, Qt.PenStyle.DotLine, Qt.PenCapStyle.RoundCap))  # when you weren't playing
        for before, after in zip(lines, lines[1:]):
            p.drawLine(before[-1], after[0])
        p.setPen(round_pen(theme.GOLD_DEEP, 3.5))
        for line in lines:
            p.drawPolyline(QPolygonF(line if len(line) > 1 else line * 2))
        self._dot(p, self.place(*points[-1]))
        if self._at is not None:
            self._draw_reading(p, plot, self.place(*points[self._at]), points[self._at])

    @staticmethod
    def _dot(p: QPainter, where: QPointF) -> None:
        p.setPen(QPen(QColor(theme.INK), 2))
        p.setBrush(QColor(theme.GOLD))
        p.drawEllipse(where, 6, 6)
        p.setBrush(Qt.BrushStyle.NoBrush)

    def _draw_reading(self, p: QPainter, plot: QRectF, spot: QPointF, point: tuple[float, int]) -> None:
        """An upright line with how much honey you had then."""
        p.setPen(QPen(QColor(theme.SOFT), 1))
        p.drawLine(QPointF(spot.x(), plot.top()), QPointF(spot.x(), plot.bottom()))
        self._dot(p, spot)
        # the same box as the text next to a bee in the game
        title, when = full(point[1]), time.strftime("%d %b, %H:%M", time.localtime(point[0])).lstrip("0")
        wide = max(wide_of(title, 18), wide_of(when, 15, "code")) + 28
        left = spot.x() + 14 if spot.x() + 14 + wide < self.width() else spot.x() - 14 - wide
        top = min(max(4, spot.y() - 36), self.height() - 70)
        frame(p, QRectF(left, top, wide, 32), theme.YELLOW)
        write(p, title, left + wide / 2, top + 16.5, 18, theme.INK)
        p.fillRect(QRectF(left, top + 32, wide, 30), QColor("#12110A"))
        write(p, when, left + wide / 2, top + 47, 15, "#FFF5E1", "code")


# ---------------------------------------------------------- the page


class HoneyTab(QWidget):
    def __init__(self, readings: list[tuple[float, int]]) -> None:
        """`readings` is the list that keeps growing, with (time, honey)."""
        super().__init__()
        self._readings = readings
        self.head = Counters("Total honey")
        self.periods = Tabs([name for name, _ in PERIODS], 16, 34, 116)
        self.periods.now = 1
        self.periods.changed.connect(lambda _: self.refresh())
        self.words = QLabel()
        self.words.setFont(theme.font(16))
        self.words.setObjectName("quiet")
        above = QHBoxLayout()
        above.addWidget(self.words, 1)
        above.addWidget(self.periods)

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
        now, (_, period) = time.time(), PERIODS[self.periods.now]
        since = now - period if period else time.mktime(time.localtime(now)[:3] + (0, 0, 0, 0, 0, -1))
        if self._readings:
            self.head.put("Total honey", full(self._readings[-1][1]))
        self.graph.put(self._readings[bisect_left(self._readings, (since, 0)) :])
