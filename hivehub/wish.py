"""What a beequip needs to have, for who wants one or searches for one: how many stars, which bonuses, and how much of those at least.
What every one of them has is always there, and then you only say how much."""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Signal
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QWidget

from .cards import BEHIND, BeequipCard, blend, draw_menu, fill_box
from .draw import draw_stars, picture, put_picture, write
from .facts import BEEQUIPS, stars_in
from .market import About, wish
from .theme import BOX, INK


def stars_or_more(stars: int) -> str:
    return "Any one is fine" if not stars else "Only with 5 stars" if stars == 5 else f"{stars} star{'s' * (stars > 1)} or more"


class WishCard(BeequipCard):
    """At the left is what it needs, with the same buttons as in the tab Hive. At the right is what you can add to that."""

    WIDTH, SECOND = 902, 441  # of the whole card, and how far the right half is to the right
    ABOUT = QRectF(20, 92, 421, 150)  # the box with the stars
    STARS = 214, 36, 15  # the middle of the first one, how far it is to the next one, and how big they are
    changing = True

    wanted = Signal(object)  # what it needs to have now
    done = Signal()

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.clicked.connect(self._on_part)
        self.typed.connect(lambda part, text: self._change(BEEQUIPS[self.get("Beequip")].changed(self._texts, part, text)))

    def start(self, name: str, about: About) -> None:
        self.stop_asking(False)
        needs = dict(about)
        self.put({"Beequip": name, **needs, "Modifiers": BEEQUIPS[name].at_least(needs.get("Modifiers", ()))})

    # ---------------------------------------------------------- how it looks

    def _tops(self) -> dict[str, float]:
        """Where everything on the left half starts."""
        tops, y = {}, self.ABOUT.bottom() + 24
        if self._texts:
            tops["bonuses"], y = y, y + 21 + sum(row.high + 6.4 for row in self._bonuses()) + 24
        return tops | {"done": y, "end": y + 58 + 24}

    def room(self, most: float = math.inf) -> tuple[float, float]:
        rows = self._to_add()
        return self.WIDTH, max(self._tops()["end"], self.ABOUT.top() + 58 + sum(row.high + 4 for _, row in rows) + 24)

    def draw(self, p: QPainter) -> None:
        tops, (wide, high) = self._tops(), self.room()
        draw_menu(p, wide, high, self.get("Beequip"), wide / 2, 800)
        self._draw_stars(p)
        if "bonuses" in tops:
            self._draw_bonuses(p, tops["bonuses"])
        self.deep_button(p, QRectF(20, tops["done"], 421, 58), "done", "Done", 28)
        if self._to_add():
            p.translate(self.SECOND, 0)
            self._draw_to_add(p, self.ABOUT.top())

    def _draw_stars(self, p: QPainter) -> None:
        box, stars = self.ABOUT, stars_in(self.values)
        fill_box(p, box, BOX, 18)
        view = QRectF(33, box.top() + 12, 150, 126)
        fill_box(p, view, blend(view, *BEHIND, down=True), 10)
        found = picture("beequips", self.get("Beequip"))
        put_picture(p, found, view.center(), min(136, 112 * found.width() / found.height()))
        write(p, "Potential:", 198, box.top() + 32, 23, INK, side="left")
        (x, gap, size), y = self.STARS, box.top() + 74
        over = [self.spot(p, f"stars:{i + 1}", QRectF(x + gap * (i - 0.5), y - 20, gap, 40)) for i in range(5)]
        draw_stars(p, QPointF(x, y), gap, size, stars, over.index(True) + 1 if any(over) else 0)
        write(p, stars_or_more(stars), 198, box.top() + 118, 20, INK, side="left", room=232)

    # ---------------------------------------------------------- what you do

    @property
    def _texts(self) -> list[str]:
        return list(self.values.get("Modifiers", ()))

    def _change(self, bonuses: list[str], stars: int | None = None) -> None:
        needs = BEEQUIPS[self.get("Beequip")].extra(bonuses)
        self.wanted.emit(wish(stars_in(self.values) if stars is None else stars, needs))

    def _on_part(self, part: str) -> None:
        name, _, rest = part.partition(":")
        if part == "done":
            self.stop_asking()
            self.done.emit()
        elif name == "stars":  # the same one again is for none of them
            self._change(self._texts, 0 if int(rest) == stars_in(self.values) else int(rest))
        elif name == "type":
            self.ask(part, self._texts[int(rest.partition(":")[2])], 24)
        else:
            self._change(BEEQUIPS[self.get("Beequip")].changed(self._texts, part, least=True))


class FindCard(WishCard):
    """The same in one column, for at the left in the Market. You search one with this on it there, and that starts with the lowest
    that every one has."""

    WIDTH, GAP = 461, 16  # how wide it is, and the room between two boxes
    ABOUT = QRectF(20, 84, 421, 150)
    ROW, LETTERS, NEARLY = 34.0, 0.78, 0.9

    @property
    def searches(self) -> bool:
        """Whether you changed something on it, so that not every one is fine anymore."""
        return bool(stars_in(self.values) or BEEQUIPS[self.get("Beequip")].extra(self._texts))

    def _tops(self) -> dict[str, float]:
        tops, y = {}, self.ABOUT.bottom() + self.GAP
        if self._texts:
            tops["bonuses"], y = y + 24, y + 24 + 21 + sum(row.high + 6.4 for row in self._bonuses()) + self.GAP
        if rows := self._to_add():
            tops["add"], y = y, y + 58 + sum(row.high + 4 for _, row in rows) + self.GAP
        return tops | {"buttons": y, "end": y + 46 + 20}

    def room(self, most: float = math.inf) -> tuple[float, float]:
        return self.WIDTH, self._tops()["end"]

    def draw(self, p: QPainter) -> None:
        tops = self._tops()
        draw_menu(p, self.WIDTH, tops["end"], self.get("Beequip"))
        self.cross(p, 400)
        self._draw_stars(p)
        if "bonuses" in tops:
            write(p, "With at least:", 30, tops["bonuses"] - 14, 21, INK, side="left")
            self._draw_bonuses(p, tops["bonuses"])
        if "add" in tops:
            self._draw_to_add(p, tops["add"])
        self.button(p, QRectF(20, tops["buttons"], 206, 46), "close", "Another beequip", ("#6F7F8A", "#80919C"))
        p.setOpacity(1 if self.searches else 0.45)
        self.button(p, QRectF(235, tops["buttons"], 206, 46), "reset" * self.searches, "Reset", ("#A8473C", "#BE564A"))

    def _on_part(self, part: str) -> None:
        if part == "close":
            self.stop_asking()
            self.done.emit()
        elif part == "reset":
            self.stop_asking(False)
            self.wanted.emit(())
        else:
            super()._on_part(part)
