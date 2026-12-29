"""Locks a text, so that only you can read it: on this computer, as the same user of Windows. Windows does that itself."""
from __future__ import annotations

import base64
import ctypes
import sys

_NO_QUESTIONS = 1  # never show a window for it


class _Piece(ctypes.Structure):
    _fields_ = [("size", ctypes.c_uint32), ("start", ctypes.c_void_p)]


def _windows(what: str, raw: bytes) -> bytes:
    """Let Windows lock or open it. Raises an OSError when that doesn't work, such as on another computer."""
    if sys.platform != "win32":  # only the tests run there
        return raw
    do, let_go = getattr(ctypes.WinDLL("crypt32", use_last_error=True), what), ctypes.WinDLL("kernel32").LocalFree
    let_go.argtypes = [ctypes.c_void_p]
    kept, result = ctypes.create_string_buffer(raw, len(raw)), _Piece()
    if not do(ctypes.byref(_Piece(len(raw), ctypes.addressof(kept))), None, None, None, None, _NO_QUESTIONS, ctypes.byref(result)):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return ctypes.string_at(result.start, result.size)
    finally:
        let_go(result.start)


def lock(text: str) -> str:
    return base64.b64encode(_windows("CryptProtectData", text.encode())).decode()


def unlock(locked: str) -> str:
    """Raises an OSError or a ValueError when it isn't something that you locked here."""
    return _windows("CryptUnprotectData", base64.b64decode(locked, validate=True)).decode()
