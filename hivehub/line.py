"""The line to Cloudflare. It's there as long as HiveHub is open and you are logged in.

Over it comes at once what happens with your trades, and that there is a newer version of HiveHub (worker/switchboard.js). And as
long as it's there, other people see in the Market that you have HiveHub open.
"""
from __future__ import annotations

import json
import logging
import random
import socket
import threading
import urllib.parse
from typing import TYPE_CHECKING, Callable

import websocket

from . import cloud, files
from .web import safe_context

if TYPE_CHECKING:
    from .roblox import Person

log = logging.getLogger(__name__)


def dial(address: str, key: str, patience: float) -> websocket.WebSocket:
    """The library could make the connection too, but that asks things of it that not every Windows has."""
    where = urllib.parse.urlsplit(address)
    safe = where.scheme == "https"
    wire = socket.create_connection((where.hostname, where.port or (443 if safe else 80)), patience)
    try:
        if safe:
            wire = safe_context().wrap_socket(wire, server_hostname=where.hostname)
        return websocket.create_connection(address.replace("http", "ws", 1), patience, socket=wire, header=[f"Authorization: Bearer {key}"])
    except BaseException:
        wire.close()
        raise


def _hang_up(line: websocket.WebSocket) -> None:
    """Says goodbye first, so that nobody thinks that you're still there."""
    try:
        line.send_close()
        line.sock.shutdown(socket.SHUT_RDWR)
    except (websocket.WebSocketException, OSError, AttributeError):  # it was gone already
        pass
    line.shutdown()


class _Talk(threading.Thread):
    """For one person, until they log out."""

    QUIET, PATIENCE = 60, 20  # seconds without a word before it says something itself, and that it waits for an answer
    AGAIN, MOST = 2, 120  # seconds before it tries it again, the first time and at most

    def __init__(self, person: Person, tell: Callable[..., None]) -> None:
        super().__init__(name="line", daemon=True)
        self._person, self._tell = person, tell
        self._over = threading.Event()
        self._line: websocket.WebSocket | None = None

    def hang_up(self) -> None:
        self._over.set()
        line = self._line
        if line:
            _hang_up(line)

    def run(self) -> None:
        wait = self.AGAIN
        while not self._over.is_set():
            try:
                self._line = dial(f"{cloud.ADDRESS}/line?version={files.version()[0]}", self._person.key, self.PATIENCE)
                log.info("There is a line")
                wait = self.AGAIN
                self._listen()
            except websocket.WebSocketBadStatusException as problem:
                if problem.status_code == 401:
                    log.info("You have to log in again: the line didn't take your key")
                    self._tell("key_ended", person=self._person)
                    return
                log.info("There is no line: %s", problem)
            except (websocket.WebSocketException, OSError, ValueError) as problem:
                if not self._over.is_set():
                    log.info("There is no line: %r", problem)
            finally:
                self._close()
            self._over.wait(wait * random.uniform(1, 1.5))  # so that not everybody comes back at the same moment
            wait = min(self.MOST, wait * 2)

    def _listen(self) -> None:
        asked = False
        while not self._over.is_set():
            self._line.settimeout(self.PATIENCE if asked else self.QUIET)
            try:
                said = self._line.recv()
            except websocket.WebSocketTimeoutException:
                if asked:
                    raise  # nobody is there anymore
                self._line.send("ping")
                asked = True
                continue
            asked = False
            if not said:
                raise websocket.WebSocketConnectionClosedException("the other side hung up")
            words = {} if said == "pong" else json.loads(said)
            if "trades" in words:  # and `you` is how you stand in the Market, when there is something to say about that
                self._tell("trades", person=self._person, trades=list(words["trades"]), you=dict(words.get("you") or {}))
            if "newest" in words:
                self._tell("newest", said=words["newest"])

    def _close(self) -> None:
        line, self._line = self._line, None
        if line:
            _hang_up(line)


class Line:
    def __init__(self, tell: Callable[..., None]) -> None:
        self._tell = tell
        self._talk: _Talk | None = None
        self._person: Person | None = None

    def follow(self, person: Person | None) -> None:
        """Somebody logged in or out, or it's the same person with another picture."""
        if (person and person.key) == (self._person and self._person.key):
            return
        self.hang_up()
        self._person = person
        if person:
            self._talk = _Talk(person, self._tell)
            self._talk.start()

    def hang_up(self) -> None:
        if self._talk:
            self._talk.hang_up()
        self._talk = self._person = None
