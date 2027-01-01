"""How the tests wait for HiveHub. Another computer can be much slower, or do things in another order. So they never wait for some
time, but always until something really happened."""
import threading
import time

from PySide6.QtWidgets import QApplication

_start, _started = threading.Thread.start, []


def _count(thread) -> None:
    _started.append(thread.name)
    _start(thread)


threading.Thread.start = _count


def until(true, seconds=10) -> None:
    end = time.monotonic() + seconds
    while not true():
        assert time.monotonic() < end, "it took too long"
        if QApplication.instance():
            QApplication.processEvents()
        time.sleep(0.002)


def over(*names) -> bool:
    """Whether the threads with these names are over."""
    return not any(one.name in names for one in threading.enumerate())


def settle(*names) -> None:
    """Until those threads are over, and HiveHub did something with what they found. That can start the next one, and so on. So it's
    only done when nothing was started anymore."""
    for _ in range(100):
        until(lambda: over(*names))
        before = len(_started)
        QApplication.sendPostedEvents()  # everything that they said
        QApplication.processEvents()
        if len(_started) == before:
            return
    raise AssertionError("it goes on and on")
