"""The Roblox window: where it is, whether it is in front, and pressing keys and the mouse in it.

This sends ordinary key presses and clicks through Windows, just like a keyboard and a
mouse do. It never reads or changes anything inside Roblox.
"""
from __future__ import annotations

import ctypes
import os
import time
from ctypes import wintypes

import numpy as np

# Keyboard positions (scan codes). Roblox listens to these, not to typed letters.
KEYS = {
    "esc": 0x01, "1": 0x02, "2": 0x03, "3": 0x04, "4": 0x05, "5": 0x06, "6": 0x07, "7": 0x08,
    "8": 0x09, "9": 0x0A, "0": 0x0B, "tab": 0x0F, "q": 0x10, "w": 0x11, "e": 0x12, "r": 0x13,
    "t": 0x14, "y": 0x15, "u": 0x16, "i": 0x17, "o": 0x18, "p": 0x19, "enter": 0x1C, "a": 0x1E,
    "s": 0x1F, "d": 0x20, "f": 0x21, "g": 0x22, "h": 0x23, "j": 0x24, "k": 0x25, "l": 0x26,
    "shift": 0x2A, "z": 0x2C, "x": 0x2D, "c": 0x2E, "v": 0x2F, "b": 0x30, "n": 0x31, "m": 0x32,
    ",": 0x33, ".": 0x34, "/": 0x35, "space": 0x39, "f11": 0x57,
    # These four need the "extended" flag, added below.
    "up": 0x148, "left": 0x14B, "right": 0x14D, "down": 0x150, "pageup": 0x149, "pagedown": 0x151,
}  # fmt: skip

STOP_KEY, STOP_KEY_CODE = "F3", 0x72

# The normal Roblox player, and the frame that the Microsoft Store version runs in.
ROBLOX_PROGRAMS = ("robloxplayerbeta.exe", "applicationframehost.exe")

_INPUT_MOUSE, _INPUT_KEYBOARD = 0, 1
_KEY_EXTENDED, _KEY_UP, _KEY_SCANCODE = 0x1, 0x2, 0x8
_MOUSE_MOVE, _LEFT_DOWN, _LEFT_UP, _MOUSE_WHEEL = 0x1, 0x2, 0x4, 0x800


class _MouseInput(ctypes.Structure):
    _fields_ = [
        ("dx", ctypes.c_int32), ("dy", ctypes.c_int32), ("mouseData", ctypes.c_uint32),
        ("dwFlags", ctypes.c_uint32), ("time", ctypes.c_uint32), ("dwExtraInfo", ctypes.c_size_t),
    ]  # fmt: skip


class _KeyInput(ctypes.Structure):
    _fields_ = [
        ("wVk", ctypes.c_uint16), ("wScan", ctypes.c_uint16), ("dwFlags", ctypes.c_uint32),
        ("time", ctypes.c_uint32), ("dwExtraInfo", ctypes.c_size_t),
    ]  # fmt: skip


class _InputUnion(ctypes.Union):
    _fields_ = [("mi", _MouseInput), ("ki", _KeyInput)]


class _Input(ctypes.Structure):
    _anonymous_ = ("union",)
    _fields_ = [("type", ctypes.c_uint32), ("union", _InputUnion)]


def colour_title(window: int, back: str, text: str) -> None:
    """Give the title bar of a window the colours of what is below it. Only Windows 11 can do that."""
    for number, colour in ((35, back), (36, text)):
        red, green, blue = (int(colour[i : i + 2], 16) for i in (1, 3, 5))
        value = ctypes.c_uint32(red | green << 8 | blue << 16)
        try:
            ctypes.windll.dwmapi.DwmSetWindowAttribute(wintypes.HWND(window), number, ctypes.byref(value), 4)
        except (AttributeError, OSError):
            return


class _BitmapInfo(ctypes.Structure):
    _fields_ = [
        ("size", ctypes.c_uint32), ("width", ctypes.c_int32), ("height", ctypes.c_int32), ("planes", ctypes.c_uint16),
        ("bits", ctypes.c_uint16), ("compression", ctypes.c_uint32), ("bytes", ctypes.c_uint32), ("x", ctypes.c_int32),
        ("y", ctypes.c_int32), ("used", ctypes.c_uint32), ("important", ctypes.c_uint32), ("colours", ctypes.c_uint32),
    ]  # fmt: skip


class _Monitor(ctypes.Structure):
    _fields_ = [("size", ctypes.c_uint32), ("whole", wintypes.RECT), ("free", wintypes.RECT), ("flags", ctypes.c_uint32)]


def _load_windows():
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
    H, B, U, I, D = wintypes.HWND, wintypes.BOOL, ctypes.c_uint, ctypes.c_int, wintypes.HANDLE
    for function, result, arguments in (
        (user32.GetWindowTextW, I, [H, wintypes.LPWSTR, I]),
        (user32.IsWindowVisible, B, [H]),
        (user32.IsWindow, B, [H]),
        (user32.IsIconic, B, [H]),
        (user32.GetWindowThreadProcessId, wintypes.DWORD, [H, ctypes.POINTER(wintypes.DWORD)]),
        (user32.GetClientRect, B, [H, ctypes.POINTER(wintypes.RECT)]),
        (user32.ClientToScreen, B, [H, ctypes.POINTER(wintypes.POINT)]),
        (user32.GetForegroundWindow, H, []),
        (user32.SetForegroundWindow, B, [H]),
        (user32.BringWindowToTop, B, [H]),
        (user32.ShowWindow, B, [H, I]),
        (user32.SetWindowPos, B, [H, H, I, I, I, I, U]),
        (user32.SetWindowDisplayAffinity, B, [H, wintypes.DWORD]),
        (user32.GetDpiForWindow, U, [H]),
        (user32.MonitorFromWindow, D, [H, wintypes.DWORD]),
        (user32.GetMonitorInfoW, B, [D, ctypes.POINTER(_Monitor)]),
        (user32.GetAsyncKeyState, ctypes.c_short, [I]),
        (user32.SetCursorPos, B, [I, I]),
        (user32.SendInput, U, [U, ctypes.POINTER(_Input), I]),
        (user32.MapVirtualKeyW, U, [U, U]),
        (user32.WindowFromPoint, H, [wintypes.POINT]),
        (user32.GetAncestor, H, [H, U]),
        (user32.PrintWindow, B, [H, D, U]),
        (gdi32.CreateCompatibleDC, D, [D]),
        (gdi32.DeleteDC, B, [D]),
        (gdi32.CreateDIBSection, D, [D, ctypes.POINTER(_BitmapInfo), U, ctypes.POINTER(ctypes.c_void_p), D, wintypes.DWORD]),
        (gdi32.SelectObject, D, [D, D]),
        (gdi32.DeleteObject, B, [D]),
        (gdi32.GdiFlush, B, []),
        (kernel32.OpenProcess, wintypes.HANDLE, [wintypes.DWORD, B, wintypes.DWORD]),
        (kernel32.CloseHandle, B, [wintypes.HANDLE]),
        (
            kernel32.QueryFullProcessImageNameW,
            B,
            [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)],
        ),
    ):
        function.restype, function.argtypes = result, arguments
    return user32, kernel32, gdi32


class Game:
    """Everything the rest of the program needs from the Roblox window."""

    def __init__(self) -> None:
        self._user32, self._kernel32, self._gdi32 = _load_windows()
        self._callback = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        self._user32.EnumWindows.argtypes = [self._callback, wintypes.LPARAM]
        self._window = None
        self.held: list[str] = []  # keys that are down right now
        self.mouse_held = False

    # ---------------------------------------------------------- the window

    def find(self) -> bool:
        """Look for the Roblox window. True when there is one."""
        if self._window and self._user32.IsWindow(self._window):
            return True
        found = {}

        def check(window, _):
            title = ctypes.create_unicode_buffer(64)
            self._user32.GetWindowTextW(window, title, 64)
            if title.value == "Roblox" and self._user32.IsWindowVisible(window):
                found.setdefault(self._program(window), window)
            return True

        self._user32.EnumWindows(self._callback(check), 0)
        self._window = next((found[name] for name in ROBLOX_PROGRAMS if name in found), None)
        return self._window is not None

    def _program(self, window) -> str:
        """The file name of the program that a window belongs to."""
        number = wintypes.DWORD()
        self._user32.GetWindowThreadProcessId(window, ctypes.byref(number))
        process = self._kernel32.OpenProcess(0x1000, False, number.value)  # may ask its name, nothing more
        if not process:
            return ""
        try:
            path, length = ctypes.create_unicode_buffer(1024), wintypes.DWORD(1024)
            ok = self._kernel32.QueryFullProcessImageNameW(process, 0, path, ctypes.byref(length))
            return os.path.basename(path.value).lower() if ok else ""
        finally:
            self._kernel32.CloseHandle(process)

    def in_front(self) -> bool:
        return bool(self._window) and self._user32.GetForegroundWindow() == self._window

    def minimised(self) -> bool:
        return bool(self._user32.IsIconic(self._window))

    def can_be_seen(self, x: int, y: int, w: int, h: int) -> bool:
        """Whether no other window is in front of this part of the game."""
        left, top, _, _ = self.area()
        for part in (0.02, 0.25, 0.5, 0.75, 0.98):
            window = self._user32.WindowFromPoint(wintypes.POINT(left + x + round(w * part), top + y + h // 2))
            if not window or self._user32.GetAncestor(window, 2) != self._window:
                return False
        return True

    def from_behind(self, x: int, y: int, w: int, h: int) -> np.ndarray | None:
        """A picture of a part of the game while another window is in front of it. Windows can draw that, but not always."""
        width, high = self.area()[2], y + h  # only from the top down to there
        info = _BitmapInfo(size=40, width=width, height=-high, planes=1, bits=32)
        start, drawing = ctypes.c_void_p(), self._gdi32.CreateCompatibleDC(None)
        paper = self._gdi32.CreateDIBSection(drawing, ctypes.byref(info), 0, ctypes.byref(start), None, 0)
        if not paper:
            self._gdi32.DeleteDC(drawing)
            return None
        before = self._gdi32.SelectObject(drawing, paper)
        try:
            if not self._user32.PrintWindow(self._window, drawing, 3):  # without the title bar, and with what the game drew
                return None
            self._gdi32.GdiFlush()
            pixels = np.ctypeslib.as_array((ctypes.c_uint8 * (width * high * 4)).from_address(start.value))
            picture = pixels.reshape(high, width, 4)[y : y + h, x : x + w, :3].copy()
            return picture if picture.any() else None
        finally:
            self._gdi32.SelectObject(drawing, before)
            self._gdi32.DeleteObject(paper)
            self._gdi32.DeleteDC(drawing)

    def bring_to_front(self) -> bool:
        """Put Roblox in front. True when that worked."""
        if not self.find():
            return False
        if self._user32.IsIconic(self._window):
            self._user32.ShowWindow(self._window, 9)  # undo minimise
        for _ in range(10):
            if self.in_front():
                return True
            self._user32.SetForegroundWindow(self._window)
            self._user32.BringWindowToTop(self._window)
            time.sleep(0.05)
        return self.in_front()

    def is_full_screen(self) -> bool:
        """Whether the game fills the whole screen, so without a title bar and a taskbar."""
        monitor = _Monitor(size=ctypes.sizeof(_Monitor))
        if not self._user32.GetMonitorInfoW(self._user32.MonitorFromWindow(self._window, 2), ctypes.byref(monitor)):
            return True  # nobody can tell
        _, _, width, height = self.area()
        return width >= monitor.whole.right - monitor.whole.left - 2 and height >= monitor.whole.bottom - monitor.whole.top - 2

    def press(self, key: str) -> None:
        self.key_down(key)
        time.sleep(0.05)
        self.key_up(key)

    def put_on_top(self, window: int) -> None:
        """Show another window on top of the game. Windows doesn't let a program do that with its own window by itself."""
        for place in (-1, -2):  # above everything, and then an ordinary window again
            self._user32.SetWindowPos(window, place, 0, 0, 0, 0, 0x13)  # keeps its place and size

    def cover(self, window: int, left: int, top: int, width: int, height: int, hidden: bool = True) -> bool:
        """Lay a window of this program over a part of the game. With `hidden`, pictures of the screen should leave that window
        out. True when that works."""
        x, y, _, _ = self.area()
        hidden = hidden and self._user32.SetWindowDisplayAffinity(window, 0x11)
        self._user32.SetWindowPos(window, -1, x + left, y + top, width, height, 0x10)  # without making it active
        return bool(hidden)

    def area(self) -> tuple[int, int, int, int]:
        """Left, top, width and height of the game picture on the screen, in real pixels."""
        rect, corner = wintypes.RECT(), wintypes.POINT(0, 0)
        self._user32.GetClientRect(self._window, ctypes.byref(rect))
        self._user32.ClientToScreen(self._window, ctypes.byref(corner))
        return corner.x, corner.y, rect.right, rect.bottom

    def corner(self) -> tuple[int, int, int]:
        """What Windows calls the Roblox window, and how far to the right and down the game starts in it. Full screen that is at 0, 0,
        but a title bar and edges are also a part of the window."""
        left, top, _, _ = self.area()
        whole = wintypes.RECT()
        ctypes.windll.dwmapi.DwmGetWindowAttribute(wintypes.HWND(self._window), 9, ctypes.byref(whole), ctypes.sizeof(whole))
        return self._window, max(0, left - whole.left), max(0, top - whole.top)

    def scale(self) -> float:
        """The display scaling Windows uses for the game: 1.0 for 100%, 1.5 for 150%."""
        return (self._user32.GetDpiForWindow(self._window) or 96) / 96

    # ---------------------------------------------------------- keys

    def key_down(self, key: str) -> None:
        self._send_key(key, 0)
        if key not in self.held:
            self.held.append(key)

    def key_up(self, key: str) -> None:
        self._send_key(key, _KEY_UP)
        if key in self.held:
            self.held.remove(key)

    def _send_key(self, key: str, flags: int) -> None:
        code, extended = KEYS[key] & 0xFF, KEYS[key] > 0xFF
        if extended:
            flags |= _KEY_EXTENDED
        # Windows goes by the scan code. The virtual key is only there for Wine, which wants both.
        virtual = self._user32.MapVirtualKeyW(code | (0xE000 if extended else 0), 3)
        event = _Input(type=_INPUT_KEYBOARD)
        event.ki = _KeyInput(virtual, code, flags | _KEY_SCANCODE, 0, 0)
        self._send(event)

    def stop_key_pressed(self) -> bool:
        return bool(self._user32.GetAsyncKeyState(STOP_KEY_CODE) & 0x8001)

    # ---------------------------------------------------------- mouse

    def move_mouse(self, x: int, y: int) -> None:
        """Move to a place in the game window, in pixels from its top left corner."""
        left, top, width, height = self.area()
        self._user32.SetCursorPos(left + min(width - 1, max(0, x)), top + min(height - 1, max(0, y)))
        # Roblox only notices the new position after a real movement, so wiggle one pixel.
        for step in (1, -1):
            event = _Input(type=_INPUT_MOUSE)
            event.mi = _MouseInput(step, 0, 0, _MOUSE_MOVE, 0, 0)
            self._send(event)

    def scroll(self, notches: int) -> None:
        """Turn the mouse wheel: up when notches is above zero, down when it is below."""
        event = _Input(type=_INPUT_MOUSE)
        event.mi = _MouseInput(0, 0, (120 * notches) & 0xFFFFFFFF, _MOUSE_WHEEL, 0, 0)
        self._send(event)

    def mouse_down(self) -> None:
        self._send_click(_LEFT_DOWN)
        self.mouse_held = True

    def mouse_up(self) -> None:
        self._send_click(_LEFT_UP)
        self.mouse_held = False

    def _send_click(self, flag: int) -> None:
        event = _Input(type=_INPUT_MOUSE)
        event.mi = _MouseInput(0, 0, 0, flag, 0, 0)
        self._send(event)

    def _send(self, event: _Input) -> None:
        self._user32.SendInput(1, ctypes.byref(event), ctypes.sizeof(_Input))

    def let_go(self) -> None:
        """Release every key and the mouse. Always runs when a macro ends, stops or pauses."""
        for key in list(self.held):
            self.key_up(key)
        if self.mouse_held:
            self.mouse_up()


class Camera:
    """Takes pictures of the game window from the screen. Use each one from a single thread."""

    def __init__(self, game: Game) -> None:
        import mss

        self._game = game
        self._screen = mss.MSS()

    def picture(self, x: int, y: int, w: int, h: int) -> np.ndarray:
        """What a part of the game window shows right now, as blue, green and red."""
        left, top, _, _ = self._game.area()
        shot = self._screen.grab({"left": left + x, "top": top + y, "width": max(1, w), "height": max(1, h)})
        return np.asarray(shot)[:, :, :3].copy()

    def close(self) -> None:
        self._screen.close()
