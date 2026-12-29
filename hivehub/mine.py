"""What is really yours: the hive, the Sticker Book and the Sticker Stack that Collect data found the last time.

It's on this computer, and when you are logged in it's in your account too (cloud.py).
"""
from __future__ import annotations

import json
import logging
import time

from . import files
from .hive import NOTHING, Contents
from .stickers import Album

log = logging.getLogger(__name__)


class Mine:
    def __init__(self) -> None:
        self.hive = NOTHING  # without what you changed in it after that
        self.album = Album()
        self.owner = ""  # the number of who was logged in when it was collected, or nothing when that was nobody
        self.when = 0.0  # when it was collected, by the clock of this computer. 0 when nothing was collected yet
        self.saved = 0  # the same by the clock of your account. 0 when it isn't in there yet

    def found(self, owner: str) -> None:
        """Some of it was collected just now."""
        self.owner, self.when, self.saved = owner, time.time(), 0

    # ---------------------------------------------------------- and your account

    def is_of(self, person: str) -> bool:
        """When nobody was logged in, it's of who logs in first."""
        return self.owner in ("", person)

    def is_new_for(self, person: str) -> bool:
        """Whether it still has to go to the account of this person."""
        return bool(self.when) and not self.saved and self.is_of(person)

    def letter(self) -> dict:
        return {"age": max(0.0, time.time() - self.when), **self._things()}

    def take(self, person: str, collected: int, things: dict | None) -> bool:
        """What the account of this person says. `things` is something newer than what is here. Gives whether that took its place."""
        if things is None and self.is_of(person):
            self.owner, self.saved = person, collected
            return False
        self._put(things or {})  # without something newer, what is here is from somebody else
        self.owner, self.when, self.saved = person, time.time() if things else 0.0, collected
        return True

    # ---------------------------------------------------------- on this computer

    def _things(self) -> dict:
        return {"hive": self.hive.bees(), "book": self.album.book, "stack": self.album.stack}

    def _put(self, things: dict) -> None:
        self.hive = Contents.of(things.get("hive") or [])
        self.album.book = self.album.stack = None
        self.album.put({"Book": things.get("book"), "Stack": things.get("stack")})

    def text(self) -> str:
        """To save it."""
        return json.dumps({"owner": self.owner, "when": self.when, "saved": self.saved, **self._things()}, ensure_ascii=False)

    def load(self) -> None:
        text = files.saved("mine")
        try:
            if text is None:
                return self._load_from_before()
            found = json.loads(text)
            self._put(found)
            self.owner, self.when, self.saved = str(found["owner"]), float(found["when"]), int(found["saved"])
        except (ValueError, LookupError, TypeError, AttributeError):
            log.exception("What you collected couldn't be read")

    def _load_from_before(self) -> None:
        """Until version 0.14 it was in two files. And until version 0.12 the hive that you collected was the only one."""
        name = "hive" if files.saved("collected") is None else "collected"
        hive = Contents.read(files.saved(name))
        if name == "collected" or any("Bond" in bee for bee in hive.cells.values()):  # only the macro reads that
            self.hive = hive
        self.album.load(files.saved("stickers"))
        if self.hive.cells or self.album.book or self.album.stack:
            self.when = max(files.saved_at(name), files.saved_at("stickers"))
