"""The button to log in and the head of your character, at the top right of the window."""
import base64
import json
import sys

import pytest
from PySide6.QtCore import QBuffer, QByteArray, Qt
from PySide6.QtGui import QColor, QImage
from PySide6.QtTest import QTest

from hivehub import files, roblox, safe, theme
from hivehub import window as window_file


def head(colour: str) -> bytes:
    picture, raw = QImage(150, 150, QImage.Format.Format_ARGB32), QByteArray()
    picture.fill(QColor(colour))
    into = QBuffer(raw)
    into.open(QBuffer.OpenModeFlag.WriteOnly)
    picture.save(into, "PNG")
    return bytes(raw.data())


PAGE = "https://apis.roblox.com/oauth/v1/authorize?redirect_uri=http%3A%2F%2Flocalhost%3A43117%2Flogin&scope=openid%20profile"
ME = roblox.Person("4815", "Zoë the Beekeeper", "zoe_bees", head("#C81E1E"), "the key of my account")


@pytest.fixture
def browser(monkeypatch):
    """The pages that would open, without opening one."""
    pages, works = [], [True]

    class Pretend:
        @staticmethod
        def openUrl(address):
            pages.append(bytes(address.toEncoded()).decode())
            return works[0]

    class Login:
        stopped = over = False

        def __init__(self, tell):
            self.tell = tell

        def open(self):
            if not works[-1]:
                raise OSError("busy")
            return PAGE

        def stop(self):
            self.stopped = True

    monkeypatch.setattr(window_file, "QDesktopServices", Pretend)
    monkeypatch.setattr(roblox, "Login", Login)
    return pages, works


def click(widget):
    QTest.mouseClick(widget, Qt.MouseButton.LeftButton)


def saved() -> dict:
    return json.loads(files.saved("user") or "{}")


def test_logging_in_and_out(window, browser, app):
    pages, _ = browser
    account = window.account
    assert account.button.isVisible() and not account.head.isVisible() and account.button.text() == "Log in"
    assert account.x() > window.go.x() and window.width() - account.geometry().right() - 1 == window_file.EDGE

    click(account.button)
    assert pages == [PAGE] and account.button.text() == "Log in" and not window.notice.isVisible()

    login = window._login
    login.tell("logged_in", login=login, person=ME)
    app.processEvents()
    assert account.head.isVisible() and not account.button.isVisible() and window.notice.lines == ("Hi Zoë the Beekeeper!",)
    assert window.width() - account.geometry().right() - 1 == window_file.EDGE and account.head.accessibleName() == "Logged in as Zoë the Beekeeper"
    assert account.head.grab().toImage().pixelColor(22, 20).name() == "#c81e1e"
    assert saved()["number"] == "4815" and saved()["username"] == "zoe_bees"

    click(account.head)
    app.processEvents()
    assert account.card.isVisible() and (account.card.name, account.card.username) == ("Zoë the Beekeeper", "zoe_bees")
    click(account.card.leave)
    app.processEvents()
    assert not account.card.isVisible() and account.button.isVisible() and not account.head.isVisible() and account.person is None
    assert saved() == {}


def test_open_and_closed_again(window, browser, app):
    """The first click opens it and the second one closes it, every time."""
    window.resize(1360, 1040)
    window._login = object()
    window._on_logged_in(window._login, ME)
    app.processEvents()
    head, card = window.account.head, window.account.card
    for _ in range(3):
        click(head)
        assert card.isVisible() and card.window() is window and window.rect().contains(card.geometry())
        assert card.geometry().top() > head.mapTo(window, head.rect().bottomLeft()).y() and card.geometry().right() < window.width()
        click(head)
        assert not card.isVisible()

    click(head)
    click(card)  # on the card itself
    assert card.isVisible()
    QTest.mouseClick(window.tabs, Qt.MouseButton.LeftButton, pos=window.tabs.place(3).center().toPoint())
    assert not card.isVisible() and window.tabs.now == 3  # that click also does what it's for
    click(head)
    QTest.keyClick(window, Qt.Key.Key_Escape)
    assert not card.isVisible()
    click(head)
    window.resize(window.width() + 50, window.height())
    app.processEvents()
    assert not card.isVisible()
    click(head)
    window._go()  # Inspect hive starts
    assert not card.isVisible()
    window._on_finished("done", "", "")
    click(head)
    assert card.isVisible()


def test_what_is_saved_about_you(window, browser, app):
    click(window.account.button)
    window._login.tell("logged_in", login=window._login, person=ME)
    app.processEvents()
    assert set(saved()) == {"number", "name", "username", "picture", "key"}
    assert ME.key not in files.saved("user") and safe.unlock(saved()["key"]) == ME.key


@pytest.mark.skipif(sys.platform != "win32", reason="Windows does this")
def test_only_you_can_read_the_key():
    locked = safe.lock(ME.key)
    assert ME.key.encode() not in base64.b64decode(locked) and safe.unlock(locked) == ME.key
    changed = base64.b64encode(bytes([*base64.b64decode(locked)[:-1], 0]) + b"x").decode()
    for wrong in ("", "aGVsbG8=", "?", changed):
        with pytest.raises((OSError, ValueError)):
            safe.unlock(wrong)


def test_from_before_there_was_a_key(make_window, app):
    """Then you have to log in once more."""
    without = {name: value for name, value in json.loads(account_text()).items() if name != "key"}
    files.save("user", json.dumps(without))
    window = make_window()
    assert window.account.person is None and window.account.button.isVisible()


def account_text() -> str:
    return json.dumps({"number": "4815", "name": "Zoë", "username": "zoe_bees", "picture": "", "key": safe.lock(ME.key)})


def test_you_are_still_there_the_next_time(make_window, app):
    first = make_window()
    first.account.put(ME)
    first._save_account()
    second = make_window()
    assert second.account.person == ME and second.account.head.isVisible() and not second.account.button.isVisible()


@pytest.mark.parametrize("text", ["", "{", "[]", "[1]", '{"number": "1"}', '{"number": "1", "name": "a", "username": "b", "picture": 5, "key": ""}', '{"number": "1", "name": "a", "username": "b", "picture": "", "key": "?"}'])
def test_a_broken_file(make_window, text):
    files.save("user", text)
    assert make_window().account.person is None


def test_it_counts_down_before_you_can_click_again(window, browser, app):
    pages, _ = browser
    button = window.account.button
    looks, wide = [button.grab().toImage()], button.width()
    click(button)
    for left in (3, 2, 1):
        assert button.left == left and not button.isEnabled() and button.width() == wide
        looks.append(button.grab().toImage())
        click(button)
        assert len(pages) == 1
        button._count()
    assert not button.left and button.isEnabled() and not button._clock.isActive()
    assert button.grab().toImage() == looks[0] and all(a != b for i, a in enumerate(looks) for b in looks[:i])
    login = window._login
    click(button)
    assert pages == [PAGE] * 2 and window._login is login  # the same one, so it doesn't matter which page you use
    login.over = True  # but not when it doesn't wait any more
    button._count(), button._count(), button._count()
    click(button)
    assert len(pages) == 3 and window._login is not login


def test_only_the_last_one_counts(window, browser, app):
    click(window.account.button)
    login = window._login
    window._login = None
    login.tell("logged_in", login=login, person=ME)
    login.tell("not_logged_in", login=login, why="Something else.")
    app.processEvents()
    assert window.account.person is None and not window.notice.isVisible()


def test_saying_no_is_not_a_problem(window, browser, app):
    click(window.account.button)
    window._login.tell("not_logged_in", login=window._login, why="")
    app.processEvents()
    assert window._login is None and not window.notice.isVisible()


def test_what_can_go_wrong(window, browser, app):
    _, works = browser
    click(window.account.button)
    window._login.tell("not_logged_in", login=window._login, why="Roblox didn't answer right. Try again later.")
    app.processEvents()
    assert window.notice.lines == ("You're not logged in", "Roblox didn't answer right. Try again later.") and window.notice.colour == theme.RED

    works[:] = [False, True]  # there is no browser
    window._log_in()
    assert window.notice.lines[1] == "Your browser didn't open."

    works[:] = [True, False]  # another program is in the way
    window._log_in()
    assert "Logging in doesn't work now" in window.notice.lines[0] and window._login is None


def test_not_while_the_macro_uses_the_mouse(window):
    window._set_playing(True)
    assert not window.account.button.isEnabled() and not window.account.head.isEnabled()
    window._set_playing(False)
    assert window.account.button.isEnabled()


def test_coming_back_while_the_macro_runs(window, browser, app, monkeypatch):
    """It counts, but it doesn't take the game away."""
    click(window.account.button)
    window._set_playing(True)
    monkeypatch.setattr(window, "_come_forward", lambda: pytest.fail("the game has to stay in front"))
    window._login.tell("logged_in", login=window._login, person=ME)
    app.processEvents()
    assert window.account.person == ME and not window.notice.isVisible()


def test_a_new_look(window, app):
    window.account.put(ME)
    window._tell("picture", person=ME._replace(picture=head("#1E1EC8")))
    app.processEvents()
    assert window.account.head.grab().toImage().pixelColor(22, 20).name() == "#1e1ec8" and window.account.person.key == ME.key
    assert saved()["picture"] == base64.b64encode(head("#1E1EC8")).decode()
    window.account.put(None)
    window._tell("picture", person=ME)  # you logged out in the meantime
    app.processEvents()
    assert window.account.person is None


def test_without_a_picture_there_is_a_little_person(window):
    window.account.put(ME._replace(picture=b"no picture"))
    assert window.account.head.isVisible() and window.account.head.head.isNull()
    window.account.head.grab()


def test_closing_stops_the_waiting(window, browser):
    click(window.account.button)
    login = window._login
    window.close()
    assert login.stopped


@pytest.mark.parametrize("name", ["Пчеловод", "ビーマスター", "نحلة", "W" * 20])
def test_every_name_fits(window, name, app):
    window.resize(window.minimumSize())
    window.account.put(ME._replace(name=name))
    window.notice.say(f"Hi {name}!")
    app.processEvents()
    account = window.account
    assert window.notice.x() >= 0 and window.width() - account.geometry().right() - 1 == window_file.EDGE and account.head.width() == 44
    account.card.grab()
