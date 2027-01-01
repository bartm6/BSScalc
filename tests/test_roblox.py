"""Logging in, with a pretend Roblox on this computer that is as strict as the real one, and a pretend browser."""
import base64
import hashlib
import http.client
import http.server
import json
import socket
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

import pytest
from waiting import over, until

from hivehub import cloud, roblox

PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==")
WHOLE = b"the whole character"
OLD = b"how it looked before"


class Roblox:
    """What the pretend Roblox does, and what it was asked."""

    def __init__(self) -> None:
        self.agrees = True  # what you click on the page
        self.broken: set[str] = set()  # the parts that don't work now
        self.sent: dict[str, str] = {}  # what the program asked when you clicked on Log in
        self.codes: list[str] = []
        self.asked: list[str] = []

    def answer(self, path: str, query: dict, form: dict, headers) -> tuple[int, str, bytes]:
        self.asked.append(path)
        if path in self.broken:
            return 500, "text/plain", b"Not now"
        if path == "/v1/token":
            known = base64.urlsafe_b64encode(hashlib.sha256(form["code_verifier"].encode()).digest()).decode().rstrip("=")
            right = form["code"] in self.codes and form["grant_type"] == "authorization_code" and form["client_id"] == roblox.CLIENT
            if not right or known != self.sent["code_challenge"] or not 43 <= len(form["code_verifier"]) <= 128 or "client_secret" in form:
                return 400, "application/json", b'{"error": "invalid_grant"}'
            self.codes.clear()  # it works only once
            return 200, "application/json", b'{"access_token": "a-key", "refresh_token": "another", "expires_in": 899, "id_token": "who.I.am"}'
        if path == "/v1/userinfo":
            if headers["Authorization"] != "Bearer a-key":
                return 401, "application/json", b"{}"
            me = {"sub": "4815", "name": "Zoë the Beekeeper", "nickname": "x", "preferred_username": "zoe_bees", "picture": f"{self.address}/other.png"}
            return 200, "application/json", json.dumps(me).encode()
        if path in ("/users/avatar-headshot", "/users/avatar"):
            size, name = ("150x150", "head") if path.endswith("headshot") else ("420x420", "avatar")
            assert query == {"userIds": "4815", "size": size, "format": "Png", "isCircular": "false"}
            return 200, "application/json", json.dumps({"data": [{"targetId": 4815, "imageUrl": f"{self.address}/{name}.png"}]}).encode()
        return 200, "image/png", {"/head.png": PNG, "/avatar.png": WHOLE}.get(path, OLD)

    def page(self, address: str, **changes: str) -> str:
        """The page where you log in. Gives where it sends the browser after that."""
        there, _, query = address.partition("?")
        self.sent = dict(urllib.parse.parse_qsl(query))
        assert there == f"{self.address}/v1/authorize"
        assert self.sent["client_id"] == roblox.CLIENT and self.sent["response_type"] == "code" and self.sent["scope"] == "openid profile"
        assert self.sent["code_challenge_method"] == "S256" and self.sent["redirect_uri"] == "http://localhost:43117/login"
        self.codes = ["one-time"]
        back = {"code": "one-time"} if self.agrees else {"error": "access_denied", "error_description": "The user denied the request"}
        return f"{self.sent['redirect_uri']}?{urllib.parse.urlencode(back | {'state': self.sent['state']} | changes)}"


@pytest.fixture
def there(monkeypatch):
    here = Roblox()

    class Page(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            asked = urllib.parse.urlsplit(self.path)
            form = self.rfile.read(int(self.headers["Content-Length"] or 0)).decode()
            number, kind, words = here.answer(asked.path, dict(urllib.parse.parse_qsl(asked.query)), dict(urllib.parse.parse_qsl(form)), self.headers)
            self.send_response(number)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(words)))
            self.end_headers()
            self.wfile.write(words)

        do_POST = do_GET

        def log_message(self, *_):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Page)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    here.address = f"http://127.0.0.1:{server.server_port}"
    monkeypatch.setattr(roblox, "ROBLOX", f"{here.address}/v1")
    monkeypatch.setattr(roblox, "PICTURES", f"{here.address}/users")
    here.proofs = []
    monkeypatch.setattr(roblox.cloud, "log_in", lambda proof: here.proofs.append(proof) or "the key of my account")
    yield here
    server.shutdown()
    server.server_close()


@pytest.fixture
def told():
    """What the window hears."""
    return []


@pytest.fixture
def login(there, told):
    made = roblox.Login(lambda name, **details: told.append((name, details)))
    yield made
    made.stop()
    until(place_is_free)


def browse(address: str) -> str:
    with urllib.request.urlopen(address, timeout=10) as page:
        return page.read().decode()


def place_is_free() -> bool:
    try:
        socket.create_connection(("127.0.0.1", roblox.PORT), timeout=1).close()
    except OSError:
        return True
    return False


def test_logging_in(there, told, login):
    page = browse(there.page(login.open()))
    assert "You're logged in" in page and "one-time" not in page
    assert told == [("logged_in", {"login": login, "person": roblox.Person("4815", "Zoë the Beekeeper", "zoe_bees", PNG, "the key of my account")})]
    assert there.proofs == ["who.I.am"]
    until(place_is_free)  # nobody can come in after that


def test_you_say_no(there, told, login):
    there.agrees = False
    assert "You didn't log in" in browse(there.page(login.open()))
    assert told == [("not_logged_in", {"login": login, "why": ""})] and "/v1/token" not in there.asked


def test_only_your_own_page_counts(there, told, login):
    page = login.open()
    for wrong in (there.page(page, state="something else"), there.page(page, state="é"), f"http://localhost:{roblox.PORT}/favicon.ico"):
        with pytest.raises(urllib.error.HTTPError) as problem:
            browse(wrong)
        assert problem.value.code == 404
    assert told == [] and there.asked == []
    assert "You're logged in" in browse(there.page(page))  # it still waits for the right one


def test_opening_it_twice_uses_the_code_once(there, told, login):
    back = urllib.parse.urlsplit(there.page(login.open()))
    both = [http.client.HTTPConnection(back.hostname, back.port, timeout=10) for _ in range(2)]
    for one in both:
        one.connect()
    until(lambda: sum("process_request" in one.name for one in threading.enumerate()) == 2)  # they're both inside before one of them is done
    for one in both:
        one.request("GET", f"{back.path}?{back.query}")
    assert all("You're logged in" in one.getresponse().read().decode() for one in both)
    assert len(told) == 1 and there.asked.count("/v1/token") == 1


def test_every_login_has_its_own_secret(there):
    one, two = roblox.Login(None), roblox.Login(None)
    assert one._secret != two._secret and one._state != two._state and len(one._secret) >= 43


@pytest.mark.parametrize("part", ["/v1/token", "/v1/userinfo"])
def test_roblox_has_a_problem(there, told, login, part):
    there.broken = {part}
    assert "didn't work" in browse(there.page(login.open()))
    (name, details), = told
    assert name == "not_logged_in" and "Try again later" in details["why"]


def test_your_account_cannot_be_reached(there, told, login, monkeypatch):
    def fails(proof):
        raise cloud.NoAnswer("no internet")

    monkeypatch.setattr(cloud, "log_in", fails)
    assert "didn't work" in browse(there.page(login.open()))
    assert told == [("not_logged_in", {"login": login, "why": "HiveHub's server didn't answer right. Try again later."})]


def test_you_can_do_without_a_picture(there, told, login):
    there.broken = {"/users/avatar-headshot"}
    assert "You're logged in" in browse(there.page(login.open()))
    assert told[0][1]["person"].picture == b"" and told[0][1]["person"].name == "Zoë the Beekeeper"


def test_the_other_picture_when_yours_is_not_ready(there, told, login, monkeypatch):
    monkeypatch.setattr(roblox, "picture_of", lambda number: b"")
    browse(there.page(login.open()))
    assert told[0][1]["person"].picture == OLD


def test_stopping(there, told, login):
    back = there.page(login.open())
    login.stop()
    until(place_is_free)
    with pytest.raises(urllib.error.URLError):
        browse(back)
    assert told == [] and there.asked == []


def test_stopping_while_roblox_answers(there, told, login, monkeypatch):
    """The window doesn't listen to it any more, so the page shouldn't say that you're logged in."""
    monkeypatch.setattr(roblox, "_who", lambda code, secret: login.stop() or roblox.Person("1", "a", "a"))
    assert "too old" in browse(there.page(login.open()))


def test_not_waiting_forever(there, told, login, monkeypatch):
    monkeypatch.setattr(login, "PATIENCE", 0.1)
    login.open()
    until(lambda: told)
    assert told == [("not_logged_in", {"login": login, "why": ""})]
    until(place_is_free)


def test_the_window_never_waits_for_the_name_of_this_computer(there, login, monkeypatch):
    monkeypatch.setattr(socket, "getfqdn", lambda *_: pytest.fail("on Windows that can take seconds"))
    login.open()


@pytest.mark.parametrize("answer", [b"", b"[]", b"{}", b"<html>", b'{"access_token": null}'])
def test_a_strange_answer(there, told, login, monkeypatch, answer):
    was = there.answer
    monkeypatch.setattr(there, "answer", lambda path, *rest: (200, "text/html", answer) if path == "/v1/userinfo" else was(path, *rest))
    assert "didn't work" in browse(there.page(login.open()))
    assert told[0][0] == "not_logged_in"


def test_clicking_again_opens_the_same_page_and_waits_longer(there, told, login, monkeypatch):
    monkeypatch.setattr(login, "PATIENCE", 1.0)
    page, start = login.open(), time.monotonic()
    time.sleep(0.6)
    assert login.open() == page and not login.over
    until(lambda: told)
    assert time.monotonic() - start > 1.5 and login.over


def test_another_program_has_the_place(there, told, login):
    login.open()
    with pytest.raises(OSError):
        roblox.Login(lambda *_, **__: None).open()


def test_a_new_look(there, told):
    """It only gets a picture when that is in another place than the last time."""
    person = roblox.Person("4815", "Zoë", "zoe_bees", OLD)
    roblox.look_again(person, lambda name, **details: told.append((name, details)))
    until(lambda: told)
    places = f"{there.address}/head.png", f"{there.address}/avatar.png"
    now = person._replace(picture=PNG, avatar=WHOLE, shown=places)
    assert told == [("picture", {"person": now})]
    for before, pictures in ((now, []), (now._replace(avatar=OLD, shown=(places[0], "somewhere else")), ["/avatar.png"]), (now._replace(picture=b""), ["/head.png"])):
        told.clear(), there.asked.clear()
        roblox.look_again(before, lambda name, **details: told.append((name, details)))
        until(lambda: over("picture"))
        assert there.asked == ["/users/avatar-headshot", *pictures[:1] * ("/head.png" in pictures), "/users/avatar", *pictures[:1] * ("/avatar.png" in pictures)]
        assert told == ([("picture", {"person": now})] if pictures else [])


def test_only_one_of_your_pictures_works(there, told):
    there.broken = {"/users/avatar-headshot"}
    person = roblox.Person("4815", "Zoë", "zoe_bees", OLD, avatar=OLD)
    roblox.look_again(person, lambda name, **details: told.append((name, details)))
    until(lambda: told)
    assert told == [("picture", {"person": person._replace(avatar=WHOLE, shown=("", f"{there.address}/avatar.png"))})]


@pytest.mark.parametrize("broken", [set(), {"/users/avatar-headshot", "/users/avatar"}, {"/head.png", "/avatar.png"}])
def test_no_news_when_it_looks_the_same_or_there_is_no_internet(there, told, broken):
    there.broken = broken
    places = (f"{there.address}/head.png", f"{there.address}/avatar.png") if not broken else ("", "")
    roblox.look_again(roblox.Person("4815", "Zoë", "zoe_bees", PNG, avatar=WHOLE, shown=places), lambda *_, **__: told.append("something"))
    until(lambda: over("picture"))
    assert told == []
