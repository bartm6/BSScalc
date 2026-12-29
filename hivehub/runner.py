"""Plays the macro in the background when you press Collect data."""
from __future__ import annotations

import logging
import threading
from typing import Callable

from .macro import Macro, line_of
from .reader import Reader
from .tools import Finished, GameClosed, Stopped, Tools

log = logging.getLogger(__name__)


class Runner:
    """`tell` is called from the background thread with the name of an event and its details:
    say(text), row(values), free, paused, resumed and finished(how, title, detail)."""

    def __init__(self, game, camera: Callable, tell: Callable[..., None]) -> None:
        self._game, self._camera, self._tell = game, camera, tell
        self._reader: Reader | None = None
        self._second: Reader | None = None  # reads what the macro already saw, while the macro goes on
        self._loading = threading.Lock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def reader(self) -> Reader:
        with self._loading:
            if self._reader is None:
                self._reader = Reader()
            return self._reader

    def second_reader(self) -> Reader:
        with self._loading:
            if self._second is None:
                self._second = Reader()
            return self._second

    def warm_up(self) -> None:
        """Load the reader now, so that it doesn't have to happen after you press Collect data."""

        def load():
            try:
                self.reader().warm_up()
                self.second_reader().warm_up()
            except Exception:
                log.exception("The reader couldn't be loaded")

        threading.Thread(target=load, name="warm up", daemon=True).start()

    def prepare(self) -> None:
        """Just before start(). A stop in between also counts."""
        self._stop.clear()
        self._game.stop_key_pressed()  # forget an earlier press

    def start(self, macro: Macro) -> None:
        self._thread = threading.Thread(target=self._run, args=(macro,), name="collect data", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def wait_until_done(self, seconds: float) -> None:
        if self._thread:
            self._thread.join(seconds)

    def _run(self, macro: Macro) -> None:
        how, title, detail, camera = "done", "Done.", "", None
        log.info("Playing %r", macro.name)
        try:
            if not self._game.bring_to_front() and not self._game.find():
                raise GameClosed
            camera = self._camera()
            tools = Tools(self._game, camera, self.reader(), self._stop, self._tell, self.second_reader())
            tools.wait(0.15)  # also waits for a click on Roblox if Windows didn't put it in front
            macro.play(tools.words(), lambda: tools.wait(0), tools.close)
        except Finished as end:
            how, title, detail = "done" if end.ok else "failed", end.title, end.detail
        except Stopped:
            how, title = "stopped", "Stopped."
        except GameClosed:
            how, title = "closed", "Roblox isn't open."
            detail = "Start Bee Swarm Simulator, then press Collect data again."
        except Exception as problem:
            log.exception("The macro stopped because of a mistake")
            line = line_of(problem)
            how, title = "failed", f"The macro stopped at line {line}." if line else "Something went wrong."
            detail = f"{type(problem).__name__}: {problem}"[:300]
        finally:
            self._game.let_go()
            if camera:
                camera.close()
            log.info("Finished: %s %s %s", how, title, detail)
            self._tell("finished", how=how, title=title, detail=detail)
