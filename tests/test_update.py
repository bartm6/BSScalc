"""Finding a newer version, and putting it in the place of the old one."""
import functools
import hashlib
import http.server
import json
import threading

import pytest

from bbscalc import update

NEW = b"the new program" * 1000


@pytest.fixture
def releases(tmp_path, monkeypatch):
    """A releases page like the one on GitHub, but on this computer."""
    folder = tmp_path / "releases"
    (folder / "latest" / "download").mkdir(parents=True)
    (folder / "download" / "v0.02").mkdir(parents=True)
    (folder / "download" / "v0.02" / "BBScalc.exe").write_bytes(NEW)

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
    here = tmp_path / "BBScalc.exe"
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
    assert program.read_bytes() == b"the old program" and [file.name for file in program.parent.glob("BBScalc.*")] == ["BBScalc.exe"]


@pytest.mark.parametrize("version, told", [("0.01", ["newer"]), ("0.02", []), ("0.10", [])])
def test_it_only_tells_about_newer_versions(releases, program, monkeypatch, version, told):
    got = []
    updates = update.Updates(version, lambda name, **_: got.append(name))
    wait = updates._stop.wait
    monkeypatch.setattr(updates._stop, "wait", lambda _: wait(0.02))  # so that it doesn't take half an hour
    updates.start()
    for _ in range(500):
        if updates.looked:
            break
        wait(0.02)
    wait(0.3)  # it looks a few more times, and says it only once
    updates.stop()
    assert updates.looked and got == told
