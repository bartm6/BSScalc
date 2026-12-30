"""Starts the program."""
from __future__ import annotations

import ctypes
import logging
import sys
from logging.handlers import RotatingFileHandler

from PySide6.QtWidgets import QApplication, QMessageBox

from . import NAME
from .files import FOLDER, bring_along, forget_pictures


def _write_a_log() -> None:
    """Problems go to log.txt, because there is no black window to read them in."""
    FOLDER.mkdir(parents=True, exist_ok=True)
    file = RotatingFileHandler(FOLDER / "log.txt", maxBytes=1_000_000, backupCount=1, encoding="utf-8")
    logging.basicConfig(handlers=[file], level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    def unexpected(kind, problem, trace):
        logging.critical("Unexpected error", exc_info=(kind, problem, trace))
        if QApplication.instance():
            QMessageBox.critical(None, NAME, f"Something went wrong: {problem}\n\nDetails are in {FOLDER / 'log.txt'}")

    sys.excepthook = unexpected


def main() -> int:
    if sys.platform != "win32":
        print(f"{NAME} only works on Windows.")
        return 1
    sys.setswitchinterval(0.0005)  # so the window never has to wait for what goes on in the background
    bring_along()
    forget_pictures()
    _write_a_log()
    # Gives the program its own icon in the taskbar instead of Python's.
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(NAME)
    app = QApplication(sys.argv)

    from . import theme, update
    from .game import Camera, Game
    from .shape import Shape
    from .window import Window

    theme.dress(app)
    game = Game()
    window = Window(game, lambda: Camera(game))
    if "--check" in sys.argv:
        from .check import run

        return run(app, window)
    update.clean_up()
    window.shape = Shape(window)
    window.show()
    result = app.exec()
    if not window.updates.done:  # otherwise that file is the newer version, and it's starting now
        update.take_new_name()
    return result


if __name__ == "__main__":
    sys.exit(main())
