"""Reads text, faces and waxes from pictures of the game. All of it happens on this computer."""
from __future__ import annotations

import re
import threading
from collections import Counter
from difflib import SequenceMatcher
from pathlib import Path

import cv2
import numpy as np


_PICTURES = Path(__file__).parent / "pictures"
_FACE = (24, 24)  # the size at which faces are compared
_WAXES = ("Soft Wax", "Hard Wax", "Swirled Wax", "Caustic Wax")
_WAX = (69, 73)  # the size of its slot at 150%


def _load(file: Path, how: int = cv2.IMREAD_COLOR) -> np.ndarray:
    return cv2.imdecode(np.frombuffer(file.read_bytes(), np.uint8), how)


class Reader:
    """Create one and keep it, because loading takes a second. To read two things at the same time, there have to be two."""

    def __init__(self) -> None:
        from rapidocr import RapidOCR  # slow to import, so only when it is needed

        # One thread is plenty, and leaves the rest of the computer for the game.
        self._ocr = RapidOCR(
            params={
                "Global.log_level": "error",
                "EngineConfig.onnxruntime.intra_op_num_threads": 1,
                "EngineConfig.onnxruntime.inter_op_num_threads": 1,
                "Det.limit_side_len": 224,
                "Det.limit_type": "min",
            }
        )
        self._one = threading.Lock()  # the macro and the honey reading both use it
        files = sorted((_PICTURES / "faces").glob("*.png"))
        self._names = [f.stem for f in files]
        self._faces = np.stack([cv2.resize(_load(f), _FACE, interpolation=cv2.INTER_AREA) for f in files]).astype(np.int16)
        self._waxes = {name: _load(_PICTURES / "rewards" / f"{name}.png", cv2.IMREAD_UNCHANGED) for name in _WAXES}

    def warm_up(self) -> None:
        """The first time that it reads something takes a lot longer."""
        self.lines(np.full((48, 200, 3), 255, np.uint8), 1, 0, 9999)
        self.line(np.full((32, 200, 3), 255, np.uint8))

    def face(self, picture: np.ndarray) -> str:
        """The name of the bee whose face this is, or nothing when no face is close enough."""
        high, wide = picture.shape[:2]
        if min(high, wide) < 8 or picture.std(axis=(0, 1)).max() < 8:  # nothing on it
            return ""
        around = cv2.copyMakeBorder(picture, 1, 1, 1, 1, cv2.BORDER_REPLICATE)
        apart = np.full(len(self._names), 255.0)
        for down in range(3):  # it may be one pixel off
            for right in range(3):
                small = cv2.resize(around[down : down + high, right : right + wide], _FACE, interpolation=cv2.INTER_AREA)
                apart = np.minimum(apart, np.abs(self._faces - small.astype(np.int16)).mean(axis=(1, 2, 3)))
        first, second = np.argsort(apart)[:2]
        ahead = apart[second] - apart[first]
        return self._names[first] if apart[first] < 18 and ahead > 4 or apart[first] < 34 and ahead > 9 else ""

    def wax(self, picture: np.ndarray) -> str:
        """Which wax is in this slot of a beequip, or nothing when it looks like none of them."""
        slot = cv2.resize(picture, _WAX, interpolation=cv2.INTER_AREA).astype(np.int16)
        apart = {}
        for name, icon in self._waxes.items():
            wide = round(65 * icon.shape[1] / icon.shape[0])
            small = cv2.resize(icon, (wide, 65), interpolation=cv2.INTER_AREA).astype(np.int16)
            left = 32 - wide // 2
            there = slot[20:62, left + 6 : 36]  # not where the green check is
            wax = small[17:59, 6 : 36 - left]
            solid = wax[:, :, 3] > 200
            apart[name] = np.abs(there - wax[:, :, :3])[solid].mean()
        first, second = sorted(apart, key=apart.get)[:2]
        return first if apart[first] < 45 and apart[second] - apart[first] > 12 else ""

    def line(self, picture: np.ndarray) -> str:
        """The text on a picture of a single line."""
        if picture.size == 0 or min(picture.shape[:2]) < 6:
            return ""
        with self._one:
            result = self._ocr(picture, use_det=False, use_cls=False, use_rec=True)
        return result.txts[0].strip() if result.txts else ""

    def sure_line(self, picture: np.ndarray) -> str:
        """The same, but only when two slightly different looks agree. For numbers."""
        if picture.size == 0 or min(picture.shape[:2]) < 6:
            return ""
        seen = Counter()
        for trim, stretch in ((0, 1.5), (0.2, 1.0), (0, 2.0), (0.12, 1.5)):
            cut = round(picture.shape[0] * trim)
            part = picture[cut : picture.shape[0] - cut]
            zoom = 48 / part.shape[0]
            text = self.line(cv2.resize(part, None, fx=zoom * stretch, fy=zoom, interpolation=cv2.INTER_CUBIC))
            seen[text] += 1
            if text and seen[text] == 2:
                return text
        return ""

    def lines(self, picture: np.ndarray, shrink: float, shortest: float, longest: float) -> list[tuple]:
        """Every line of text as (text, left, top, right, bottom), from top to bottom.

        Finding the lines happens on a picture that is `shrink` times as small, which is a lot faster.
        Lines that aren't between `shortest` and `longest` pixels wide are skipped.
        """
        if picture.size == 0 or min(picture.shape[:2]) < 6:
            return []
        small = cv2.resize(picture, None, fx=1 / shrink, fy=1 / shrink, interpolation=cv2.INTER_AREA)
        with self._one:
            found = self._ocr(small, use_det=True, use_cls=False, use_rec=False)
        result = []
        for corners in found.boxes if found.boxes is not None else ():
            left, top = np.maximum(0, np.floor(corners.min(axis=0) * shrink)).astype(int)
            right, bottom = np.ceil(corners.max(axis=0) * shrink).astype(int)
            if shortest <= right - left <= longest:
                text = self.line(picture[top:bottom, left:right])
                if text:
                    result.append((text, int(left), int(top), int(right), int(bottom)))
        return sorted(result, key=lambda r: (round((r[2] + r[4]) / 2 / (12 * shrink)), r[1]))


def _letters(text: str) -> str:
    """Only the letters, with the ones that look the same made equal."""
    return re.sub(r"[^a-z]", "", re.sub(r"[l1|!]", "i", text.lower()))


def has_words(words: str, text: str) -> bool:
    """Whether the words are in the text. One misread letter is fine."""
    words, text = _letters(words), _letters(text)
    parts = (text[i : i + len(words)] for i in range(max(1, len(text) - len(words) + 1)))
    return any(SequenceMatcher(None, words, part).ratio() >= 0.86 for part in parts)


def to_number(text: str) -> float | None:
    """'33.35' gives 33.35, '2,409,500' gives 2409500 and '+17%' gives 17. Anything else gives None."""
    text = re.sub(r"\s+", "", text).translate(str.maketrans("OoIl|", "00111")).removeprefix("+").removesuffix("%")
    if re.fullmatch(r"-?\d{1,3}(,\d{3})+(\.\d+)?", text):
        text = text.replace(",", "")
    text = text.replace(",", ".")
    return float(text) if re.fullmatch(r"-?\d+(\.\d+)?", text) else None
