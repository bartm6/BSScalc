"""Asks something on the internet. Only the search for a newer version, the login with Roblox, your account and the Market do that.
What is new comes over a line that stays open, see line.py."""
from __future__ import annotations

import json
import ssl
import urllib.parse
import urllib.request
from functools import lru_cache

from . import NAME


@lru_cache(maxsize=1)
def safe_context() -> ssl.SSLContext:
    """For https: it checks that the other side is really who it says. Reading all certificates takes a while, so that's done once."""
    safe = ssl.create_default_context()
    try:
        import certifi

        safe.load_verify_locations(certifi.where())
    except (ImportError, OSError):
        pass  # then only with the certificates of Windows itself
    return safe


def ask(address: str, form: dict[str, str] | None = None, seconds: float = 20, way: str | None = None, letter: dict | None = None, **headers: str):
    """The answer of a page, to read from. A form or a letter is sent to it."""
    safe = safe_context() if address.startswith("https:") else None
    sent = urllib.parse.urlencode(form).encode() if form else None
    if letter is not None:
        sent, headers = json.dumps(letter, ensure_ascii=False).encode(), {"Content-Type": "application/json", **headers}
    asked = urllib.request.Request(address, sent, {"User-Agent": NAME, "Cache-Control": "no-cache", **headers}, method=way)
    return urllib.request.urlopen(asked, timeout=seconds, context=safe)
