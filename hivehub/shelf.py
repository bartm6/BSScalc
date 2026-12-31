"""A page with small icons. A click on one of them shows its card next to them, just like in the tab Hive. The stickers and the
beequips have such a page, in the tabs Collectables and User. The scroll bar between them is always there."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QWidget

from . import theme
from .cards import Card
from .draw import write
from .grid import Grid, Page


def show(one: QWidget, shown: bool, instead: QWidget) -> None:
    """Show or hide it. When you were typing in there, the keyboard goes to `instead`. Otherwise Inspect hive gets it, and then the
    space bar would start that."""
    if not shown and one.isAncestorOf(instead.window().focusWidget() or instead):
        instead.setFocus()
    one.setVisible(shown)


class Inside(QWidget):
    """What is on a page. Something else can be on top of all of that, such as what you see when you sell something."""

    def __init__(self) -> None:
        super().__init__()
        self.cover: QWidget | None = None

    def put_on_top(self, cover: QWidget | None) -> None:
        """Show this in place of everything, or that again."""
        if self.cover:
            self._show(self.cover, False)
        self.cover = cover
        if cover:
            cover.setParent(self)
            cover.setGeometry(self.rect())
            cover.show()
        self.show_rest()
        self.update()

    def show_rest(self) -> None:
        """Show what is below the cover, or hide that."""
        raise NotImplementedError

    def _show(self, one: QWidget, shown: bool) -> None:
        show(one, shown, self)

    def resizeEvent(self, _) -> None:
        if self.cover:
            self.cover.setGeometry(self.rect())


class Covered(Page):
    """A page that can have something on top of it, with cover(). The field to search in is for that too then."""

    def __init__(self, hint: str, grid: Grid, fill: str, inside: Inside) -> None:
        super().__init__(hint, grid, fill, inside)
        self.inside, self._hint = inside, hint
        self._typed = ""  # what you searched before something came on top of the page

    def open(self, one) -> None:
        """Open one of the things on this page, or close it again."""
        raise NotImplementedError

    def refreshed(self) -> None:
        """The page was filled again."""

    def cover(self, one: QWidget | None, hint: str = "") -> None:
        """Show this in place of the whole page, or the page again like it was. What you search goes to its look_for(), and its
        leave() goes one step back."""
        entry, covered = self.search.entry, self.inside.cover is not None
        if one and not covered:
            self._typed = entry.text()
        text = "" if one else self._typed if covered else entry.text()
        self.inside.put_on_top(one)
        entry.setPlaceholderText(hint if one else self._hint)
        if entry.text() != text:
            entry.setText(text)  # that fills the page too
        else:
            self.refresh()

    def close_one(self) -> None:
        """Close what is open: what is on top of the page, or else what you clicked."""
        if self.inside.cover:
            self.inside.cover.leave()
        else:
            self.open(None)

    def renew(self) -> None:
        if self.inside.cover:
            self._old = True
        else:
            super().renew()

    def refresh(self) -> None:
        if self.inside.cover:
            self._old = True
            self.inside.cover.look_for(self.search.entry.text().lower().split())
        else:
            super().refresh()
            self.refreshed()


class Shelf(Inside):
    """Things to click on, and at the right a card about them."""

    CARD, ROOM = 345, 16  # how wide a card is, and the room between that and the icons

    def __init__(self, icons, card: Card, words: str) -> None:
        super().__init__()
        self.grid, self.card, self._words = Grid(icons, choosing=True), card, words
        self.grid.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)  # it's also the line between the icons and the card
        for one in (self.grid, card):
            one.setParent(self)

    def open(self, one, about: dict) -> None:
        """Show the card of one of them with this on it, or nothing."""
        self.grid.choose(one)
        if one:
            self.card.put(about)
            self._arrange()
        self._show(self.card, one is not None and not self.cover)
        self.update()

    def show_rest(self) -> None:
        self.grid.setVisible(self.cover is None)
        self._show(self.card, self.cover is None and self.grid.chosen is not None)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.grid.setGeometry(0, 0, self.width() - self.CARD - self.ROOM, self.height())
        self._arrange()

    def _arrange(self) -> None:
        if self.grid.chosen:
            wide, high = self.card.room()
            self.card.fit(min(self.CARD / wide, (self.height() - 1) / high), self.width() - self.CARD, 0)

    def paintEvent(self, _) -> None:
        if self.grid.items and not self.grid.chosen and not self.cover:
            p = QPainter(self)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            write(p, self._words, self.width() - self.CARD / 2, self.height() / 2, 20, theme.SOFT, room=self.CARD)


class Icons(Covered):
    """What is on the card of an icon comes from about()."""

    asked = Signal(str, object)  # you clicked this part of the card, and whose card that is

    def __init__(self, hint: str, icons, card: Card, fill: str, words: str) -> None:
        """`icons` knows how one of them looks, see Grid. `words` are at the place of the card as long as there is none."""
        self.shelf, self.card = Shelf(icons, card, words), card
        super().__init__(hint, self.shelf.grid, fill, self.shelf)
        self.grid.picked.connect(self.open)
        card.clicked.connect(self._on_card)

    def about(self, one) -> dict:
        raise NotImplementedError

    def open(self, one) -> None:
        self.shelf.open(one, self.about(one) if one else {})

    def _on_card(self, part: str) -> None:
        if part == "close":
            self.open(None)
        else:
            self.asked.emit(part, self.grid.chosen)

    def refreshed(self) -> None:
        self.open(self.grid.chosen if self.grid.chosen in self.grid.items else None)  # something else can be on its card by now
        self.shelf.update()
