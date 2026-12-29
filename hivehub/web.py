"""Asks something on the internet. Only the search for a newer version and the login with Roblox do that."""
from __future__ import annotations

import ssl
import urllib.parse
import urllib.request

from . import NAME


def ask(address: str, form: dict[str, str] | None = None, seconds: float = 20, **headers: str):
    """The answer of a page, to read from. With a form, that is sent to it."""
    safe = None
    if address.startswith("https:"):
        safe = ssl.create_default_context()
        try:
            import certifi

            safe.load_verify_locations(certifi.where())
        except (ImportError, OSError):
            pass  # then only with the certificates of Windows itself
    asked = urllib.request.Request(
        address, urllib.parse.urlencode(form).encode() if form else None, {"User-Agent": NAME, "Cache-Control": "no-cache", **headers}
    )
    return urllib.request.urlopen(asked, timeout=seconds, context=safe)
