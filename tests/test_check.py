"""The check of the finished program. GitHub does that before it publishes one, on a computer with a small screen."""
from types import SimpleNamespace

import pytest
from PySide6.QtCore import QRect

from hivehub import check, cloud, files
from hivehub import window as window_file


@pytest.mark.parametrize("size", [(800, 560), (1024, 720), (2560, 1392)])
def test_it_works_on_every_screen(app, make_window, monkeypatch, size):
    screen = SimpleNamespace(availableGeometry=lambda: QRect(0, 0, *size))
    monkeypatch.setattr(window_file, "QGuiApplication", SimpleNamespace(primaryScreen=lambda: screen))
    monkeypatch.setattr(cloud, "ADDRESS", "https://practice.invalid")
    monkeypatch.setattr(files, "version", lambda: ("0.24", "2026-12-30T21:13:35.694Z"))
    window = make_window()
    assert window.width() <= size[0] and window.height() <= size[1]
    assert check.run(app, window) == 0


def test_it_says_what_is_wrong(app, window, monkeypatch, capsys):
    monkeypatch.setattr(files, "version", lambda: ("0.00", ""))
    assert check.run(app, window) == 1 and "the number of this version is missing" in capsys.readouterr().err
