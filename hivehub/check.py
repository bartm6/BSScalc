"""HiveHub.exe --check tries whether the finished program has everything it needs. GitHub does that before it publishes one."""
from __future__ import annotations

import logging
import ssl
import sys

import numpy as np
from PySide6.QtCore import QPoint
from PySide6.QtGui import QColor, QFontInfo, QImage, QPainter

from . import cloud, files, theme
from .draw import picture, write
from .macro import Macro
from .tools import Tools

log = logging.getLogger(__name__)


def _drawn(text: str) -> np.ndarray:
    """A line of text like the game shows it."""
    image = QImage(420, 48, QImage.Format.Format_RGB888)
    image.fill(QColor(theme.YELLOW))
    p = QPainter(image)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    write(p, text, 210, 24, 30, theme.INK)
    p.end()
    rows = np.frombuffer(image.constBits(), np.uint8).reshape(48, image.bytesPerLine())
    return rows[:, : 420 * 3].reshape(48, 420, 3)[:, :, ::-1].copy()


def _try_everything(window) -> None:
    from .reader import Reader

    version, _ = files.version()
    assert version != "0.00", "the number of this version is missing"
    assert cloud.ADDRESS.startswith("https://"), "the address of your account is missing, see hivehub/cloud.json"
    Macro(files.built_in(), Tools.names())
    reader = Reader()
    for text in ("Spicy Bee (Lvl 15)", "+22% Gather Amount"):
        found = reader.line(_drawn(text))
        assert found.replace(" ", "") == text.replace(" ", ""), f"{text!r} was read as {found!r}"
    for kind, name in (("bees", "Spicy"), ("bees", "Photon"), ("bees", "Tadpole"), ("buffs", "Tabby Love"), ("badges", "Hive Hub Cadet"), ("equipment", "Helmet")):
        assert picture(kind, name), f"the picture of {name} is missing"
    for kind, family in theme.GAME.items():
        assert QFontInfo(theme.game_font(kind, 20)).family().startswith(family), f"the font {family} is missing"
    ssl.create_default_context()
    window.show()
    shown = window.grab().toImage()  # that is small at GitHub, because the screen there is 1024 x 768
    assert shown.width() > 600 and shown.pixelColor(QPoint(200, 4)) == QColor(theme.YELLOW), "the window looks wrong"
    window.hive.put({"Column": 1, "Row": 1, "Bee": "Spicy", "Level": 15})
    window.side.open((0, 0))
    for tab in range(len(window.tabs.names)):  # they all need files of their own
        window.tabs.go(tab)
        window.grab()
    window.tabs.go(2)
    window.character.tabs.go(1)
    window.grab()


def run(app, window) -> int:
    """0 when everything works, like other programs do it."""
    try:
        _try_everything(window)
    except Exception as problem:
        log.exception("The check failed")
        print(f"The check failed: {problem}", file=sys.stderr or sys.__stderr__)
        return 1
    finally:
        window.close()
        app.processEvents()
    log.info("The check went well")
    return 0
