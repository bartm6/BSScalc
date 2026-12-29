"""The cards on the right side of the window: a bee, and the beequip that it wears. They look like the panels in the game.

Every size here is measured on a screen with 150% display scaling. fit() makes a card as big as it has to be.
"""
from __future__ import annotations

import math
import re
from typing import NamedTuple

from PySide6.QtCore import QEvent, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPolygonF, QTransform
from PySide6.QtWidgets import QLineEdit, QWidget

from .draw import as_list, combo_box, draw_tag, lines_of, picture, put_picture, round_pen, write
from .facts import BEEQUIPS, Bonus, between, changed, known_mutation
from .theme import game_font
from .widgets import wide_of

INK = "#1B2A35"
LIGHT = "#D2E6F3"  # the boxes of the beequip card


def part_of(text: str) -> float:
    """How full a bar is: '39.8M / 120M' gives 0.33."""
    if text == "Unlimited":
        return 1.0
    size = {"": 1, "K": 1e3, "M": 1e6, "B": 1e9, "T": 1e12, "Q": 1e15}
    found = [float(n.replace(",", "")) * size[unit] for n, unit in re.findall(r"(\d[\d,]*(?:\.\d+)?)\s*([KMBTQ]?)", text)]
    return min(1.0, found[0] / found[1]) if len(found) == 2 and found[1] else 0.0


def blend(box: QRectF, *colours: str, down: bool = False) -> QLinearGradient:
    result = QLinearGradient(box.topLeft(), box.bottomLeft() if down else box.topRight())
    for i, colour in enumerate(colours):
        result.setColorAt(i / max(1, len(colours) - 1), QColor(colour))
    return result


def fill_box(p: QPainter, box: QRectF, fill, round_by: float = 0) -> None:
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(fill if isinstance(fill, QLinearGradient) else QColor(fill))
    p.drawRoundedRect(box, round_by, round_by)


def framed(p: QPainter, box: QRectF, edge: str, fill, width: float = 3) -> None:
    fill_box(p, box, edge)
    fill_box(p, box.adjusted(width, width, -width, -width), fill)


def _hanging(box: QRectF, round_by: float) -> QPainterPath:
    """A box that is only round at the bottom."""
    path = QPainterPath(box.topLeft())
    path.lineTo(box.topRight())
    path.lineTo(box.right(), box.bottom() - round_by)
    path.quadTo(box.bottomRight(), QPointF(box.right() - round_by, box.bottom()))
    path.lineTo(box.left() + round_by, box.bottom())
    path.quadTo(box.bottomLeft(), QPointF(box.left(), box.bottom() - round_by))
    path.closeSubpath()
    return path


class Card(QWidget):
    """Draws itself, and tells which part you clicked. The parts are named while drawing, with spot()."""

    clicked = Signal(str)
    typed = Signal(str, str)  # the part and the new text

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.values: dict = {}
        self._k = 1.0
        self._spots: list[tuple[str, QPolygonF]] = []
        self._mouse: QPointF | None = None
        self._again = QTimer(self)  # a button to change an amount goes on while you hold it
        self._again.timeout.connect(self._click_again)
        self._held = ""
        self._entry: QLineEdit | None = None
        self._asked = ""  # the part that you type a text for
        self.setMouseTracking(True)
        self.hide()

    def put(self, values: dict) -> None:
        self.values = values
        self.update()

    def get(self, name: str) -> str:
        return str(self.values.get(name, ""))

    # ---------------------------------------------------------- for the kinds of cards below

    def room(self) -> tuple[float, float]:
        """Width and height at 150%."""
        raise NotImplementedError

    def draw(self, p: QPainter) -> None:
        raise NotImplementedError

    def spot(self, p: QPainter, name: str, box: QRectF) -> bool:
        """Make a part clickable. Tells whether the mouse is on it."""
        shape = p.transform().map(QPolygonF(box))
        self._spots.append((name, shape))
        return self._mouse is not None and self._part_at(self._mouse) == name

    def stepper(self, p: QPainter, box: QRectF, name: str, text: str, typing: bool = True) -> None:
        """A value with a button on both sides to make it lower or higher. A click on the value itself also works."""
        wide = 36
        for sign, x in (("-", box.left()), ("+", box.right() - wide)):
            button = QRectF(x, box.y(), wide, box.height())
            on = self.spot(p, f"{sign}{name}", button)
            framed(p, button, "#615833", "#FFF3A8" if on else "#FFE85D")
            write(p, "\u2212" if sign == "-" else "+", button.center().x(), button.center().y(), 32, INK, "bold")
        middle = box.adjusted(wide - 3, 0, 3 - wide, 0)
        on = self.spot(p, f"{'type:' if typing else ''}{name}", middle)
        framed(p, middle, "#706847", "#A3964F" if on else "#8F8343")
        write(p, text, box.center().x(), box.center().y(), 29, "white", room=middle.width() - 10, edge="#E03A3620", thick=3.4)

    def small_button(self, p: QPainter, box: QRectF, name: str, sign: str, colours: tuple[str, str], works: bool = True) -> None:
        """One with only a sign on it. When it doesn't do anything now, it's hard to see."""
        on = self.spot(p, name if works else "", box)
        p.save()
        p.setOpacity(1 if works else 0.35)
        fill_box(p, box, colours[1] if on and works else colours[0], 6)
        write(p, sign, box.center().x(), box.center().y(), 25, "white", "bold")
        p.restore()

    def button(self, p: QPainter, box: QRectF, name: str, text: str, colours=("#8F8343", "#A3964F"), size: float = 27) -> None:
        on = self.spot(p, name, box)
        framed(p, box, "#706847", colours[1] if on else colours[0])
        write(p, text, box.center().x(), box.center().y(), size, "white", room=box.width() - 16, edge="#D03A3620", thick=3.2)

    def ask(self, name: str, text: str, size: float = 27) -> None:
        """Type a new text in the place of a part. Enter keeps it and Esc doesn't."""
        self.stop_asking()
        shape = next((s for n, s in self._spots if n == name), None)
        if shape is None:
            return
        entry = self._entry = QLineEdit(text, self)
        self._asked = name
        entry.setFont(game_font("bold", size * self._k))
        entry.setAlignment(Qt.AlignmentFlag.AlignCenter)
        entry.setStyleSheet("QLineEdit { background: white; color: #1B2A35; border: 2px solid #1B2A35; padding: 0; min-height: 0; }")
        entry.setGeometry(shape.boundingRect().toAlignedRect())
        entry.returnPressed.connect(self.stop_asking)
        entry.installEventFilter(self)
        entry.selectAll()
        entry.show()
        entry.setFocus()

    def stop_asking(self, keep: bool = True) -> None:
        """Take away the text field, and use what is in it."""
        entry, self._entry = self._entry, None
        if entry:
            self.setFocus()  # otherwise a button at the bottom of the window gets it
            entry.hide()
            entry.deleteLater()
            if keep:
                self.typed.emit(self._asked, entry.text().strip())

    def eventFilter(self, entry, event) -> bool:
        if entry is self._entry and event.type() == QEvent.Type.KeyPress and event.key() == Qt.Key.Key_Escape:
            self.stop_asking(False)
            return True
        if entry is self._entry and event.type() == QEvent.Type.FocusOut:  # you clicked somewhere else
            self.stop_asking()
        return False

    # ---------------------------------------------------------- size, drawing and the mouse

    def fit(self, k: float, x: float, y: float) -> None:
        self._k = k
        width, height = self.room()
        self.setGeometry(round(x), round(y), math.ceil(width * k), math.ceil(height * k))
        self.update()

    def paintEvent(self, _) -> None:
        p = QPainter(self)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        p.scale(self._k, self._k)
        self._spots.clear()
        self.draw(p)

    def _part_at(self, place: QPointF) -> str:
        return next((name for name, shape in reversed(self._spots) if shape.containsPoint(place, Qt.FillRule.OddEvenFill)), "")

    def mouseMoveEvent(self, event) -> None:
        before = self._part_at(self._mouse) if self._mouse else ""
        self._mouse = event.position()
        part = self._part_at(self._mouse)
        if part != before:
            self.setCursor(Qt.CursorShape.PointingHandCursor if part else Qt.CursorShape.ArrowCursor)
            self.update()

    def leaveEvent(self, _) -> None:
        self._mouse = None
        self.update()

    def mousePressEvent(self, event) -> None:
        self.setFocus()
        part = self._part_at(event.position())
        if part and event.button() == Qt.MouseButton.LeftButton:
            if part[0] in "+-":
                self._held = part
                self._again.start(420)
            self.clicked.emit(part)

    def mouseReleaseEvent(self, _) -> None:
        self._again.stop()

    def _click_again(self) -> None:
        if self._held in (name for name, _ in self._spots):
            self._again.start(70)
            self.clicked.emit(self._held)
        else:
            self._again.stop()


class BeeCard(Card):
    """A bee with its bond, or with everything that you can change."""

    PANEL = QRectF(228, 0, 465, 487)  # the tags hang on its left side
    MUTATION = QTransform().translate(135, 140).rotate(-3.5)  # the middle of the top of each tag
    BEEQUIP = QTransform().translate(123, 306).rotate(-4.6)
    TABS = 442  # where those start
    LINE = "#615833"
    KINDS = {
        "Common": "#C08A3E", "Rare": "#F4F4F4", "Epic": "#FFE93B", "Legendary": "#7DF3F3", "Mythic": "#C3ADFF", "Event": "#A8EC79",
    }  # fmt: skip

    changing = False

    def _combos(self) -> list[tuple[str, list[str]]]:
        return self.values.get("Combos", [])

    def room(self) -> tuple[float, float]:
        combos = sum(combo_box(None, 0, 0, *combo)[1] + 10 for combo in self._combos())
        return self.PANEL.right() + 1, self.PANEL.bottom() + 1 + combos

    def draw(self, p: QPainter) -> None:
        get, x, panel = self.get, self.PANEL.x(), self.PANEL
        framed(p, panel, self.LINE, "#FFEA6D")
        fill_box(p, QRectF(x, 61, 465, 159), self.LINE)
        fill_box(p, QRectF(x + 64, 0, 3, 64), self.LINE)
        fill_box(p, QRectF(x + 67, 3, 395, 58), "#FFE85D")
        close = QRectF(x + 3, 3, 61, 58)
        fill_box(p, close, "#EE5046" if self.spot(p, "close", close) else "#E03E34")
        write(p, "X", x + 34, 33, 33, "#313F49")
        write(p, f"{get('Bee')} Bee (Lvl {get('Level')})", x + 264, 32, 47, INK, room=383)

        view = QRectF(x + 3, 64, 459, 153)
        fill_box(p, view, "#292822")
        p.save()
        p.setClipRect(view)
        model = f"Gifted {get('Bee')}" if self.values.get("Gifted") else get("Bee")
        put_picture(p, picture("models", model), QPointF(x + 223, 145), 242)
        p.restore()

        self._draw_kind(p, QRectF(x + 14, 228, 437, 42), get("Type"))
        self._draw_changes(p) if self.changing else self._draw_bond(p)
        for tab, left, on in (("stats", x + 3, not self.changing), ("change", x + 232, self.changing)):
            box = QRectF(left, self.TABS, 228 if tab == "stats" else 230, 42)
            over = self.spot(p, tab, box)
            fill_box(p, box, "#FFEA6D" if on else "#A3964F" if over else "#8F8343")
            words = "Stats" if tab == "stats" else "Edit"
            write(p, words, box.center().x(), box.center().y(), 29, INK if on else "white", edge="" if on else "#D03A3620", thick=3)
        fill_box(p, QRectF(x, self.TABS - 3, 465, 3), self.LINE)
        fill_box(p, QRectF(x + 231, self.TABS - 3, 3, 47), self.LINE)

        if get("Mutation"):
            self._draw_mutation(p, get("Mutation"))
        elif self.changing:
            self._draw_open_tag(p, self.MUTATION, QRectF(-128, -36, 256, 74), "mutation", "+ Mutation")
        if get("Beequip"):
            self._draw_beequip(p, get("Beequip"))
        elif self.changing:
            self._draw_open_tag(p, self.BEEQUIP, QRectF(-108, -24, 216, 74), "beequip", "+ Beequip")
        y = panel.bottom() + 11
        for title, texts in self._combos():
            wide, high = combo_box(None, 0, 0, title, texts)
            combo_box(p, x + 232 - wide / 2, y, title, texts)
            y += high + 10

    def _row(self, y: float) -> QRectF:
        return QRectF(self.PANEL.x() + 144, y, 307, 44)

    def _draw_bond(self, p: QPainter) -> None:
        box = self._row(333)
        write(p, "Bond:", box.x() - 9, box.center().y(), 31, "#313F49", side="right", room=120)
        framed(p, box, "#2C4A38", "#674C66")
        fill_box(p, QRectF(box.x() + 3, box.y() + 3, 301 * part_of(self.get("Bond")), box.height() - 6), "#EF9BF9")
        text = self.get("Bond") or "\u2013"  # only the macro knows it
        write(p, text, box.center().x(), box.center().y(), 30, "white", "bold", room=290, edge="#E0303540", thick=4)

    def _draw_changes(self, p: QPainter) -> None:
        """The mutation and the beequip are on the tags at the left."""
        level, gifted, is_gifted = self._row(277), self._row(323), bool(self.values.get("Gifted"))
        for name, row in (("Level", level), ("Gifted", gifted)):
            write(p, f"{name}:", row.x() - 9, row.center().y(), 30, "#313F49", side="right", room=122)
        self.stepper(p, level, "level", self.get("Level"))
        self.button(p, gifted, "gifted", "Yes" if is_gifted else "No", ("#C58A1D", "#D79B2C") if is_gifted else ("#8F8343", "#A3964F"), 29)
        x, y = self.PANEL.x(), 381
        self.button(p, QRectF(x + 14, y, 214, 46), "other", "Another bee")
        self.button(p, QRectF(x + 237, y, 214, 46), "remove", "Take it out", ("#A8473C", "#BE564A"))

    def _draw_kind(self, p: QPainter, box: QRectF, kind: str) -> None:
        """How rare the bee is and its colour, such as Red Mythic."""
        if "Red" in kind:
            colours, edge = ("#E26E55", "#DE7158", "#CF6157", "#C34D5B", "#D65650", "#E3654F"), "#8F4640"
        elif "Blue" in kind:
            colours, edge = ("#5C93E6", "#5C99E8", "#5583D6", "#4F6BC6", "#5480DA", "#5B93E8"), "#3E5A92"
        elif "Event" in kind:
            colours, edge = ("#C5BEB3", "#B2C8B5", "#A1B9BA", "#939FAE", "#A897A8", "#BAB0A9", "#C0C0B0"), "#8B8F8C"
        else:
            colours, edge = ("#BFC3C5", "#BFC3C5"), "#8A8E90"
        framed(p, box, edge, blend(box, *colours))
        colour = next((c for word, c in self.KINDS.items() if word in kind), "#F4F4F4")
        write(p, kind, box.center().x(), box.center().y(), 30, colour, room=400, edge="#D0302C30", thick=4)

    def _draw_open_tag(self, p: QPainter, place: QTransform, box: QRectF, name: str, text: str) -> None:
        """Where a tag can come."""
        p.save()
        p.setTransform(place, True)
        on = self.spot(p, name, box)
        pen = p.pen()
        pen.setColor(QColor("#7C8579" if not on else INK))
        pen.setWidthF(3)
        pen.setStyle(Qt.PenStyle.DashLine)
        p.setPen(pen)
        p.setBrush(QColor("#FFF6CC" if on else "#FAF7EA"))
        p.drawRoundedRect(box, 8, 8)
        write(p, text, box.center().x(), box.center().y(), 32, INK if on else "#5E6A60", "code", room=box.width() - 24)
        p.restore()

    def _draw_mutation(self, p: QPainter, mutation: str) -> None:
        p.save()
        p.setTransform(self.MUTATION, True)
        if self.changing:
            self.spot(p, "mutation", QRectF(-131, -38, 262, 148))
        p.fillPath(_hanging(QRectF(-128, 37, 256, 73), 24), QColor("#276339"))
        fill_box(p, QRectF(-131, -38, 262, 76), "#43FF57")
        self._draw_radiation(p, QPointF(-99, 0), 16)
        write(p, "MUTATION", -78, 0, 33, "#101A12", "plain", "left", spacing=5.6)
        lines, words = [""], mutation.split()
        for word in words:  # two lines, like in the game
            if lines[-1] and len(lines[-1]) + len(word) > 13 and len(lines) < 2:
                lines.append("")
            lines[-1] = f"{lines[-1]} {word}".strip()
        for i, text in enumerate(lines):
            y = 73.5 + (i - (len(lines) - 1) / 2) * 36
            write(p, text, 0, y, 36.5, "#43FF57", "code", room=160 if self.changing else 240, edge="#144C1A", thick=3.6)
        if self.changing:
            known = known_mutation(mutation, int(self.values["Level"]))
            for name, sign, x in (("-mutation", "\u2212", -119), ("+mutation", "+", 84)):
                works = changed(mutation, known, 1 if name[0] == "+" else -1) != mutation
                self.small_button(p, QRectF(x, 56, 35, 35), name, sign, ("#3E8A55", "#52A76B"), works)
        p.restore()

    @staticmethod
    def _draw_radiation(p: QPainter, middle: QPointF, r: float) -> None:
        fill_box(p, QRectF(middle.x() - r, middle.y() - r, 2 * r, 2 * r), "#F7931E", r)
        p.setBrush(QColor("white"))
        around = QRectF(middle.x() - r * 0.82, middle.y() - r * 0.82, r * 1.64, r * 1.64)
        for angle in (0, 120, 240):
            p.drawPie(around, angle * 16, 60 * 16)
        p.setBrush(QColor("#F7931E"))
        p.drawEllipse(middle, r * 0.27, r * 0.27)
        p.setBrush(QColor("white"))
        p.drawEllipse(middle, r * 0.15, r * 0.15)

    def _draw_beequip(self, p: QPainter, name: str) -> None:
        p.save()
        p.setTransform(self.BEEQUIP, True)
        self.spot(p, "show", QRectF(-111, -24, 222, 193))
        body = QRectF(-104, 22, 208, 147)
        p.fillPath(_hanging(body, 22), blend(body, "#A07E62", "#50463B", down=True))
        fill_box(p, QRectF(-111, -24, 222, 47), "#DFC185")
        write(p, "Beequip", 0, -1, 41.5, "#1E2A33", "code")
        if not put_picture(p, picture("beequips", name), QPointF(2, 94), 120):
            write(p, name, 0, 94, 26, "white", "bold", room=190)
        p.restore()


def written(bonus: str) -> tuple[str, str, float, float, float]:
    """How the game writes a bonus: its colour, the edge, the size, the middle of the first line and from line to line.

    What helps the bee itself is green, what costs something is red, and a [Hive Bonus] is yellow and a bit smaller.
    """
    for_all = bonus.startswith("[Hive Bonus]")
    if bonus.removeprefix("[Hive Bonus]").strip().startswith(("-", "x0")):
        colours = ("#FFC4BC", "#6E2C26")
    else:
        colours = ("#FFEC89", "#7E7445") if for_all else ("#C5FFCA", "#2D503B")
    return (*colours, 22.0, 18.2, 27.0) if for_all else (*colours, 26.8, 19.5, 33.0)


def ink(bonus: Bonus) -> tuple[str, str]:
    """The same colours for something that a beequip can have."""
    if bonus.costs:
        return "#FFC4BC", "#6E2C26"
    return ("#FFEC89", "#6E6335") if bonus.for_all else ("#C5FFCA", "#2D503B")


def chance_room(bonus: Bonus, size: float) -> float:
    """How much room draw_chance() needs."""
    if not bonus.chance[1]:
        return size * 1.6
    return 0 if bonus.always else wide_of(f"{between(*bonus.chance)}%", size, "bold") + size * 0.55


def draw_chance(p: QPainter, bonus: Bonus, right: float, y: float, size: float) -> None:
    """The chance that a beequip has this bonus, or the wax that you need for it. Nothing when it always has it."""
    if not bonus.chance[1]:
        put_picture(p, picture("rewards", "Caustic Wax" if bonus.caustic else "Soft Wax"), QPointF(right - size * 0.6, y), size * 1.27)
    elif not bonus.always:
        write(p, f"{between(*bonus.chance)}%", right, y, size, "white", "bold", "right", edge="#4A555C", thick=size * 0.16)


def row_about(p: QPainter, box: QRectF, name: str, value: str) -> None:
    """The level, color or limit of a beequip. A color has that color behind it."""
    paint = {"Red": "#FC482F", "Blue": "#3F8EEA"}.get(value) if name == "Color" else None
    fill_box(p, box, paint or "#B4C5D0", 6)
    middle, more = box.center().y(), {"edge": INK, "thick": 3.4} if paint else {}
    write(p, f"{name}:", box.left() + 6, middle, 22.8, INK, side="left")
    write(p, value, box.left() + 82, middle, 23.5 if len(value) < 3 else 20.5, "white" if paint else INK, side="left", room=box.width() - 86, **more)


class Row(NamedTuple):
    """A bonus on the card of a beequip."""

    text: str
    lines: list[str]
    high: float
    known: Bonus | None = None  # what is known about it
    room: float = 0  # for the text
    buttons: str = ""  # to change it: "-", "+" and "x"


class BeequipCard(Card):
    """A beequip. While you change it, there are buttons to change its bonuses and to add the ones that it can have."""

    WIDTH = 461
    changing = False

    @property
    def _known(self) -> tuple[Bonus, ...]:
        """Everything that this beequip can have."""
        known = BEEQUIPS.get(self.get("Beequip"))
        return known.bonuses if known else ()

    def _bonuses(self) -> list[Row]:
        known, found = BEEQUIPS.get(self.get("Beequip")), []
        for text in map(str, as_list(self.values.get("Modifiers"))):
            bonus, (_, _, size, _, step), buttons = known and known.bonus(text), written(text), ""
            if self.changing:  # what it always has can't be removed
                buttons = "x" * (not (bonus and bonus.always)) + "-+" * ("Ability: " not in text or bool(bonus and bonus.one_of))
            room = 370 - 34 * len(buttons)
            lines = lines_of(text, size, room - 34 * bool(bonus and bonus.only_caustic))
            found.append(Row(text, lines, 39.0 + (step if self.changing else 39.0) * (len(lines) - 1), bonus, room, buttons))
        return found

    def _to_add(self) -> list[tuple[int, Row]]:
        """What it can have but doesn't have yet, with the number in the list."""
        if not self.changing:
            return []
        have, found = [row.known for row in self._bonuses()], []
        for i, bonus in enumerate(self._known):
            if bonus not in have:
                room, text = 330 - chance_room(bonus, 19), bonus.possible
                lines = [text] if wide_of(text, 18, "bold") <= room else lines_of(text, 20, room)
                found.append((i, Row(text, lines, 33.0 + 24 * (len(lines) - 1), bonus, room)))
        return found

    def _tops(self) -> dict[str, float]:
        """Where each box starts. A box without anything to show isn't there."""
        tops, y = {}, 92.0
        tops["about"], y = y, y + (240 if self.values.get("BeequipTag") else 192) + 24
        if self.values.get("OnlyFor"):
            tops["only"], y = y, y + 64 + 48.6 * ((len(self.values["OnlyFor"]) - 1) // 6) + 24
        elif self.values.get("Needs"):
            tops["needs"], y = y, y + 58 + 24
        if self.values.get("Modifiers"):
            tops["bonuses"], y = y, y + 21 + sum(row.high + 6.4 for row in self._bonuses()) + 24
        if to_add := self._to_add():
            tops["add"], y = y, y + 58 + sum(row.high + 4 for _, row in to_add) + 24
        if "Waxes" in self.values:
            tops["waxes"], y = y, y + 145 + 24
        if self.changing:
            tops["buttons"], y = y - 4, y + 46 + 20
        tops["end"] = y
        return tops

    def room(self) -> tuple[float, float]:
        return self.WIDTH, self._tops()["end"]

    def draw(self, p: QPainter) -> None:
        get, tops = self.get, self._tops()
        framed(p, QRectF(0, 0, self.WIDTH, tops["end"]), "#86939C", "#A8B8C3")
        fill_box(p, QRectF(3, 3, self.WIDTH - 6, 65), LIGHT)
        write(p, get("Beequip"), 199, 36, 38.6, INK, room=370)
        close = QRectF(400, 10, 53, 53)
        fill_box(p, close, "#810E0E", 9)
        fill_box(p, close.adjusted(1, 0, -1, -8), "#FF6355" if self.spot(p, "close", close) else "#FC4B3C", 8)
        write(p, "X", 426.5, 33, 42, "#810E0E", "plain")
        self._draw_about(p, tops["about"])
        if "only" in tops:
            self._draw_only_for(p, tops["only"])
        if "needs" in tops:
            fill_box(p, QRectF(20, tops["needs"], 421, 58), "#8F9DA5", 18)
            write(p, f"\u2022 {get('Needs')}", 35, tops["needs"] + 29, 22.2, INK, side="left", room=390)
        if "bonuses" in tops:
            self._draw_bonuses(p, tops["bonuses"])
        if "add" in tops:
            self._draw_to_add(p, tops["add"])
        if "waxes" in tops:
            self._draw_waxes(p, tops["waxes"])
        if "buttons" in tops:
            self.button(p, QRectF(20, tops["buttons"], 206, 46), "beequip", "Another beequip", ("#6F7F8A", "#80919C"))
            self.button(p, QRectF(235, tops["buttons"], 206, 46), "off", "Take it off", ("#A8473C", "#BE564A"))

    def _draw_about(self, p: QPainter, y: float) -> None:
        get = self.get
        fill_box(p, QRectF(20, y, 421, 240 if get("BeequipTag") else 192), LIGHT, 18)
        view = QRectF(33, y + 13, 210, 167)
        fill_box(p, view, blend(view, "#75808C", "#8B98A0", down=True), 10)
        put_picture(p, picture("beequips", get("Beequip")), view.center(), 146)
        for i, (name, value) in enumerate((("Level", get("BeequipLevel")), ("Color", get("BeequipColor")), ("Limit", get("BeequipLimit")))):
            row_about(p, QRectF(260, y + 15 + 43.4 * i, 166, 34), name, value)
        middle = y + 32 + 43.4 * 3
        fill_box(p, QRectF(260, middle - 17, 166, 34), "#B4C5D0", 6)
        write(p, "Potential:", 266, middle, 20.5, INK, side="left", room=85)
        stars = int((re.match(r"\d", get("Potential")) or ["0"])[0])
        for i in range(5 if get("Potential") else 0):
            box = QRectF(360.5 + 12.9 * i, middle - 17, 12.9, 34)
            over = self.changing and self.spot(p, f"stars:{i + 1}", box)
            self._draw_star(p, QPointF(367 + 12.9 * i, middle + 2), 7.4 if over else 6.6, i < stars)
        if get("BeequipTag"):
            draw_tag(p, QPointF(32, y + 190), get("BeequipTag"))

    def _draw_only_for(self, p: QPainter, y: float) -> None:
        bees = self.values["OnlyFor"]
        fill_box(p, QRectF(20, y, 421, 64 + 48.6 * ((len(bees) - 1) // 6)), "#8F9DA5", 18)
        write(p, "Only For:", 35, y + 32, 22.2, INK, side="left")
        for i, bee in enumerate(bees):
            x, down = 140 + 48.6 * (i % 6), y + 12.5 + 48.6 * (i // 6)
            if not put_picture(p, picture("faces", bee), QPointF(x + 19.5, down + 19.5), 39):
                fill_box(p, QRectF(x, down, 39, 39), "#B4C5D0", 3)
                write(p, bee, x + 19.5, down + 19.5, 18, INK, room=36)

    def _draw_bonuses(self, p: QPainter, y: float) -> None:
        rows = self._bonuses()
        fill_box(p, QRectF(20, y, 421, 21 + sum(row.high + 6.4 for row in rows)), LIGHT, 18)
        top = y + 14
        for i, row in enumerate(rows):
            stripe = QRectF(35, top, 391, row.high)
            if i:
                fill_box(p, QRectF(42, top - 8, 377, 10), "#96A5AD")
            on = self.changing and "Ability: " not in row.text and self.spot(p, f"type:bonus:{i}", stripe)
            fill_box(p, stripe, "#A5B4BC" if on else "#96A5AD", 7)
            colour, edge, size, first, step = written(row.text)
            for j, text in enumerate(row.lines):
                write(p, text, 47, top + first + step * j, size, colour, "bold", "left", room=row.room, edge=edge, thick=3.2)
            if row.known and row.known.only_caustic:
                middle = QPointF(47 + min(row.room, wide_of(row.lines[-1], size, "bold")) + 20, top + first + step * (len(row.lines) - 1))
                put_picture(p, picture("rewards", "Caustic Wax"), middle, 27)
            for button, x in zip(reversed(row.buttons), (390, 356, 322)):
                box = QRectF(x, stripe.center().y() - 15, 31, 30)
                if button == "x":
                    self.small_button(p, box, f"drop:{i}", "\u00d7", ("#A8473C", "#BE564A"))
                else:
                    works = changed(row.text, row.known, 1 if button == "+" else -1) != row.text
                    self.small_button(p, box, f"{button}bonus:{i}", button.replace("-", "\u2212"), ("#6F7F8A", "#80919C"), works)
            top += row.high + 6.4

    def _draw_to_add(self, p: QPainter, y: float) -> None:
        """In the same way as in Collectables > Beequips."""
        rows = self._to_add()
        fill_box(p, QRectF(20, y, 421, 58 + sum(row.high + 4 for _, row in rows)), LIGHT, 18)
        write(p, "Click a bonus to add it:", 42, y + 26, 21, INK, side="left")
        top = y + 48
        for i, row in rows:
            stripe = QRectF(35, top, 391, row.high)
            on, (colour, edge), middle = self.spot(p, f"add:{i}", stripe), ink(row.known), stripe.center().y()
            fill_box(p, stripe, "#A5B4BC" if on else "#96A5AD", 7)
            for j, text in enumerate(row.lines):
                write(p, text, 47, middle + 24 * (j - (len(row.lines) - 1) / 2), 20, colour, "bold", "left", room=row.room, edge=edge, thick=3)
            draw_chance(p, row.known, 382, middle, 19)
            write(p, "+", 405.5, middle, 25, "white" if on else "#E4EBEF", "bold")
            top += row.high + 4

    def _draw_waxes(self, p: QPainter, y: float) -> None:
        fill_box(p, QRectF(20, y, 421, 145), LIGHT, 18)
        write(p, f"Waxes Used: {self.get('Waxes')}", 42, y + 26, 22.2, INK, side="left", room=380)
        waxes = [str(wax).split(", ") for wax in as_list(self.values.get("WaxKinds"), "\n")]
        for i, x in enumerate((36, 117, 198, 276, 354)):
            slot = QRectF(x, y + 57, 69, 73)
            fill_box(p, slot, blend(slot, "#75808C", "#8B98A0", down=True), 12)
            if i < len(waxes):
                put_picture(p, picture("rewards", waxes[i][0]), QPointF(x + 32, y + 57 + 35.5), 60)
                self._draw_mark(p, slot.topLeft(), len(waxes[i]) == 1)

    @staticmethod
    def _draw_mark(p: QPainter, corner: QPointF, worked: bool) -> None:
        """Whether a wax worked: a green check or a red cross."""
        lines = [[(43, 51), (53, 63), (67, 39)]] if worked else [[(46, 43), (64, 63)], [(64, 43), (46, 63)]]
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(round_pen("#20B60E" if worked else "#E3362A", 7.5))
        for line in lines:
            p.drawPolyline(QPolygonF([corner + QPointF(x, y) for x, y in line]))

    @staticmethod
    def _draw_star(p: QPainter, middle: QPointF, r: float, full: bool) -> None:
        points = [
            middle + QPointF(math.sin(i * math.pi / 5), -math.cos(i * math.pi / 5)) * (r if i % 2 == 0 else r * 0.42) for i in range(10)
        ]
        p.setPen(QColor(INK) if not full else Qt.PenStyle.NoPen)
        p.setBrush(QColor(INK) if full else Qt.BrushStyle.NoBrush)
        p.drawPolygon(QPolygonF(points))
