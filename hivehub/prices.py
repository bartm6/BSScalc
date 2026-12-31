"""What an item really sold for: a graph of the completed trades, in Star Signs. It's in the Market, above the listings of what you
clicked there.

When somebody paid with other items, Cloudflare knows what those are worth from the trades where they were sold themselves, see
worker/prices.js.
"""
from __future__ import annotations

import logging
import math
import time
from typing import NamedTuple

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QWidget

from . import theme
from .draw import lines_of, round_pen, write
from .honey_tab import THIN, day, draw_about, draw_days, draw_dot, fill_below, moment
from .market import Part, draw_thing, price_of
from .widgets import wide_of

log = logging.getLogger(__name__)


def nobody(unknown: list) -> str:
    """Why there is nothing to see. Those are the things in a price that were never sold themselves."""
    return f"Paid with {', '.join(map(str, unknown))}. What that is worth isn't known yet." if unknown else "No sales of this item yet."


class Dot(NamedTuple):
    """A place in the graph."""

    at: float
    price: float
    title: str  # what it says when the mouse is there
    words: str


def in_signs(worth: float, about: bool = False) -> str:
    """"12 Star Signs", or "About 2.5 Star Signs" when that is worked out."""
    number = f"{worth:,.0f}" if worth >= 10 or worth == round(worth) else f"{worth:.1f}".removesuffix(".0")
    return f"{'About ' * about}{number} Star Sign{'s' * (number != '1')}"


class Sold(NamedTuple):
    """A trade that is done."""

    at: float
    amount: int  # so many of it
    stars: int  # how much potential it had, when it's a beequip
    worth: float  # the whole price in Star Signs
    signs: int  # so many of those they really paid
    items: tuple[Part, ...] = ()  # and these, for the rest of it

    @property
    def price(self) -> float:
        """Of one of them."""
        return self.worth / self.amount

    @property
    def dot(self) -> Dot:
        title = in_signs(self.worth, bool(self.items))
        if self.amount > 1:
            title = f"{self.amount} for {title[0].lower()}{title[1:]}"
        about = [moment(self.at), *([f"{self.stars} star{'s' * (self.stars > 1)}"] if self.stars else [])]
        paid = f": {', '.join(part.words for part in price_of(self.signs, self.items))}" if self.items else ""
        return Dot(self.at, self.price, title, ", ".join(about) + paid)


def read_sold(said: list) -> list[Sold]:
    """What Cloudflare says, the oldest one first."""
    now, found = time.time(), []
    for one in said:
        try:
            ago, amount, stars, worth, signs, items = one
            paid = tuple(Part(str(name), int(many)) for name, many in items)
            found.append(Sold(now - int(ago), max(1, int(amount)), int(stars), float(worth), int(signs), paid))
        except (TypeError, ValueError):
            log.warning("There is a trade that can't be read: %.100s", one)
    return found


def steps_to(high: float) -> list[int]:
    """Round numbers for the side of the graph, from 0 to a bit above that."""
    step = next(step for step in (1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000, 5000, 10**6) if high / step <= 4)
    return [i * step for i in range(math.floor(high / step + 0.1) + 2)]


def dots_of(sold: list[Sold], most: int) -> list[Dot]:
    """One for every trade. When there are more of them than that, it's the average of the ones close to each other. So you can still
    see where it goes."""
    if len(sold) <= most:
        return [one.dot for one in sold]
    each, parts = (sold[-1].at - sold[0].at) / most + 1, {}
    for one in sold:
        parts.setdefault(int((one.at - sold[0].at) / each), []).append(one)
    found, middle = [], lambda numbers: sum(numbers) / len(numbers)
    for part in parts.values():
        at, price = middle([one.at for one in part]), middle([one.price for one in part])
        found.append(part[0].dot if len(part) == 1 else Dot(at, price, in_signs(price, True), f"{moment(at).partition(',')[0]}, {len(part)} trades"))
    return found


class PriceGraph(QWidget):
    TOP, RIGHT, BOTTOM = 46, 22, 34
    DAYS = 7  # at least so many of them
    MOST = 40  # so many dots

    def __init__(self) -> None:
        super().__init__()
        self.setMouseTracking(True)
        self.setAccessibleName("Completed trades")
        self.sold: list[Sold] | None = None
        self.put([], "")

    def put(self, sold: list[Sold], words: str) -> None:
        """Show these. `words` is what it says when there are none."""
        if sold is self.sold and words == self.words:
            return
        now = time.time()
        self.sold, self.dots, self.words = sold, dots_of(sold, self.MOST), words
        self._at: Dot | None = None  # the one next to the mouse
        self.start = min(day(now, 1 - self.DAYS), day(sold[0].at) if sold else now)
        self.end = max([now, *(one.at for one in sold)])
        self.steps = steps_to(max((one.price for one in self.dots), default=4))
        self.update()

    def _plot(self) -> QRectF:
        return QRectF(self.rect()).adjusted(wide_of(f"{self.steps[-1]:,}", 15) + 28, self.TOP, -self.RIGHT, -self.BOTTOM)

    def place(self, one: Dot) -> QPointF:
        plot = self._plot()
        far, high = (one.at - self.start) / (self.end - self.start), one.price / self.steps[-1]
        return QPointF(plot.left() + far * plot.width(), plot.bottom() - high * plot.height())

    # ---------------------------------------------------------- the mouse

    def mouseMoveEvent(self, event) -> None:
        mouse = event.position()
        far = lambda one: math.hypot(*(self.place(one) - mouse).toTuple())
        self._look(min(self.dots, key=far, default=None))

    def leaveEvent(self, _) -> None:
        self._look(None)

    def _look(self, one: Dot | None) -> None:
        if one is not self._at:
            self._at = one
            self.update()

    # ---------------------------------------------------------- drawing

    def paintEvent(self, _) -> None:
        p, plot = QPainter(self), self._plot()
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(theme.CARD))
        p.drawRoundedRect(QRectF(self.rect()), 9, 9)
        draw_thing(p, "", QPointF(28, 19), 28)
        write(p, "Completed trades, in Star Signs", 50, 19.5, 18, theme.INK, side="left", room=self.width() - 60)
        line = [self.place(one) for one in self.dots]
        if line:
            fill_below(p, plot, line)
        each = plot.height() / (len(self.steps) - 1)
        for step in self.steps[:: math.ceil(17 / max(1, each))]:  # with room for the numbers
            y = round(plot.bottom() - step / self.steps[-1] * plot.height()) + 0.5
            p.setPen(QPen(QColor(THIN if step else theme.INK), 1.5 if step else 2))
            p.drawLine(QPointF(plot.left(), y), QPointF(plot.right(), y))
            write(p, f"{step:,}", plot.left() - 10, y, 15, theme.SOFT, side="right")
        draw_days(p, plot, self.start, self.end, self.width())
        if not line:
            self._draw_why(p, plot)
            return
        p.setPen(round_pen(theme.GOLD_DEEP, 3))
        p.drawPolyline(QPolygonF(line))
        for one in line:
            draw_dot(p, one, 5)
        if self._at:
            draw_about(p, QRectF(self.rect()), plot, self.place(self._at), self._at.title, self._at.words)

    def _draw_why(self, p: QPainter, plot: QRectF) -> None:
        """Why there is no line: a red block like the messages of the game. As long as it's still looking, that isn't there."""
        lines = [line for words in self.words.rstrip(".").split(". ") for line in lines_of(words, 19, plot.width() - 60, "title") if line]
        if not lines:
            return
        k = min(1, (plot.height() - 10) / (24 * len(lines)))  # in a small window there isn't much room
        middle, wide = plot.center(), (max(wide_of(text, 19) for text in lines) + 44) * k
        high = 24 * k * len(lines) + min(20, plot.height() * 0.2)
        block = QRectF(round(middle.x() - wide / 2), round(middle.y() - high / 2), round(wide), round(high))
        p.fillRect(block, QColor(theme.RED))
        for i, text in enumerate(lines):
            write(p, text, block.center().x(), block.center().y() + (i - (len(lines) - 1) / 2) * 24 * k, 19 * k, "white")
