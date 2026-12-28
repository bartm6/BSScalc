"""Reads text and faces from pictures of the game. All of it happens on this computer."""
from __future__ import annotations

import re
import threading
from collections import Counter
from difflib import SequenceMatcher
from pathlib import Path

import cv2
import numpy as np


_FACES = Path(__file__).parent / "pictures" / "faces"
_FACE = (24, 24)  # the size at which faces are compared


class Reader:
    """Create one and keep it, because loading takes a second."""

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
        files = sorted(_FACES.glob("*.png"))
        faces = (cv2.imdecode(np.frombuffer(f.read_bytes(), np.uint8), cv2.IMREAD_COLOR) for f in files)
        self._names = [f.stem for f in files]
        self._faces = np.stack([cv2.resize(face, _FACE, interpolation=cv2.INTER_AREA) for face in faces]).astype(np.int16)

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
