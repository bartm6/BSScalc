"""Finding a newer version, and putting it in the place of the old one."""
import functools
import hashlib
import http.server
import json
import threading
import time
from types import SimpleNamespace

import pytest
from waiting import over, until

from hivehub import update

NEW = b"the new program" * 1000


@pytest.fixture
def releases(tmp_path, monkeypatch):
    """A releases page like the one on GitHub, but on this computer."""
    folder = tmp_path / "releases"
    (folder / "latest" / "download").mkdir(parents=True)
    (folder / "download" / "v0.02").mkdir(parents=True)
    (folder / "download" / "v0.02" / "HiveHub.exe").write_bytes(NEW)

    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *_):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(folder)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    address = f"http://127.0.0.1:{server.server_port}"
    monkeypatch.setattr(update, "RELEASES", address)
    monkeypatch.setattr(update, "NEWEST", f"{address}/latest/download/version.json")

    def publish(**changes):
        about = {"version": "0.02", "updatedAt": "2026-12-28T15:00:00.000Z", "size": len(NEW), "sha256": hashlib.sha256(NEW).hexdigest()}
        (folder / "latest" / "download" / "version.json").write_text(json.dumps(about | changes), encoding="utf-8")

    publish()
    yield publish
    server.shutdown()


@pytest.fixture
def program(tmp_path, monkeypatch):
    """The program that is running now."""
    here = tmp_path / "HiveHub.exe"
    here.write_bytes(b"the old program")
    monkeypatch.setattr(update, "program", lambda: here)
    return here


def test_which_version_is_newer():
    versions = ["0.01", "0.02", "0.09", "0.10", "0.99", "0.100", "1.00"]
    assert sorted(reversed(versions), key=update.number) == versions


def test_download_and_replace(releases, program):
    found, parts = update.newest(), []
    new = program.with_suffix(".new")
    update.download(found, new, parts.append)
    update.replace(program, new)
    assert program.read_bytes() == NEW and parts[-1] == 1.0
    assert program.with_suffix(".old").read_bytes() == b"the old program"


def install(program, version="0.01"):
    """Everything that the program tells while it updates."""
    told, done = [], threading.Event()

    def tell(name, **details):
        told.append((name, details))
        if name in ("updated", "not_updated"):
            done.set()

    updates = update.Updates(version, tell)
    updates.found = update.newest()
    updates.install()
    assert done.wait(20)
    return told


def test_the_whole_update(releases, program):
    told = install(program)
    assert told[-1] == ("updated", {}) and told[0][0] == "updating"
    assert program.read_bytes() == NEW


@pytest.mark.parametrize("wrong", [{"sha256": "0" * 64}, {"size": 5}])
def test_a_wrong_download_changes_nothing(releases, program, wrong):
    releases(**wrong)
    assert install(program)[-1][0] == "not_updated"
    assert program.read_bytes() == b"the old program" and [file.name for file in program.parent.glob("HiveHub.*")] == ["HiveHub.exe"]


@pytest.mark.parametrize("version, told", [("0.01", ["newer"]), ("0.02", []), ("0.10", [])])
def test_it_only_tells_about_newer_versions(releases, program, monkeypatch, version, told):
    got = []
    updates = update.Updates(version, lambda name, **_: got.append(name))
    wait = updates._hurry.wait
    monkeypatch.setattr(updates._hurry, "wait", lambda _: wait(0.02))  # so that it doesn't take 2 minutes
    updates.start()
    until(lambda: updates.looked)
    time.sleep(0.3)  # it looks a few more times, and says it only once
    updates.stop()
    assert updates.looked and got == told


def test_it_looks_when_you_come_back(releases, program, monkeypatch):
    """You publish a version, and see it as soon as you open the window again."""
    got, looks, newest = [], [], update.newest
    monkeypatch.setattr(update, "newest", lambda: (looks.append(1), newest())[1])
    updates = update.Updates("0.02", lambda name, **details: got.append(details["version"]))
    updates.start()
    until(lambda: updates.looked)
    releases(version="0.03")
    updates.look_now()  # so soon after the last time it doesn't
    time.sleep(0.2)
    assert len(looks) == 1 and not got
    monkeypatch.setattr(updates, "SOONEST", 0)
    updates.look_now()
    until(lambda: got)
    updates.stop()
    until(lambda: over("updates"))
    assert got == ["0.03"] and len(looks) == 2


def test_with_a_line_it_does_not_have_to_look(releases, program, monkeypatch):
    """Then Cloudflare says it. But it looks once an hour, to be sure."""
    looks, newest = [], update.newest
    monkeypatch.setattr(update, "newest", lambda: (looks.append(1), newest())[1])
    updates = update.Updates("0.02", lambda *_, **__: None)
    pauses, wait = [], updates._hurry.wait
    monkeypatch.setattr(updates._hurry, "wait", lambda seconds: (pauses.append(seconds), wait(0.01)))
    now = time.monotonic()
    monkeypatch.setattr(update, "time", SimpleNamespace(time=time.time, monotonic=lambda: time.monotonic() - now + 5))  # the computer just started
    updates.told = True
    updates.start()
    until(lambda: len(pauses) > 10)
    assert len(looks) == 1  # when it starts it always looks
    updates._tried -= updates.SURE
    until(lambda: len(looks) == 2)
    so_far = len(pauses)
    until(lambda: len(pauses) > so_far + 5)
    assert len(looks) == 2
    updates.told = False  # the line is gone
    until(lambda: len(looks) > 4)
    updates.stop()
    until(lambda: over("updates"))


def test_cloudflare_says_it(releases, program, monkeypatch):
    """You hear it at once then. GitHub can still say the version before that one for a while."""
    got = []
    updates = update.Updates("0.01", lambda name, **about: got.append((name, *about.values())))
    newer = update.newest() | {"version": "0.03"}
    updates.heard(newer)
    updates.heard(newer)  # the line was gone for a moment
    updates._take(update.newest())
    assert got == [("newer", "0.03")] and updates.found == newer
    for wrong in (None, [], {}, {"version": "0.04"}, newer | {"version": "0.04/../v0.05"}, newer | {"version": "0.04", "sha256": "x"}, newer | {"version": "0.04", "size": 0}):
        updates.heard(wrong)
    updates.busy = True
    updates.heard(newer | {"version": "0.05"})  # it's getting 0.03 now. After that it hears this again
    assert len(got) == 1 and updates.found == newer
    updates.busy = False
    updates.heard(newer | {"version": "0.05"})
    assert got[1:] == [("newer", "0.05")]
    monkeypatch.setattr(update, "program", lambda: None)  # from the source files there is nothing to replace
    updates.heard(newer | {"version": "0.06"})
    assert len(got) == 2


def test_the_window_shows_it(window, program):
    window._on_newest({"version": "99.01", "updatedAt": "", "size": 5, "sha256": "f" * 64})
    assert window.prompt.open and window.prompt.lines == ["Version 99.01 is ready."]


def test_nothing_of_an_update_stays_behind(tmp_path, monkeypatch):
    keep = ["HiveHub.exe", "Something.old", "HiveHub.older", "notes.new"]
    for name in (*keep, "HiveHub.old", "HiveHub.old3", "HiveHub.new"):
        (tmp_path / name).write_bytes(b"x")
    monkeypatch.setattr(update, "program", lambda: tmp_path / "HiveHub.exe")
    update.clean_up()
    until(lambda: {file.name for file in tmp_path.iterdir()} == set(keep))
