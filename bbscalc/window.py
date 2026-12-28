"""The window: tabs with your hive, the hive combos and your honey, and Grab hive above them."""
from __future__ import annotations

import json
import logging
import time

import numpy as np
from PySide6.QtCore import QObject, QPointF, Qt, QTimer, Signal
from PySide6.QtGui import QPainter, QPixmap
from PySide6.QtWidgets import QApplication, QHBoxLayout, QLabel, QStackedWidget, QVBoxLayout, QWidget

from . import NAME, files, theme, update
from .combos import Combos
from .draw import from_text, to_text, write
from .facts import only_real
from .game import STOP_KEY, colour_title
from .hive import SHAPE, Hive
from .honey import Diary, Watch
from .honey_tab import HoneyTab
from .macro import Macro
from .overlay import FIRST, Overlay
from .runner import Runner
from .side import Side
from .tools import Tools
from .widgets import LINE, Button, Counters, Notice, Panel, Tabs, wide_of

log = logging.getLogger(__name__)
HIVE, COMBOS, HONEY = range(3)
EDGE, GAP, ABOVE = 14, 12, 164  # the room around everything, between two parts, and what is above them


class _Post(QObject):
    """Carries events from the background threads to the window."""

    event = Signal(str, object)


class _Board(Panel):
    """The hive hangs on a light blue board, as wide as it has to be for its height. The cards are next to it."""

    ROOM = 16

    def __init__(self, hive: Hive, side: Side) -> None:
        super().__init__(None, self.ROOM, theme.BOARD)
        self._hive, self._side = hive, side
        hive.setParent(self)
        side.setParent(self)

    @classmethod
    def hive_width(cls, height: float) -> int:
        return round((height - 2 * cls.ROOM) * SHAPE) + 6

    def resizeEvent(self, _) -> None:
        room, high = self.ROOM, self.height() - 2 * self.ROOM
        wide = round(min(self.hive_width(self.height()), self.width() * 0.56))
        self._hive.setGeometry(room, room, wide, high)
        self._side.setGeometry(wide + 2 * room + GAP, room, self.width() - wide - 3 * room - GAP, high)


class _Title(QWidget):
    """The yellow bar at the top, like the one of a bee panel."""

    HIGH = 58

    def __init__(self) -> None:
        super().__init__()
        self.setFixedHeight(self.HIGH)

    def paintEvent(self, _) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), theme.QColor(theme.YELLOW))
        p.fillRect(0, 0, self.HIGH, self.HIGH, theme.QColor(theme.GOLD))
        p.fillRect(self.HIGH, 0, LINE, self.HIGH, theme.QColor(theme.EDGE))
        theme.draw_logo(p, QPointF(self.HIGH / 2, self.HIGH / 2 - 1), 44)
        write(p, NAME, self.HIGH + 18, self.HIGH / 2, 32, theme.INK, side="left")


class _Corner(QWidget):
    """The date and the number of this version, in the bottom right corner. Only for who looks for it."""

    SIZE = 10

    def __init__(self, parent: QWidget, version: str, made: str) -> None:
        super().__init__(parent)
        try:
            day = time.strptime(made[:10], "%Y-%m-%d")
            when = f"{day.tm_mday} {time.strftime('%b %Y', day)}  "
        except ValueError:
            when = ""
        self.text = f"{when}v{version}"
        self.setFixedSize(round(wide_of(self.text, self.SIZE)) + 6, EDGE - 1)

    def paintEvent(self, _) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        write(p, self.text, self.width() - 2, self.height() / 2, self.SIZE, theme.WHISPER, side="right")


class Window(QWidget):
    def __init__(self, game, camera) -> None:
        super().__init__()
        self.setWindowTitle(NAME)
        self._game, self._camera = game, camera
        self._post = _Post()
        self._post.event.connect(lambda name, details: getattr(self, f"_on_{name}")(**details))
        tell = lambda name, **details: self._post.event.emit(name, details)
        self._runner = Runner(game, camera, tell)
        self._macro = Macro(files.built_in(), Tools.names())
        self._settings = files.settings()
        self._diary = Diary(files.HONEY)
        self._watch = Watch(game, camera, self._runner.reader, self._diary, tell, files.PHOTOS / "honey.png")
        self._playing = False
        self._free = False  # whether you can already use the mouse again
        self._doing = ("", "")  # what the macro said last
        self._message: tuple[str, str] | None = None  # something to leave there, such as how the last run ended
        self._paused = False
        self._new = False  # whether the next bee is the first one of a new hive
        self._emptied: tuple[dict, set] | None = None  # the bees that you took out with Reset, to put them back
        version, made = files.version()
        self._updates = update.Updates(version, tell)

        self.notice = Notice()
        self.newer = Button("Update", "yellow", "down", clicked=self._update)
        self.newer.hide()
        self.go = Button("Grab hive", "green", "play", clicked=self._go)
        self.undo = Button("Undo", "yellow", "undo", clicked=self._undo)
        self.reset = Button("Reset", "red", "trash", clicked=self._reset)
        self.reset.setToolTip("Take all bees out of the hive")
        self.heading, self.about = QLabel(), QLabel(wordWrap=True)
        self.heading.setFont(theme.font(24))
        self.about.setFont(theme.font(16))

        self.hive = Hive()
        self.side = Side(self.hive)
        self.bees = Counters("Bees", "Gifted", "Average level")
        self.combos = Combos()
        self.honey = HoneyTab(self._diary.readings)
        self.overlay = Overlay(game)
        self.pages = QStackedWidget()
        for page in (_Board(self.hive, self.side), self.combos, self.honey):
            self.pages.addWidget(page)
        self._beside = (self.bees, self.combos.search, self.honey.head)  # what is next to the heading, for every tab
        self.tabs = Tabs(["Hive", "Hive combos", "Honey"], 23, 42)

        self._saver = QTimer(self, interval=600, singleShot=True)
        self._saver.timeout.connect(self._save_hive)
        self.hive.changed.connect(self._on_hive)
        self.combos.told.connect(self._show_words)
        self.tabs.changed.connect(self._show_tab)

        title = _Title()
        buttons = QHBoxLayout(title)
        buttons.setContentsMargins(0, 0, EDGE, LINE)
        buttons.setSpacing(8)
        buttons.addStretch(1)
        for one in (self.notice, self.newer, self.undo, self.reset, self.go):
            buttons.addWidget(one)
        words = QVBoxLayout()
        words.setSpacing(2)
        words.addWidget(self.heading)
        words.addWidget(self.about)
        below = QHBoxLayout()
        below.setSpacing(24)
        below.addLayout(words, 1)
        for one in self._beside:
            below.addWidget(one, 0, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        inside = QVBoxLayout()
        inside.setContentsMargins(EDGE, 10, EDGE, EDGE)
        inside.setSpacing(10)
        inside.addLayout(below)
        inside.addWidget(self.pages, 1)
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(0)
        box.addWidget(title)
        box.addWidget(self.tabs)
        box.addLayout(inside, 1)

        self._corner = _Corner(self, version, made)
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.setMinimumSize(940, 600)
        self._size_for_the_screen()
        self._load_hive()
        if self.hive.cells:
            self.side.open(min(self.hive.cells))
        self._show_tab(HIVE)
        self._looker = QTimer(self, interval=1000)
        self._looker.timeout.connect(self._show_words)
        self._looker.start()
        self._runner.warm_up()
        self._watch.start()
        self._updates.start()

    def _size_for_the_screen(self) -> None:
        """As big as the hive and the cards want to be, when the screen has room for that."""
        screen = self.screen().availableGeometry()
        height = min(1040, round(screen.height() * 0.9))
        wide = _Board.hive_width(height - ABOVE - EDGE) + 3 * _Board.ROOM + GAP + 800 + 2 * EDGE
        self.resize(min(wide, round(screen.width() * 0.96)), height)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._corner.move(self.width() - self._corner.width() - EDGE + 2, self.height() - self._corner.height())
        self._corner.raise_()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        colour_title(int(self.winId()), theme.YELLOW, theme.INK)

    # ---------------------------------------------------------- the tabs

    def _show_tab(self, number: int) -> None:
        if not self.tabs.hasFocus():
            self.setFocus()  # otherwise it goes to some button on the new page
        self.pages.setCurrentIndex(number)
        for i, one in enumerate(self._beside):
            one.setVisible(i == number)
        self._show_buttons()
        if number == HONEY:
            self.honey.refresh()
        elif number == COMBOS:
            self.combos.put(self.hive.combos, self.hive.cells)
        self._show_words()

    def _show_buttons(self) -> None:
        """Reset belongs to the hive."""
        here = self.tabs.now == HIVE
        self.reset.setVisible(here and self._emptied is None)
        self.undo.setVisible(here and self._emptied is not None)
        self.undo.setEnabled(not self._playing)
        self.reset.setEnabled(not self._playing and bool(self.hive.cells))

    def _show_words(self) -> None:
        """What is at the top: how it goes while the macro plays, and otherwise something about the tab."""
        if self._paused:
            words = "Paused, because Roblox isn't in front", f"Click on Roblox to go on, or press {STOP_KEY} to stop."
        elif self._playing:
            title, detail = self._doing
            rest = "You can use the mouse and keyboard again." if self._free else "Don't touch the mouse or keyboard."
            words = title, f"{detail}. {rest}" if detail else rest
        elif self.tabs.now == COMBOS:
            words = "Hive combos", self.combos.about
        elif self.tabs.now == HONEY:
            words = "Honey", self.honey.about(self._watch.problem)
        elif self._message:
            words = self._message
        else:
            words = "Your hive", f"Press Grab hive to read it from the game. {STOP_KEY} stops it at any time."
        self.heading.setText(words[0])
        self.about.setText(words[1])

    # ---------------------------------------------------------- playing the macro

    def _go(self) -> None:
        if self._playing:
            self._runner.stop()
            return
        if not self._game.find():
            self.notice.say("Roblox isn't open", "Start Bee Swarm Simulator first.")
            return
        self.notice.hide()
        self.side.edit(False)
        self.tabs.go(HIVE)
        self._new = True  # the bees that are there now stay until there are new ones
        self._doing, self._free, self._paused = ("Getting ready", ""), False, False
        self._watch.busy = True
        self._set_playing(True)
        self._runner.prepare()
        self._game.bring_to_front()  # before the overlay shows, so that nothing of this window stays in front
        self.overlay.begin(self._settings.get("seconds", {}))
        QTimer.singleShot(140, self._start)

    def _start(self) -> None:
        """Start the macro. When its pictures would show the big warning, that has to be gone first."""
        if self.overlay.seen_by_macro or self._overlay_is_on_pictures():
            self.overlay.seen_by_macro = True
            QTimer.singleShot(round(FIRST * 1000) + 150, lambda: self._runner.start(self._macro))
        else:
            self._runner.start(self._macro)

    def _overlay_is_on_pictures(self) -> bool:
        try:
            camera = self._camera()
            _, _, width, height = self._game.area()
            pixels = camera.picture(width // 2 - 100, height // 2 - 40, 200, 80).astype(np.int16)
            camera.close()
        except Exception:
            log.exception("Couldn't check the overlay")
            return True
        yellow = (np.abs(pixels - (93, 232, 255)).max(axis=2) < 14).mean()
        return bool(yellow > 0.25 or (pixels.max(axis=2) < 6).mean() > 0.95)

    def _set_playing(self, playing: bool) -> None:
        self._playing = playing
        self.newer.setEnabled(not playing and not self._updates.busy)
        self.go.change(f"Stop ({STOP_KEY})" if playing else "Grab hive", "red" if playing else "green", "stop" if playing else "play")
        self._show_buttons()
        self._show_words()

    def _say(self, title: str, detail: str = "") -> None:
        """Something that stays there until something else happens."""
        self._message = title, detail
        self._show_words()

    # ---------------------------------------------------------- what the macro reports

    def _on_step(self, title: str, detail: str, part: float | None) -> None:
        self._doing = title, detail
        self._show_words()
        self.overlay.step(title, detail, part)

    def _on_paused(self) -> None:
        self._paused = True
        self._show_words()
        self.overlay.pause()

    def _on_resumed(self) -> None:
        self._paused = False
        self._show_words()
        self.overlay.resume()

    def _on_free(self) -> None:
        """The macro has seen everything, and only has to read it now."""
        self._free = True
        self._show_words()
        self.overlay.free()
        self._keep("seconds", self.overlay.clock.known)
        self._come_forward()

    def _on_row(self, values: dict) -> None:
        if Hive.takes(values):
            if self._new:
                self._new = False
                self.side.open(None)
                self.hive.fill({})
            self.hive.put(values)
        elif isinstance(values.get("Honey"), int) and self._diary.add(values["Honey"]):
            self._on_honey()

    def _on_honey(self) -> None:
        """There is a new reading in the diary."""
        if self.tabs.now == HONEY:
            self.honey.refresh()
            self._show_words()

    def _on_finished(self, how: str, title: str, detail: str) -> None:
        self._watch.busy = self._paused = False
        self.overlay.end()
        self._set_playing(False)
        if how == "done":
            self._say(title.rstrip("."), detail)
        elif how == "stopped":
            self._show_words()
        else:
            self.notice.say(title.rstrip("."), detail)
        if how == "done" and self.side.hive.selected is None and self.hive.cells:
            self.side.open(min(self.hive.cells))
        if not self._free and how != "stopped":  # otherwise it already is in front, or the game should stay there
            self._come_forward()

    def _come_forward(self) -> None:
        QApplication.alert(self)  # flashes in the taskbar when Windows keeps the game in front
        self._game.put_on_top(int(self.winId()))
        self.raise_()
        self.activateWindow()

    # ---------------------------------------------------------- the hive

    def _on_hive(self) -> None:
        if self.hive.cells:
            self._emptied = None
        self._show_buttons()
        self._count()
        self._saver.start()
        if self.tabs.now == COMBOS:
            self.combos.put(self.hive.combos, self.hive.cells)

    def _count(self) -> None:
        """The numbers above the hive."""
        bees = list(self.hive.cells.values())
        gifted = sum(bool(bee.get("Gifted")) for bee in bees)
        levels = [int(bee["Level"]) for bee in bees if str(bee.get("Level", "")).isdigit()]
        self.bees.put("Bees", str(len(bees)) if bees else "")
        self.bees.put("Gifted", str(gifted) if bees else "")
        self.bees.put("Average level", f"{sum(levels) / len(levels):.1f}" if levels else "")

    def _reset(self) -> None:
        cells = self.hive.cells, self.hive.locked
        self._message = None
        self.side.open(None)
        self._emptied = cells if cells[0] else None
        self.hive.fill({})
        self._show_words()

    def _undo(self) -> None:
        cells, locked = self._emptied or ({}, set())
        self.hive.fill(cells, locked=locked)

    def _save_hive(self) -> None:
        """The hive is still there the next time."""
        simple = lambda v: [simple(one) for one in v] if isinstance(v, list) else {"png": to_text(v)} if isinstance(v, QPixmap) else v
        bees = [{k: simple(v) for k, v in (bee | {"Column": c + 1, "Row": r + 1}).items()} for (c, r), bee in self.hive.cells.items()]
        bees += [{"Column": c + 1, "Row": r + 1, "Locked": "yes"} for c, r in sorted(self.hive.locked)]
        try:
            files.write_hive(json.dumps(bees, ensure_ascii=False))
        except OSError:
            log.exception("The hive couldn't be saved")

    def _load_hive(self) -> None:
        full = lambda v: [full(one) for one in v] if isinstance(v, list) else from_text(v["png"]) if isinstance(v, dict) else v
        cells, locked = {}, set()
        try:
            for bee in json.loads(files.hive() or "[]"):
                if Hive.takes(bee) and bee.get("Locked"):
                    locked.add((bee["Column"] - 1, bee["Row"] - 1))
                elif Hive.takes(bee):
                    cells[bee["Column"] - 1, bee["Row"] - 1] = {k: full(v) for k, v in only_real(bee).items()}
        except (ValueError, TypeError, KeyError, AttributeError):
            log.exception("The saved hive couldn't be read")
        self.hive.fill(cells, locked=locked)

    # ---------------------------------------------------------- settings and closing

    def _keep(self, name: str, value) -> None:
        self._settings[name] = value
        try:
            files.write_settings(self._settings)
        except OSError:
            log.exception("The settings couldn't be saved")

    # ---------------------------------------------------------- a newer version

    def _on_newer(self, version: str) -> None:
        self.newer.change(f"Update to v{version}", "yellow", "down")
        self.newer.setToolTip("Downloads the new version and starts it. Your hive and your honey stay.")
        self.newer.show()

    def _update(self) -> None:
        self.newer.setEnabled(False)
        self.go.setEnabled(False)  # the program starts again in a moment
        self._updates.install()

    def _on_updating(self, part: float) -> None:
        self.newer.change(f"Updating {part:.0%}", "yellow", "down")

    def _on_updated(self) -> None:
        """The new version is in place, so make room for it."""
        self.close()
        update.start_again()
        QApplication.quit()

    def _on_not_updated(self, why: str) -> None:
        self._on_newer(self._updates.found["version"])
        self.newer.setEnabled(True)
        self.go.setEnabled(True)
        self.notice.say("Couldn't update", why)

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_Escape and self.tabs.now == HIVE:
            self.side.close_one()

    def closeEvent(self, event) -> None:
        self._watch.stop()
        self._updates.stop()
        self._runner.stop()
        self._runner.wait_until_done(8)
        self.overlay.end()
        self.overlay.close()
        if self._saver.isActive():
            self._save_hive()
        event.accept()
