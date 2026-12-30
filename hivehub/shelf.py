"""A page with small icons. A click on one of them shows its card next to them, just like in the tab Hive. The stickers and the
beequips have such a page, in the tabs Collectables, Market and User."""
from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QWidget

from . import theme
from .cards import Card
from .draw import write
from .grid import Grid, Page


class Shelf(QWidget):
    """Things to click on, and at the right a card about them."""

    CARD, ROOM = 345, 16  # how wide a card is, and the room between that and the icons

    def __init__(self, icons, card: Card, back: str, words: str) -> None:
        super().__init__()
        self.grid, self.card, self._words = Grid(icons, back, choosing=True), card, words
        self.cover: QWidget | None = None  # something else that is on top of all of it now
        for one in (self.grid, card):
            one.setParent(self)

    def open(self, one, about: dict, card: Card | None = None) -> None:
        """Show the card of one of them with this on it, or nothing. There can be more than one kind of card."""
        self.grid.choose(one)
        if card and card is not self.card:
            card.setParent(self)
            self._show(self.card, False)
            self.card = card
        if one:
            self.card.put(about)
            self._arrange()
        self._show(self.card, one is not None and not self.cover)
        self.update()

    def put_on_top(self, cover: QWidget | None) -> None:
        """Show this in place of the icons and the card, or those again."""
        if self.cover:
            self._show(self.cover, False)
        self.cover = cover
        if cover:
            cover.setParent(self)
            cover.setGeometry(self.rect())
            cover.show()
        self.grid.setVisible(cover is None)
        self._show(self.card, cover is None and self.grid.chosen is not None)
        self.update()

    def _show(self, one: QWidget, shown: bool) -> None:
        if not shown and one.isAncestorOf(self.window().focusWidget() or self):
            self.setFocus()  # otherwise Collect data gets it, and then the space bar would start that
        one.setVisible(shown)

    def resizeEvent(self, _) -> None:
        self.grid.setGeometry(0, 0, self.width() - self.CARD - self.ROOM, self.height())
        self._arrange()
        if self.cover:
            self.cover.setGeometry(self.rect())

    def _arrange(self) -> None:
        if self.grid.chosen:
            wide, high = self.card.room()
            self.card.fit(min(self.CARD / wide, (self.height() - 1) / high), self.width() - self.CARD, 0)

    def paintEvent(self, _) -> None:
        if self.grid.items and not self.grid.chosen and not self.cover:
            p = QPainter(self)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            write(p, self._words, self.width() - self.CARD / 2, self.height() / 2, 20, theme.INK, room=self.CARD)


class Icons(Page):
    """What is on the card of an icon comes from about()."""

    asked = Signal(str, object)  # you clicked this part of the card, and whose card that is

    def __init__(self, hint: str, icons, card: Card, fill: str, back: str, words: str, *more: Card) -> None:
        """`icons` knows how one of them looks, see Grid. `words` are at the place of the card as long as there is none. With
        more kinds of cards, card_for() says which one it is."""
        self.shelf, self.back, self._hint = Shelf(icons, card, back, words), back, hint
        super().__init__(hint, self.shelf.grid, fill, self.shelf, back)
        self.grid.picked.connect(self.open)
        for one in (card, *more):
            one.clicked.connect(self._on_card)

    @property
    def card(self) -> Card:
        """The one that you see now, or saw last."""
        return self.shelf.card

    def about(self, one) -> dict:
        raise NotImplementedError

    def card_for(self, _) -> Card:
        return self.card

    def again(self, one):
        """The same one in what there is now, or None when it's gone."""
        return one if one in self.grid.items else None

    def open(self, one) -> None:
        self.shelf.open(one, self.about(one) if one else {}, self.card_for(one) if one else None)

    def _on_card(self, part: str) -> None:
        if part == "close":
            self.open(None)
        else:
            self.asked.emit(part, self.grid.chosen)

    def cover(self, one: QWidget | None, hint: str = "") -> None:
        """Show this in place of the whole page, or the page again. The field to search in is for that too, with look_for()."""
        entry = self.search.entry
        self.shelf.put_on_top(one)
        entry.setPlaceholderText(hint if one else self._hint)
        if entry.text():
            entry.clear()  # and that shows everything again
        else:
            self.refresh()

    def close_one(self) -> None:
        """Close what is open: what is on top of the page, or else the card."""
        if self.shelf.cover:
            self.shelf.cover.closed.emit()
        else:
            self.open(None)

    def renew(self) -> None:
        if self.shelf.cover:
            self._old = True
        else:
            super().renew()

    def refresh(self) -> None:
        if self.shelf.cover:
            self._old = True
            self.shelf.cover.look_for(self.search.entry.text().lower().split())
            return
        super().refresh()
        self.open(self.again(self.grid.chosen))  # something else can be on its card by now
        self.shelf.update()
