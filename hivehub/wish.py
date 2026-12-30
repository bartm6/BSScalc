"""What a beequip needs to have, for who wants one: how many stars, which bonuses, and how much of those at least."""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Signal
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QWidget

from .cards import INK, LIGHT, BeequipCard, blend, fill_box, framed
from .draw import draw_star, picture, put_picture, write
from .facts import BEEQUIPS, stars_in
from .market import About, wish


def stars_or_more(stars: int) -> str:
    return "Any one is fine" if not stars else "Only with 5 stars" if stars == 5 else f"{stars} star{'s' * (stars > 1)} or more"


class WishCard(BeequipCard):
    """At the left is what it needs, with the same buttons as in the tab Hive. At the right is what you can add to that."""

    WIDTH, SECOND = 902, 441  # of the whole card, and how far the right half is to the right
    ABOUT = QRectF(20, 92, 421, 150)  # the box with the stars
    KEEPS = False
    changing = True

    wanted = Signal(object)  # what it needs to have now
    done = Signal()

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.clicked.connect(self._on_part)
        self.typed.connect(lambda part, text: self._change(BEEQUIPS[self.get("Beequip")].changed(self._texts, part, text)))

    def start(self, name: str, about: About) -> None:
        self.stop_asking(False)
        self.put({"Beequip": name, **dict(about)})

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
        framed(p, QRectF(0, 0, wide, high), "#86939C", "#A8B8C3")
        fill_box(p, QRectF(3, 3, wide - 6, 65), LIGHT)
        write(p, self.get("Beequip"), wide / 2, 36, 38.6, INK, room=800)
        self._draw_stars(p)
        if "bonuses" in tops:
            self._draw_bonuses(p, tops["bonuses"])
        self.deep_button(p, QRectF(20, tops["done"], 421, 58), "done", "Done", 28)
        if self._to_add():
            p.translate(self.SECOND, 0)
            self._draw_to_add(p, self.ABOUT.top())

    def _draw_stars(self, p: QPainter) -> None:
        box, stars = self.ABOUT, stars_in(self.values)
        fill_box(p, box, LIGHT, 18)
        view = QRectF(33, box.top() + 12, 150, 126)
        fill_box(p, view, blend(view, "#75808C", "#8B98A0", down=True), 10)
        found = picture("beequips", self.get("Beequip"))
        put_picture(p, found, view.center(), min(136, 112 * found.width() / found.height()))
        write(p, "Potential:", 198, box.top() + 35, 23, INK, side="left")
        for i in range(5):
            part = QRectF(198 + 45 * i, box.top() + 54, 45, 44)
            on = self.spot(p, f"stars:{i + 1}", part)
            draw_star(p, QPointF(part.center().x() - 2, part.center().y() + 2), 20 if on else 18, INK, i < stars)
        write(p, stars_or_more(stars), 198, box.top() + 121, 20, INK, side="left", room=232)

    # ---------------------------------------------------------- what you do

    @property
    def _texts(self) -> list[str]:
        return list(self.values.get("Modifiers", ()))

    def _change(self, bonuses: list[str], stars: int | None = None) -> None:
        self.wanted.emit(wish(stars_in(self.values) if stars is None else stars, bonuses))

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
