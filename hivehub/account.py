"""At the top right of the window: a button to log in, and after that the head of your own Roblox character. A click on that shows
who you are, with a button to log out."""
from __future__ import annotations

import base64
import json
import logging

from PySide6.QtCore import QEvent, QPoint, QRect, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import QApplication, QHBoxLayout, QWidget

from . import icons, safe, theme
from .draw import write
from .roblox import Person
from .widgets import LINE, Button, frame

log = logging.getLogger(__name__)


class _LogIn(Button):
    """After a click it fades for 3 seconds, and counts those where its icon was. By then the page of Roblox is open."""

    WAIT = 3

    def __init__(self, **more) -> None:
        super().__init__("Log in", "light", "person", **more)
        self.left = 0  # seconds until you can click again
        self._clock = QTimer(self, interval=1000)
        self._clock.timeout.connect(self._count)
        self.clicked.connect(self._cool_down)

    def _cool_down(self) -> None:
        self.left = self.WAIT
        self.setEnabled(False)
        self._clock.start()

    def _count(self) -> None:
        self.left -= 1
        if not self.left:
            self._clock.stop()
            self.setEnabled(True)
        self.update()

    def _draw_icon(self, p: QPainter, spot: QRectF, ink: str, around: str) -> None:
        if self.left:
            write(p, str(self.left), spot.center().x(), spot.center().y() + 0.5, 20, ink)
        else:
            super()._draw_icon(p, spot, ink, around)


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
    """Your names, and the button to log out. It hangs below your picture, and goes away when you click somewhere else. It's a part
    of the window, because Windows closes a real popup by itself, and then a second click on your picture could open it again."""

    WIDE, TITLE, HIGH = 232, 38, 132

    def __init__(self, head: QWidget) -> None:
        super().__init__()
        self._head = head
        self.setFixedSize(self.WIDE, self.HIGH)
        self.name = self.username = ""
        self.leave = Button("Log out", "red", "leave", parent=self)
        self.leave.resize(self.leave.sizeHint())
        self.leave.move((self.WIDE - self.leave.width()) // 2, self.HIGH - self.leave.height() - 10)
        self.hide()

    def turn(self) -> None:
        """Open it, or close it when it's open."""
        if self.isVisible():
            self.hide()
            return
        window = self._head.window()
        self.setParent(window)
        self.move(self._head.mapTo(window, QPoint(self._head.width() - self.width(), self._head.height() + 6)))
        self.show()
        self.raise_()
        QApplication.instance().installEventFilter(self)

    def hideEvent(self, _) -> None:
        QApplication.instance().removeEventFilter(self)

    def eventFilter(self, one, event) -> bool:
        """What happens in the rest of the program while it's open."""
        kind = event.type()
        if kind == QEvent.Type.MouseButtonPress:
            place = event.globalPosition().toPoint()
            if not any(QRect(own.mapToGlobal(QPoint()), own.size()).contains(place) for own in (self, self._head)):
                self.hide()
        elif kind == QEvent.Type.KeyPress and event.key() == Qt.Key.Key_Escape:
            self.hide()
            return True
        elif kind in (QEvent.Type.Resize, QEvent.Type.WindowDeactivate) and one is self.window():
            self.hide()
        return False

    def paintEvent(self, _) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        frame(p, QRectF(self.rect()), theme.MENU)
        p.fillRect(QRectF(LINE, LINE, self.WIDE - 2 * LINE, self.TITLE - LINE), QColor(theme.BOX))
        write(p, self.name, self.WIDE / 2, self.TITLE / 2 + 1, 20, theme.INK, room=self.WIDE - 28)
        write(p, f"@{self.username}", self.WIDE / 2, self.TITLE + 20, 16, theme.INK, room=self.WIDE - 28)


class Account(QWidget):
    wanted = Signal()  # you want to log in
    left = Signal(object)  # you logged out, and this is who you were
    changed = Signal(object)  # who is logged in now, or None. Also when only their picture is another one

    def __init__(self) -> None:
        super().__init__()
        self.person: Person | None = None
        self.button = _LogIn(clicked=lambda: self.wanted.emit())
        self.head = _Head(clicked=lambda: self.card.turn())
        self.card = _Card(self.head)
        self.card.leave.clicked.connect(self._leave)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(self.button)
        row.addWidget(self.head)
        self.put(None)

    def put(self, person: Person | None) -> None:
        """Show who is logged in, or the button to do that."""
        self.person = person
        self.button.setVisible(person is None)
        self.head.setVisible(person is not None)
        self.head.head = QPixmap()
        if person:
            self.head.head.loadFromData(person.picture)
            self.card.name, self.card.username = person.name, person.username
            self.head.setAccessibleName(f"Logged in as {person.name}")
        self.head.update()
        self.changed.emit(person)

    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        if event.type() == QEvent.Type.EnabledChange:  # Inspect hive started
            self.card.hide()

    def _leave(self) -> None:
        person = self.person
        self.card.hide()
        self.put(None)
        self.left.emit(person)

    # ---------------------------------------------------------- the next time that the program starts

    def saved(self) -> str:
        if not self.person:
            return "{}"
        pictures = {name: base64.b64encode(getattr(self.person, name)).decode() for name in ("picture", "avatar")}
        return json.dumps(self.person._asdict() | pictures | {"key": safe.lock(self.person.key)}, ensure_ascii=False)

    def load(self, text: str | None) -> None:
        try:
            found = json.loads(text or "{}")
            if found:
                names = [str(found[name]) for name in ("number", "name", "username")]
                avatar, shown = base64.b64decode(found.get("avatar", "")), tuple(map(str, found.get("shown", ("", ""))))  # older versions didn't have those
                self.put(Person(*names, base64.b64decode(found["picture"]), safe.unlock(found["key"]), avatar, shown))
        except (ValueError, LookupError, TypeError, OSError):
            log.exception("Who was logged in couldn't be read")
