"""At the top right of the window: a button to log in, and after that the head of your own Roblox character. A click on that shows
who you are, with a button to log out."""
from __future__ import annotations

import base64
import json
import logging

from PySide6.QtCore import QPoint, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import QHBoxLayout, QWidget

from . import icons, theme
from .draw import write
from .roblox import Person
from .widgets import LINE, Button, frame

log = logging.getLogger(__name__)


class _Head(Button):
    """Your character, as big as a button is high."""

    def __init__(self, **more) -> None:
        super().__init__("", "light", "person", **more)
        self.head = QPixmap()

    def sizeHint(self) -> QSize:
        return QSize(44, 44)

    def _draw_front(self, p: QPainter, face: QRectF) -> None:
        if self.head.isNull():
            icons.paint(p, "person", QRectF(face.center().x() - 12, face.center().y() - 12, 24, 24), theme.INK, 2.4)
            return
        inside = QPainterPath()
        inside.addRoundedRect(face.adjusted(1.5, 1.5, -1.5, -1.5), 6, 6)
        p.save()
        p.setClipPath(inside)
        p.drawPixmap(QRectF(face.center().x() - 20, face.bottom() - 41, 40, 40), self.head, QRectF(self.head.rect()))
        p.restore()


class _Card(QWidget):
    """Your names, and the button to log out. It goes away when you click somewhere else."""

    WIDE, TITLE, HIGH = 232, 38, 132

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent, Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint | Qt.WindowType.NoDropShadowWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_NoMouseReplay)  # a click on your picture closes it, and shouldn't open it again
        self.setFixedSize(self.WIDE, self.HIGH)
        self.name = self.username = ""
        self.leave = Button("Log out", "red", "leave", parent=self)
        self.leave.resize(self.leave.sizeHint())
        self.leave.move((self.WIDE - self.leave.width()) // 2, self.HIGH - self.leave.height() - 10)

    def paintEvent(self, _) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        frame(p, QRectF(self.rect()), theme.MENU)
        p.fillRect(QRectF(LINE, LINE, self.WIDE - 2 * LINE, self.TITLE - LINE), QColor(theme.BOX))
        write(p, self.name, self.WIDE / 2, self.TITLE / 2 + 1, 20, theme.INK, room=self.WIDE - 28)
        write(p, f"@{self.username}", self.WIDE / 2, self.TITLE + 20, 16, theme.INK, room=self.WIDE - 28)


class Account(QWidget):
    wanted = Signal()  # you want to log in, or stop with that
    left = Signal()  # you logged out

    def __init__(self) -> None:
        super().__init__()
        self.person: Person | None = None
        self.button = Button("Log in", "light", "person", clicked=lambda: self.wanted.emit())
        self.button.setToolTip("With your Roblox account, on the page of Roblox")
        self.head = _Head(clicked=self._open)
        self.card = _Card(self)
        self.card.leave.clicked.connect(self._leave)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(self.button)
        row.addWidget(self.head)
        self.put(None)

    def put(self, person: Person | None) -> None:
        """Show who is logged in, or the button to do that."""
        self.person = person
        self.wait(False)
        self.button.setVisible(person is None)
        self.head.setVisible(person is not None)
        self.head.head = QPixmap()
        if person:
            self.head.head.loadFromData(person.picture)
            self.card.name, self.card.username = person.name, person.username
            self.head.setToolTip(person.name)
            self.head.setAccessibleName(f"Logged in as {person.name}")
        self.head.update()

    def wait(self, waiting: bool) -> None:
        """The page of Roblox is open in your browser."""
        self.button.change(*("Cancel", "red", "cross") if waiting else ("Log in", "light", "person"))

    def _open(self) -> None:
        self.card.move(self.head.mapToGlobal(QPoint(self.head.width() - self.card.width(), self.head.height() + 6)))
        self.card.show()

    def _leave(self) -> None:
        self.card.hide()
        self.put(None)
        self.left.emit()

    # ---------------------------------------------------------- the next time that the program starts

    def saved(self) -> str:
        if not self.person:
            return "{}"
        return json.dumps(self.person._asdict() | {"picture": base64.b64encode(self.person.picture).decode()}, ensure_ascii=False)

    def load(self, text: str | None) -> None:
        try:
            found = json.loads(text or "{}")
            if found:
                self.put(Person(*(str(found[name]) for name in ("number", "name", "username")), base64.b64decode(found["picture"])))
        except (ValueError, LookupError, TypeError):
            log.exception("Who was logged in couldn't be read")
