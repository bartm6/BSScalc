"""A card in the place of the small pictures: the one that you click grows into its card, and when you close that, it goes back to its
place. The beequips in the Market have it, to say what you search for (wish.py)."""
from __future__ import annotations

import logging
import math
import time

from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QAbstractScrollArea, QFrame, QWidget

from . import theme
from .cards import Card
from .grid import Grid
from .widgets import LINE, Glide

log = logging.getLogger(__name__)


class Sheet(QAbstractScrollArea):
    """A card that is as wide as this. When there is no room for all of it, it scrolls in the same way as the small pictures."""

    def __init__(self, card: Card) -> None:
        super().__init__()
        self.card = card
        card.setParent(self.viewport())
        card.show()
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)
        self.viewport().setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)
        self._bar = self.verticalScrollBar()
        self._bar.setSingleStep(round(Glide.NOTCH / 3))
        self._glide = Glide(self._bar)

    def arrange(self) -> None:
        """The card can be higher or lower now."""
        if not self.card.values:
            return
        wide, high = self.card.room()
        k = (self.width() - self._bar.sizeHint().width() - 2 * Grid.EDGE) / wide
        self._bar.setPageStep(self.height())
        self._bar.setRange(0, max(0, math.ceil(high * k) + 2 * Grid.EDGE - self.height()))
        self.card.fit(k, Grid.EDGE, Grid.EDGE - self._bar.value())

    def to_top(self) -> None:
        self._glide.stop()
        self._bar.setValue(0)

    def resizeEvent(self, _) -> None:
        self.arrange()

    def scrollContentsBy(self, _, __) -> None:
        self.card.move(Grid.EDGE, Grid.EDGE - self._bar.value())

    def wheelEvent(self, event) -> None:
        self._glide.turn(event)

    def paintEvent(self, event) -> None:
        QPainter(self.viewport()).fillRect(event.rect(), QColor(theme.INSIDE))


class Turn(QWidget):
    """What you see while the one becomes the other. Everything below this is already how it's going to be, so nothing has to wait
    for it. Like Glide it moves once for every picture that the screen shows. When the computer is busy with something else for a
    moment, such as the listings next to it, it goes on from where it was. So you always see all of it."""

    OPENS, CLOSES = 0.26, 0.2  # seconds
    LONGEST = 0.018  # a picture that took longer than this still doesn't go further

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.part = 0.0  # 0 is only the small pictures, and 1 is only the card
        self._pictures = self._card = QPixmap()
        self._from = self._to = QRectF()  # where the small picture is, and the card
        self._has_place = False
        self._opens, self._seconds = True, self.OPENS
        self._gone, self._last = 0.0, 0.0  # how much of the time is gone, from 0 to 1, and when the last picture was
        self._took: list[float] = []  # for every picture, how long after the one before it
        self._timer = QTimer(self, timerType=Qt.TimerType.PreciseTimer)
        self._timer.timeout.connect(self._step)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)  # so that nothing below it has to be drawn every time
        self.hide()

    def start(self, pictures: QPixmap, place: QRectF | None, card: QPixmap, whole: QRectF, opens: bool) -> None:
        """`place` is where the small picture is. Without that the card only gets a bit bigger or smaller."""
        self._pictures, self._card, self._to = pictures, card, whole
        small = whole.adjusted(whole.width() * 0.06, whole.width() * 0.06, -whole.width() * 0.06, -whole.width() * 0.06)
        self._from, self._has_place = place or small, place is not None
        # The second click of a double click shouldn't press something on the card. But the small pictures work right away.
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, not opens)
        one_picture = 1 / max(30.0, self.screen().refreshRate())
        self._opens, self._seconds, self._gone, self._took = opens, self.OPENS if opens else self.CLOSES, 0.0, []
        self._last = time.perf_counter() - one_picture  # so that it starts right away
        self._timer.start(max(1, int(1000 * one_picture)))
        self._step()
        self.show()
        self.raise_()

    def stop(self) -> None:
        self._timer.stop()
        self.hide()
        self._pictures = self._card = QPixmap()  # those are big

    def _step(self) -> None:
        if self._gone == 1:  # you saw all of it
            how = "opened" if self._opens else "closed", len(self._took), 1000 * sum(self._took), 1000 * max(self._took), self.screen().refreshRate()
            log.info("The card %s in %d pictures and %.0f ms, the longest one took %.0f ms. The screen has %.0f in a second", *how)
            self.stop()
            return
        now = time.perf_counter()
        self._took.append(now - self._last)
        self._last = now
        self._gone = min(1.0, self._gone + min(self._took[-1], self.LONGEST) / self._seconds)
        part = math.sin(self._gone**1.25 * math.pi / 2)  # it starts right away, and it ends softly
        self._go(part if self._opens else 1 - part)

    def _go(self, part: float) -> None:
        self.part = part
        self.update()

    def paintEvent(self, _) -> None:
        p, part = QPainter(self), self.part
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        p.fillRect(self.rect(), QColor(theme.INSIDE))
        p.setOpacity(1 - part)
        p.drawPixmap(0, 0, self._pictures)
        sides = lambda one: (one.x(), one.y(), one.width(), one.height())
        box = QRectF(*(a + (b - a) * part for a, b in zip(sides(self._from), sides(self._to))))
        clear = min(1.0, part * 3)  # the card comes up on top of the small picture while that is still small
        if self._has_place and clear < 1:
            ratio = self._pictures.devicePixelRatio()
            self._put(p, self._pictures, QRectF(self._from.topLeft() * ratio, self._from.size() * ratio), box, 1)
        self._put(p, self._card, QRectF(self._card.rect()), box, clear)
        p.setOpacity(clear)
        p.setPen(QPen(QColor("#86939C"), LINE))
        p.drawRect(box.adjusted(LINE / 2, LINE / 2, -LINE / 2, -LINE / 2))

    @staticmethod
    def _put(p: QPainter, what: QPixmap, part: QRectF, box: QRectF, clear: float) -> None:
        """This part of a picture, as wide as the box. What doesn't fit in it at the bottom doesn't show."""
        if clear <= 0 or part.isEmpty() or box.isEmpty():
            return
        size = box.width() / part.width()
        high = min(part.height(), box.height() / size)
        p.setOpacity(clear)
        p.drawPixmap(QRectF(box.left(), box.top(), box.width(), high * size), what, QRectF(part.left(), part.top(), part.width(), high))
