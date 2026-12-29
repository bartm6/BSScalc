"""A page with small icons. A click on one of them shows its card next to them, just like in the tab Hive. The stickers and the
beequips have such a page, both in the tab Collectables and in the tab User."""
from __future__ import annotations

from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QWidget

from . import theme
from .cards import Card
from .draw import write
from .grid import Grid, Page


class _Shelf(QWidget):
    """The icons, and at the right the card of the one that you clicked."""

    CARD, ROOM = 345, 16  # how wide a card is, and the room between that and the icons

    def __init__(self, icons, card: Card, back: str, words: str) -> None:
        super().__init__()
        self.grid, self.card, self._words = Grid(icons, back, choosing=True), card, words
        for one in (self.grid, card):
            one.setParent(self)

    def open(self, one, about: dict) -> None:
        """Show the card of one of them with this on it, or nothing."""
        self.grid.choose(one)
        if one:
            self.card.put(about)
            self._arrange()
        self.card.setVisible(one is not None)
        self.update()

    def resizeEvent(self, _) -> None:
        self.grid.setGeometry(0, 0, self.width() - self.CARD - self.ROOM, self.height())
        self._arrange()

    def _arrange(self) -> None:
        if self.grid.chosen:
            wide, high = self.card.room()
            self.card.fit(min(self.CARD / wide, (self.height() - 1) / high), self.width() - self.CARD, 0)

    def paintEvent(self, _) -> None:
        if self.grid.items and not self.grid.chosen:
            p = QPainter(self)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            write(p, self._words, self.width() - self.CARD / 2, self.height() / 2, 20, theme.INK, room=self.CARD)


class Icons(Page):
    """What is on the card of an icon comes from about()."""

    def __init__(self, hint: str, icons, card: Card, fill: str, back: str, words: str) -> None:
        """`icons` knows how one of them looks, see Grid. `words` are at the place of the card as long as there is none."""
        self.shelf, self.card = _Shelf(icons, card, back, words), card
        super().__init__(hint, self.shelf.grid, fill, self.shelf, back)
        self.grid.picked.connect(self.open)
        card.clicked.connect(lambda part: part == "close" and self.open(None))

    def about(self, one) -> dict:
        raise NotImplementedError

    def open(self, one) -> None:
        self.shelf.open(one, self.about(one) if one else {})

    def refresh(self) -> None:
        super().refresh()
        if self.grid.chosen not in self.grid.items:
            self.open(None)
        self.shelf.update()
