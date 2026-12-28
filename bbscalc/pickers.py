"""The lists to choose from when you fill in the hive yourself: bees, mutations and beequips."""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF

from .cards import INK, LIGHT, Card, blend, fill_box, framed
from .draw import lines_of, picture, put_picture, write
from .facts import BEEQUIPS, MUTATIONS, RARITIES, by_rarity, mutation_colour, rarity


class Picker(Card):
    """A card with a title and things to click on."""

    WIDTH = 693
    TITLE = ""

    def _rows(self) -> float:
        """Where the last row ends."""
        raise NotImplementedError

    def room(self) -> tuple[float, float]:
        return self.WIDTH, self._rows() + 20

    def draw(self, p: QPainter) -> None:
        width, height = self.room()
        framed(p, QRectF(0, 0, width, height), "#86939C", "#A8B8C3")
        fill_box(p, QRectF(3, 3, width - 6, 65), LIGHT)
        write(p, self.TITLE, width / 2 - 20, 36, 38.6, INK, room=width - 160)
        close = QRectF(width - 61, 10, 53, 53)
        fill_box(p, close, "#810E0E", 9)
        fill_box(p, close.adjusted(1, 0, -1, -8), "#FF6355" if self.spot(p, "close", close) else "#FC4B3C", 8)
        write(p, "X", close.center().x(), 33, 42, "#810E0E", "plain")


class BeePicker(Picker):
    """All bees in cells like the ones of the hive, from common to event."""

    TITLE = "Choose a bee"
    ACROSS, WIDE, HIGH, TOP = 7, 95, 113, 84

    def _rows(self) -> float:
        return self.TOP + self.HIGH * -(-len(by_rarity()) // self.ACROSS)

    def draw(self, p: QPainter) -> None:
        super().draw(p)
        for i, bee in enumerate(by_rarity()):
            box = QRectF(14 + self.WIDE * (i % self.ACROSS), self.TOP + self.HIGH * (i // self.ACROSS), self.WIDE, self.HIGH)
            on = self.spot(p, bee, box) or bee == self.get("Bee")
            c, h = QPointF(box.center().x(), box.y() + 41), 76
            for size, colour in ((1.0, "white" if on else "#C9800A"), (0.94, "#F2A50F"), (0.86, RARITIES[rarity(bee)])):
                points = ((-0.33, -0.5), (0.33, -0.5), (0.61, 0), (0.33, 0.5), (-0.33, 0.5), (-0.61, 0))
                p.setPen(QPen(QColor("white"), 3) if on and size == 1.0 else Qt.PenStyle.NoPen)
                p.setBrush(QColor(colour))
                p.drawPolygon(QPolygonF([c + QPointF(x, y) * h * size for x, y in points]))
            put_picture(p, picture("bees", bee), c + QPointF(0, 1), h * 0.62)
            write(p, bee, box.center().x(), box.y() + 95, 19, INK, room=self.WIDE - 6)


class MutationPicker(Picker):
    """All mutations, in the colour that they give the level of the bee."""

    TITLE = "Choose a mutation"

    def _rows(self) -> float:
        return 92 + 58 * 6

    def draw(self, p: QPainter) -> None:
        super().draw(p)
        for i in range(12):
            box = QRectF(20 + 330 * (i % 2), 92 + 58 * (i // 2), 322, 49)
            mutation = MUTATIONS[i] if i < len(MUTATIONS) else None
            if not mutation and not self.get("Mutation"):
                continue
            on = self.spot(p, str(i) if mutation else "none", box)
            fill_box(p, box, "#A5B4BC" if on else "#96A5AD", 8)
            if mutation:
                percent = "%" if mutation.after.startswith("%") else ""
                name = mutation.after.removeprefix("%").strip()
                write(p, name, box.x() + 14, box.center().y(), 26, mutation_colour(name), "bold", "left", room=205, edge="#2B3A33", thick=3.6)
                write(p, f"+{mutation.low:g}-{mutation.high:g}{percent}", box.right() - 12, box.center().y(), 21, "white", "bold", "right")
            else:
                write(p, "No mutation", box.center().x(), box.center().y(), 24, "white", "bold")


class BeequipPicker(Picker):
    """All beequips. The ones that fit the bee come first."""

    TITLE = "Choose a beequip"
    ACROSS, WIDE, HIGH, TOP = 7, 95, 116, 84

    def _groups(self) -> tuple[list[str], list[str]]:
        fitting = [name for name, beequip in BEEQUIPS.items() if beequip.fits(self.values)]
        fitting.sort(key=lambda name: self.get("Bee") not in BEEQUIPS[name].bees)  # made for this bee
        return fitting, [name for name in BEEQUIPS if name not in fitting]

    def _high(self, names: list[str]) -> float:
        return self.HIGH * -(-len(names) // self.ACROSS)

    def _rows(self) -> float:
        fitting, others = self._groups()
        return self.TOP + self._high(fitting) + (44 + self._high(others) if others else 0)

    def draw(self, p: QPainter) -> None:
        super().draw(p)
        fitting, others = self._groups()
        self._draw_group(p, fitting, self.TOP)
        if others:
            y = self.TOP + self._high(fitting)
            write(p, f"These don't fit a {self.get('Bee')} Bee like this one", self.WIDTH / 2, y + 24, 22, INK, room=640)
            p.setOpacity(0.55)
            self._draw_group(p, others, y + 44)
            p.setOpacity(1)

    def _draw_group(self, p: QPainter, names: list[str], top: float) -> None:
        for i, name in enumerate(names):
            box = QRectF(14 + self.WIDE * (i % self.ACROSS), top + self.HIGH * (i // self.ACROSS), self.WIDE, self.HIGH)
            on = self.spot(p, name, box) or name == self.get("Beequip")
            tile = QRectF(box.x() + 13, box.y() + 3, self.WIDE - 26, 69)
            framed(p, tile.adjusted(-2, -2, 2, 2), "white" if on else "#6B7780", blend(tile, "#A07E62", "#6B5A49", down=True), 2)
            put_picture(p, picture("beequips", name), tile.center(), 60)
            lines = lines_of(name, 17, self.WIDE - 4, "title")[:2]
            for j, text in enumerate(lines):
                write(p, text, box.center().x(), box.y() + 86 + 17 * j, 17, INK, room=self.WIDE - 4)
