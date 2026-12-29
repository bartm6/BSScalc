"""The window: the tabs Hive, Collectables, Character, Market and User, with Collect data and the messages above them."""
from __future__ import annotations

import json
import logging
import time

import numpy as np
from PySide6.QtCore import QEvent, QObject, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QPainter
from PySide6.QtWidgets import QApplication, QHBoxLayout, QStackedWidget, QVBoxLayout, QWidget

from . import NAME, files, roblox, theme, update
from .account import Account
from .beequips import Beequips
from .combos import Combos
from .draw import write
from .facts import as_possible, only_real, without_gaps
from .game import STOP_KEY, colour_title
from .hive import SHAPE, Hive
from .honey import Diary, Watch
from .honey_tab import HoneyTab
from .macro import Macro
from .overlay import Overlay
from .runner import Runner
from .side import Side
from .stickers import Stickers
from .tools import Tools
from .user import YourBeequips, YourStickers
from .widgets import LINE, Button, Empty, Notice, Panel, Prompt, Section, Tabs, wide_of

log = logging.getLogger(__name__)
HIVE, COLLECTABLES, CHARACTER, MARKET, USER = range(5)
EDGE, GAP, ABOVE = 14, 12, 120  # the room around everything, between two parts, and what is above the hive
WAIT = 1.0  # seconds between the overlay that goes to the side and the start of the macro


class _Post(QObject):
    """Carries events from the background threads to the window."""

    event = Signal(str, object)


class _Board(Panel):
    """The hive hangs on a light blue board, as wide as it has to be for its height. The cards are next to it, and the
    buttons that belong to the hive are in the corner."""

    ROOM = 16

    def __init__(self, hive: Hive, side: Side, *buttons: Button) -> None:
        super().__init__(None, self.ROOM, theme.BOARD)
        self._hive, self._side, self._buttons = hive, side, buttons
        for one in (hive, side, *buttons):
            one.setParent(self)

    @classmethod
    def hive_width(cls, height: float) -> int:
        return round((height - 2 * cls.ROOM) * SHAPE) + 6

    def resizeEvent(self, _) -> None:
        room, high = self.ROOM, self.height() - 2 * self.ROOM
        wide = round(min(self.hive_width(self.height()), self.width() * 0.56))
        self._hive.setGeometry(room, room, wide, high)
        for one in self._buttons:  # only one of them shows
            one.resize(one.sizeHint())
            one.move(self.width() - room - one.width(), room)
        self._side.corner = max((one.size() for one in self._buttons), key=QSize.width)
        self._side.setGeometry(wide + 2 * room + GAP, room, self.width() - wide - 3 * room - GAP, high)


class _Bar(QWidget):
    """The yellow bar at the top, with the messages and the buttons in it."""

    HIGH = 58

    def __init__(self) -> None:
        super().__init__()
        self.setFixedHeight(self.HIGH)

    def paintEvent(self, _) -> None:
        QPainter(self).fillRect(self.rect(), theme.QColor(theme.YELLOW))


class _Page(QWidget):
    """What is below the tabs. It has the colour of the open one."""

    def __init__(self, tabs: Tabs) -> None:
        super().__init__()
        self._tabs = tabs
        tabs.changed.connect(lambda _: self.update())

    def paintEvent(self, _) -> None:
        QPainter(self).fillRect(self.rect(), theme.QColor(self._tabs.colour))


class _Corner(QWidget):
    """The date and the number of this version, in the bottom right corner. Only for who looks for it."""

    SIZE = 10

    def __init__(self, page: QWidget, tabs: Tabs, version: str, made: str) -> None:
        super().__init__(page)
        self._tabs = tabs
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
        write(p, self.text, self.width() - 2, self.height() / 2, self.SIZE, theme.QColor(self._tabs.colour).darker(112), side="right")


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
        self._diary = Diary(files.HONEY)
        self._watch = Watch(game, camera, self._runner.reader, self._diary, tell)
        self._playing = False
        self._free = False  # whether you can already use the mouse again
        self._new = False  # whether the next bee is the first one of a new hive
        self._emptied: tuple[dict, set] | None = None  # the bees that you took out with Reset, to put them back
        version, made = files.version()
        self.updates = update.Updates(version, tell)
        self._tell = tell
        self._login: roblox.Login | None = None  # as long as the page of Roblox is open in your browser

        self.notice = Notice()
        self.go = Button("Collect data", "green", "play", clicked=self._go)
        self.undo = Button("Undo", "yellow", "undo", clicked=self._undo)
        self.reset = Button("Reset", "red", "trash", clicked=self._reset)
        self.reset.setToolTip("Take all bees out of the hive")
        self.account = Account()
        self.account.wanted.connect(self._log_in)
        self.account.left.connect(self._save_account)

        self.hive = Hive()
        self.side = Side(self.hive)
        self.combos, self.stickers, self.beequips = Combos(), Stickers(), Beequips()
        self.honey = HoneyTab(self._diary.readings)
        self.overlay = Overlay(game)
        self.collectables = Section(
            ("Hive combos", self.combos, self.combos.search),
            ("Stickers", self.stickers, self.stickers.search),
            ("Beequips", self.beequips, self.beequips.search),
        )
        self.character = Section(
            ("Equipment", Empty("Your equipment comes here.", theme.MOSS), None),
            ("Honey", self.honey, self.honey.head),
        )
        self.character.tabs.go(1)  # as long as there is nothing in Equipment
        self.your_beequips, self.your_stickers = YourBeequips(), YourStickers()
        self.user = Section(
            ("Beequips", self.your_beequips, self.your_beequips.search),
            ("Stickers", self.your_stickers, self.your_stickers.search),
        )
        board, market = _Board(self.hive, self.side, self.undo, self.reset), Empty("The place to trade with other players comes here.")
        self.pages = QStackedWidget()
        for page in (board, self.collectables, self.character, market, self.user):
            self.pages.addWidget(page)
        self.tabs = Tabs(["Hive", "Collectables", "Character", "Market", "User"], list(theme.TABS), 23, 48, behind=theme.YELLOW)

        self._soon = QTimer(self, interval=round(WAIT * 1000), singleShot=True, timerType=Qt.TimerType.PreciseTimer)
        self._soon.timeout.connect(self._start)
        self.overlay.moved.connect(self._soon.start)
        self._keys = QTimer(self, interval=50)  # looks at F3 until the macro does that itself
        self._keys.timeout.connect(lambda: self._game.stop_key_pressed() and self._stop())
        self._saver = QTimer(self, interval=600, singleShot=True)
        self._saver.timeout.connect(self._save_hive)
        self._ahead = QTimer(self, interval=300, singleShot=True)
        self._ahead.timeout.connect(self._prepare)
        self.hive.changed.connect(self._on_hive)
        self.tabs.changed.connect(self._show_tab)

        bar = _Bar()
        buttons = QHBoxLayout(bar)
        buttons.setContentsMargins(0, 0, EDGE, LINE)
        buttons.setSpacing(8)
        buttons.addStretch(1)
        for one in (self.notice, self.go, self.account):
            buttons.addWidget(one)
        page = _Page(self.tabs)
        inside = QVBoxLayout(page)
        inside.setContentsMargins(EDGE, EDGE, EDGE, EDGE)
        inside.addWidget(self.pages)
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(0)
        box.addWidget(bar)
        box.addWidget(self.tabs)
        box.addWidget(page, 1)

        self._corner = _Corner(page, self.tabs, version, made)
        self.prompt = Prompt(self)
        self.prompt.wanted.connect(self._update)
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.setMinimumSize(940, 600)
        self._size_for_the_screen()
        self._load_hive()
        self.your_stickers.load(files.saved("stickers"))
        self.account.load(files.saved("user"))
        if self.account.person:
            roblox.look_again(self.account.person, tell)
        self._show_tab(HIVE)
        self._runner.warm_up()
        self._watch.start()
        self.updates.start()

    def _size_for_the_screen(self) -> None:
        """As big as the hive and the cards want to be, when the screen has room for that."""
        screen = self.screen().availableGeometry()
        height = min(1040, round(screen.height() * 0.9))
        wide = _Board.hive_width(height - ABOVE - EDGE) + 3 * _Board.ROOM + GAP + 800 + 2 * EDGE
        self.resize(min(wide, round(screen.width() * 0.96)), height)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.layout().activate()
        page = self._corner.parentWidget()
        self._corner.move(page.width() - self._corner.width() - EDGE + 2, page.height() - self._corner.height())
        self._corner.raise_()
        self.prompt.follow(page.width() - EDGE - LINE)
        self._ahead.start()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        colour_title(int(self.winId()), theme.YELLOW, theme.INK)

    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        if event.type() == QEvent.Type.ActivationChange and self.isActiveWindow():
            self.updates.look_now()

    # ---------------------------------------------------------- the tabs

    def _show_tab(self, number: int) -> None:
        if not self.tabs.hasFocus():
            self.setFocus()  # otherwise it goes to some button on the new page
        self.pages.setCurrentIndex(number)
        self._show_buttons()
        if number == CHARACTER:
            self.honey.refresh()

    def _prepare(self) -> None:
        """Draws the first cards of the tabs that you haven't opened, so that they are there right away when you do."""
        if not self._playing:
            for page in (*self.collectables.lay_out(self.pages.size()), *self.user.lay_out(self.pages.size())):
                page.prepare()

    def _show_buttons(self) -> None:
        """In the corner of the hive is Reset, and after that Undo."""
        self.reset.setVisible(self._emptied is None)
        self.undo.setVisible(self._emptied is not None)
        self.undo.setEnabled(not self._playing)
        self.reset.setEnabled(not self._playing and bool(self.hive.cells))

    # ---------------------------------------------------------- playing the macro

    def _go(self) -> None:
        if self._playing:
            self._stop()
            return
        if not self._game.find():
            self.notice.say("Roblox isn't open", "Start Bee Swarm Simulator first.")
            return
        self.notice.hide()
        self.side.edit(False)
        self.tabs.go(HIVE)
        self._new = True  # the bees that are there now stay until there are new ones
        self._free = False
        self._watch.busy = True
        self._set_playing(True)
        self._runner.prepare()
        self._game.bring_to_front()  # before the overlay shows, so that nothing of this window stays in front
        self.overlay.begin()  # and a second after that one went to the side, the macro starts
        self._keys.start()
        QTimer.singleShot(140, self._look_for_overlay)

    def _start(self) -> None:
        self._keys.stop()
        self._runner.start(self._macro)

    def _stop(self) -> None:
        if self._keys.isActive():  # the macro hasn't started yet
            self._on_finished("stopped", "Stopped.", "")
        else:
            self._runner.stop()

    def _look_for_overlay(self) -> None:
        """When it shows up on the pictures of the macro, it has to stay away from where the macro looks."""
        if self._overlay_is_on_pictures():
            self.overlay.seen_by_macro = True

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
        self.prompt.button.setEnabled(not playing)
        self.account.setEnabled(not playing)
        self.go.change(f"Stop ({STOP_KEY})" if playing else "Collect data", "red" if playing else "green", "stop" if playing else "play")
        self._show_buttons()

    # ---------------------------------------------------------- what the macro reports

    def _on_step(self, title: str, detail: str, part: float | None) -> None:
        self.overlay.step(title, detail, part)

    def _on_paused(self) -> None:
        self.notice.say("Paused", "Click on Roblox to go on.", colour=theme.BLUE, stays=True)
        self.overlay.pause()

    def _on_resumed(self) -> None:
        self.notice.hide()
        self.overlay.resume()

    def _on_free(self) -> None:
        """The macro has seen everything, and only has to read it now."""
        self._free = True
        self.overlay.free()
        self._come_forward()

    def _on_row(self, values: dict) -> None:
        if Hive.takes(values):
            if self._new:
                self._new = False
                self.side.open(None)
                self.hive.fill({})
            self.hive.put(values)
        elif self.your_stickers.put(values):
            self._save("stickers", self.your_stickers.saved())
        elif isinstance(values.get("Honey"), int) and self._diary.add(values["Honey"]):
            self._on_honey()

    def _on_honey(self) -> None:
        """There is a new reading in the diary."""
        if self.tabs.now == CHARACTER:
            self.honey.refresh()

    def _on_finished(self, how: str, title: str, detail: str) -> None:
        self._keys.stop()
        self._soon.stop()
        self._watch.busy = False
        self.overlay.end()
        self._set_playing(False)
        self.notice.hide()
        if how != "stopped":
            self.notice.say(title.rstrip("."), detail, colour=theme.BLUE if how == "done" else theme.RED)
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
        self.your_beequips.put(self.hive.cells)
        self._saver.start()
        self._ahead.start()

    def _reset(self) -> None:
        cells = self.hive.cells, self.hive.locked
        self.side.open(None)
        self._emptied = cells if cells[0] else None
        self.hive.fill({})

    def _undo(self) -> None:
        cells, locked = self._emptied or ({}, set())
        self.hive.fill(cells, locked=locked)

    def _save_hive(self) -> None:
        """The hive is still there the next time."""
        bees = [bee | {"Column": c + 1, "Row": r + 1} for (c, r), bee in self.hive.cells.items()]
        bees += [{"Column": c + 1, "Row": r + 1, "Locked": "yes"} for c, r in sorted(self.hive.locked)]
        self._save("hive", json.dumps(bees, ensure_ascii=False))

    def _save(self, name: str, text: str) -> None:
        try:
            files.save(name, text)
        except OSError:
            log.exception("The %s couldn't be saved", name)

    def _load_hive(self) -> None:
        cells, locked = {}, set()
        try:
            for bee in json.loads(files.saved("hive") or "[]"):
                if Hive.takes(bee) and bee.get("Locked"):
                    locked.add((bee["Column"] - 1, bee["Row"] - 1))
                elif Hive.takes(bee):
                    for name in ("WaxPictures", "Type", "Energy", "Gathers", "Converts", "Speed", "Attack"):
                        bee.pop(name, None)  # older versions kept those
                    cells[bee["Column"] - 1, bee["Row"] - 1] = as_possible(without_gaps(only_real(bee), {}))
        except (ValueError, TypeError, KeyError, AttributeError):
            log.exception("The saved hive couldn't be read")
        self.hive.fill(cells, locked=locked)

    # ---------------------------------------------------------- who you are

    def _log_in(self) -> None:
        """Opens the page of Roblox in your browser. When that is already open, it doesn't wait for it any longer."""
        if self._login:
            self._login.stop()
            self._on_not_logged_in(self._login, "")
            return
        login = roblox.Login(self._tell)
        try:
            page = login.start()
        except OSError:
            log.exception("There is no place to come back to")
            self.notice.say("Logging in doesn't work now", "Close other windows of HiveHub, or restart your computer.")
            return
        self._login = login
        self.account.wait(True)
        self.notice.say("Log in on the page of Roblox", "It opens in your browser.", colour=theme.BLUE, stays=True)
        if not QDesktopServices.openUrl(QUrl(page)):
            login.stop()
            self._on_not_logged_in(login, "Your browser didn't open.")

    def _on_logged_in(self, login: roblox.Login, person: roblox.Person) -> None:
        if login is not self._login:
            return  # you stopped it just before that
        self._login = None
        self.account.put(person)
        self._save_account()
        if not self._playing:
            self.notice.say(f"Hi {person.name}!", colour=theme.BLUE)
            self._come_forward()

    def _on_not_logged_in(self, login: roblox.Login, why: str) -> None:
        if login is not self._login:
            return
        self._login = None
        self.account.wait(False)
        if not self._playing:
            self.notice.say("You're not logged in", why) if why else self.notice.hide()

    def _on_picture(self, person: roblox.Person) -> None:
        if self.account.person and self.account.person.number == person.number:
            self.account.put(person)
            self._save_account()

    def _save_account(self) -> None:
        self._save("user", self.account.saved())

    # ---------------------------------------------------------- a newer version

    def _on_newer(self, version: str) -> None:
        self.prompt.say(f"Version {version} is ready.")
        self.prompt.slide(True)

    def _update(self) -> None:
        self.go.setEnabled(False)  # the program starts again in a moment
        self._on_updating(0)
        self.updates.install()

    def _on_updating(self, part: float) -> None:
        self.prompt.say(f"Getting version {self.updates.found['version']}\u2026", part=part)

    def _on_updated(self) -> None:
        """The new version is in place, so make room for it."""
        self.close()
        update.start_again()
        QApplication.quit()

    def _on_not_updated(self, why: str) -> None:
        self.go.setEnabled(True)
        self.prompt.say(why, bad=True)

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_Escape and self.tabs.now == HIVE:
            self.side.close_one()
        elif event.key() == Qt.Key.Key_Escape and self.tabs.now in (COLLECTABLES, USER):
            (self.stickers if self.tabs.now == COLLECTABLES else self.your_stickers).open(None)

    def closeEvent(self, event) -> None:
        self._keys.stop()
        self._soon.stop()
        self._watch.stop()
        self.updates.stop()
        if self._login:
            self._login.stop()
        self._runner.stop()
        self._runner.wait_until_done(8)
        self.overlay.end()
        self.overlay.close()
        if self._saver.isActive():
            self._save_hive()
        event.accept()
