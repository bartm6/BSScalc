"""The parts that the window is made of. They look like the ones in the game: frames, buttons, tabs, counters and messages."""
from __future__ import annotations

from PySide6.QtCore import QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPen
from PySide6.QtWidgets import QHBoxLayout, QLineEdit, QPushButton, QSizePolicy, QStackedWidget, QVBoxLayout, QWidget

from . import icons, theme
from .draw import write

LINE = 2  # how thick the lines around things are


def wide_of(text: str, size: float, kind: str = "title") -> float:
    return QFontMetricsF(theme.game_font(kind, 100)).horizontalAdvance(text) * size / 100


def frame(p: QPainter, box: QRectF, fill: str, edge: str = theme.EDGE) -> None:
    """A box with a line around it, like the panel of a bee."""
    p.fillRect(box, QColor(edge))
    p.fillRect(box.adjusted(LINE, LINE, -LINE, -LINE), QColor(fill))


class Panel(QWidget):
    """A framed part of the window."""

    def __init__(self, inside: QWidget | None = None, room: int = 16, fill: str = theme.MENU) -> None:
        super().__init__()
        self._room, self._inside, self._fill = room, inside, fill
        if inside:
            inside.setParent(self)

    def resizeEvent(self, _) -> None:
        if self._inside:
            self._inside.setGeometry(self.rect().adjusted(self._room, self._room, -self._room, -self._room))

    def paintEvent(self, _) -> None:
        frame(QPainter(self), QRectF(self.rect()), self._fill)


class Button(QPushButton):
    """A button with a dark edge at the bottom, like Beequip Case and Sticker Book. It goes down when you press it."""

    LOOKS = {  # the front, with the mouse on it, the edge, the letters and the line around those
        "green": ("#7BE3B3", "#93EFC4", "#59A580", theme.INK, ""),
        "yellow": ("#DFD245", "#EDE15A", "#9A9130", theme.INK, ""),
        "red": ("#FC4B3C", "#FF6355", "#810E0E", "#FFFFFF", "#810E0E"),
    }
    DEEP = 4

    def __init__(self, text: str, look: str, picture: str, **more) -> None:
        super().__init__(text, **more)
        self._look, self._picture = look, picture
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)  # a click shouldn't leave a line around it
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

    def change(self, text: str, look: str, picture: str) -> None:
        self._look, self._picture = look, picture
        self.setText(text)
        self.updateGeometry()
        self.update()

    def sizeHint(self) -> QSize:
        return QSize(round(wide_of(self.text(), 20)) + 62, 44)

    def paintEvent(self, _) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        front, over, edge, ink, around = self.LOOKS[self._look]
        if not self.isEnabled():
            p.setOpacity(0.45)
        down = self.isDown() and self.isEnabled()
        whole = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        face = whole.adjusted(0, self.DEEP - 1 if down else 0, 0, -1 if down else -self.DEEP)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(edge))
        p.drawRoundedRect(whole.adjusted(0, self.DEEP - 1 if down else 0, 0, 0), 7, 7)
        p.setBrush(QColor(over if self.underMouse() and self.isEnabled() else front))
        p.drawRoundedRect(face, 7, 7)
        y = face.center().y()
        spot = QRectF(face.left() + 14, y - 10, 20, 20)
        if around:
            icons.paint(p, self._picture, spot, around, 5)
        icons.paint(p, self._picture, spot, ink, 2.4)
        write(p, self.text(), face.left() + 43, y + 0.5, 20, ink, side="left", edge=around, thick=3)
        if self.hasFocus():
            p.setPen(QPen(QColor(theme.INK), 2))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(whole, 7, 7)


class Notice(QWidget):
    """A red or blue block with white letters, like the messages of the game. It goes away by itself."""

    SECONDS, HIGH = 14, 46

    def __init__(self) -> None:
        super().__init__()
        self.lines: tuple[str, ...] = ()
        self.colour = theme.RED
        self._timer = QTimer(self, singleShot=True, interval=self.SECONDS * 1000)
        self._timer.timeout.connect(self.hide)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        self.setMinimumWidth(120)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.hide()

    def say(self, *lines: str, colour: str = theme.RED, stays: bool = False) -> None:
        """Red is for when something went wrong. With `stays` it's there until something else happens."""
        self.lines, self.colour = tuple(line for line in lines if line), colour
        self.setAccessibleName(" ".join(self.lines))
        self.setToolTip("\n".join(self.lines))
        self.updateGeometry()
        self.update()
        self.show()
        self._timer.stop() if stays else self._timer.start()

    def _sizes(self) -> list[tuple[str, float]]:
        """The first line is a bit bigger when there are two."""
        return list(zip(self.lines, (17, 15) if len(self.lines) > 1 else (19,)))

    def sizeHint(self) -> QSize:
        return QSize(round(max((wide_of(text, size) for text, size in self._sizes()), default=0)) + 36, self.HIGH)

    def mousePressEvent(self, _) -> None:
        self.hide()

    def paintEvent(self, _) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), QColor(self.colour))
        middle = QRectF(self.rect()).center()
        for (text, size), y in zip(self._sizes(), (-9.5, 11) if len(self.lines) > 1 else (1,)):
            write(p, text, middle.x(), middle.y() + y, size, "white", room=self.width() - 20)


class Tabs(QWidget):
    """Names next to each other, like Stats and Use Item: the open one is yellow."""

    changed = Signal(int)

    def __init__(self, names: list[str], size: float, high: int, wide: int = 0) -> None:
        """Without `wide` they share the whole width."""
        super().__init__()
        self.names, self._size, self._wide = names, size, wide
        self.now = 0
        self._over = -1
        self._ring = False  # shows which tab the arrow keys start from
        self.setFixedHeight(high)
        if wide:
            self.setFixedWidth(wide * len(names) + LINE)
        self.setSizePolicy(QSizePolicy.Policy.Fixed if wide else QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setAccessibleName("Tabs")

    def go(self, number: int) -> None:
        if number != self.now and 0 <= number < len(self.names):
            self.now = number
            self.update()
            self.changed.emit(number)

    def place(self, number: int) -> QRectF:
        """Where a tab is, with the lines around it."""
        each = (self.width() - LINE) / len(self.names)
        left, right = round(number * each), round((number + 1) * each)
        return QRectF(left, 0, right - left + LINE, self.height())

    def _at(self, x: float) -> int:
        return next((i for i in range(len(self.names)) if self.place(i).left() <= x < self.place(i).right() - LINE), -1)

    def paintEvent(self, _) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        for i, name in enumerate(self.names):
            box, on = self.place(i), i == self.now
            frame(p, box, theme.YELLOW if on else "#A3964F" if i == self._over else theme.OLIVE)
            write(
                p, name, box.center().x(), box.center().y() + 1, self._size, theme.INK if on else "white", room=box.width() - 20,
                edge="" if on else theme.OLIVE_EDGE, thick=3,
            )  # fmt: skip
            if on and self._ring:
                p.setPen(QPen(QColor(theme.INK), 2, Qt.PenStyle.DotLine))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawRect(box.adjusted(6, 6, -6, -6))

    def mouseMoveEvent(self, event) -> None:
        over = self._at(event.position().x())
        if over != self._over:
            self._over = over
            self.setCursor(Qt.CursorShape.PointingHandCursor if over >= 0 else Qt.CursorShape.ArrowCursor)
            self.update()

    def leaveEvent(self, _) -> None:
        self._over = -1
        self.update()

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.go(self._at(event.position().x()))

    def focusInEvent(self, event) -> None:
        self._ring = event.reason() in (Qt.FocusReason.TabFocusReason, Qt.FocusReason.BacktabFocusReason)
        self.update()

    def focusOutEvent(self, _) -> None:
        self._ring = False
        self.update()

    def keyPressEvent(self, event) -> None:
        step = {Qt.Key.Key_Left: -1, Qt.Key.Key_Right: 1}.get(event.key())
        if step:
            self.go(self.now + step)
        else:
            super().keyPressEvent(event)


class Counter(QWidget):
    """A name and a number, like Honey and Pollen at the top of the game."""

    def __init__(self, name: str) -> None:
        super().__init__()
        self._name, self.value = name, "\u2013"
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

    def put(self, value: str, tip: str = "") -> None:
        self.value = value or "\u2013"
        self.setToolTip(tip)
        self.setAccessibleName(f"{self._name}: {self.value}")
        self.updateGeometry()
        self.update()

    def _field(self) -> float:
        return max(70.0, wide_of(self.value, 20, "bold") + 26)

    def sizeHint(self) -> QSize:
        return QSize(round(wide_of(self._name, 17) + self._field()) + 28, 36)

    def paintEvent(self, _) -> None:
        p, box = QPainter(self), QRectF(self.rect())
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor(theme.EDGE), 1.5))
        p.setBrush(QColor("#EEF5F5"))
        p.drawRoundedRect(box.adjusted(1, 1, -1, -1), 6, 6)
        field = QRectF(box.right() - self._field() - 7, 5, self._field(), box.height() - 10)
        p.fillRect(field, QColor("#6F6D61"))
        write(p, self._name, 10, box.center().y() + 0.5, 17, theme.INK, side="left")
        write(p, self.value, field.left() + 8, field.center().y(), 20, "#FFE280", "bold", "left", edge="#2B2A22", thick=2.6)


class Counters(QWidget):
    """A few of those next to each other."""

    def __init__(self, *names: str) -> None:
        super().__init__()
        self.all = {name: Counter(name) for name in names}
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)
        for one in self.all.values():
            row.addWidget(one)

    def put(self, name: str, value: str, tip: str = "") -> None:
        self.all[name].put(value, tip)


class Search(QWidget):
    """A field to search in."""

    changed = Signal(str)

    def __init__(self, hint: str) -> None:
        super().__init__()
        self.setFixedSize(300, 38)
        self.entry = QLineEdit(self)
        self.entry.setPlaceholderText(hint)
        self.entry.setFont(theme.font(17))
        self.entry.setFrame(False)
        self.entry.setStyleSheet(f"QLineEdit {{ background: transparent; color: {theme.INK}; border: 0; }}")
        self.entry.textChanged.connect(self.changed)
        self.entry.textChanged.connect(lambda _: self.update())
        self.entry.setAccessibleName(hint)
        self.entry.installEventFilter(self)
        self.setFocusProxy(self.entry)

    def eventFilter(self, _, event) -> bool:
        if event.type() in (event.Type.FocusIn, event.Type.FocusOut):
            self.update()
        return False

    def _cross(self) -> QRectF:
        return QRectF(self.width() - 32, self.height() / 2 - 11, 22, 22)

    def resizeEvent(self, _) -> None:
        self.entry.setGeometry(38, 3, self.width() - 74, self.height() - 4)

    def mousePressEvent(self, event) -> None:
        if self.entry.text() and self._cross().adjusted(-8, -8, 8, 8).contains(event.position()):
            self.entry.clear()
        self.entry.setFocus()

    def paintEvent(self, _) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor(theme.INK if self.entry.hasFocus() else theme.EDGE), 2))
        p.setBrush(QColor("white" if self.entry.hasFocus() else "#EEF5F5"))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 6, 6)
        icons.paint(p, "search", QRectF(11, self.height() / 2 - 10, 20, 20), theme.INK, 2.4)
        if self.entry.text():
            icons.paint(p, "cross", self._cross().adjusted(4, 4, -4, -4), theme.INK, 3)


class Section(QWidget):
    """A tab that has tabs of its own. Next to those is what belongs to the open one, such as a field to search in."""

    def __init__(self, *parts: tuple[str, QWidget, QWidget | None]) -> None:
        super().__init__()
        self.tabs = Tabs([name for name, _, _ in parts], 19, 38, 150)
        self.pages = QStackedWidget()
        self._beside = [beside for _, _, beside in parts]
        above = QHBoxLayout()
        above.setSpacing(12)
        above.addWidget(self.tabs)
        above.addStretch(1)
        for _, page, beside in parts:
            self.pages.addWidget(page)
            if beside:
                above.addWidget(beside)
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(12)
        box.addLayout(above)
        box.addWidget(self.pages, 1)
        self.tabs.changed.connect(self._show)
        self._show(0)

    def _show(self, number: int) -> None:
        self.pages.setCurrentIndex(number)
        for i, one in enumerate(self._beside):
            if one:
                one.setVisible(i == number)


class Empty(Panel):
    """A page where nothing is yet. It says what will be there."""

    def __init__(self, words: str) -> None:
        super().__init__()
        self._words = words
        self.setAccessibleName(words)

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        write(p, self._words, self.width() / 2, self.height() / 2, 21, theme.SOFT, room=self.width() - 40)
