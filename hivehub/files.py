"""Where things are: the macro, your hive, your stickers, your honey, the log and the number of this version."""
from __future__ import annotations

import json
import os
import shutil
import sys
import time
from pathlib import Path

from . import NAME, OLD_NAME

INSIDE = Path(sys._MEIPASS) if getattr(sys, "frozen", False) else Path(__file__).resolve().parent.parent
FOLDER = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / NAME
OLD_FOLDERS = [FOLDER.with_name(name) for name in (OLD_NAME, "Bee Macro data")]  # what the program was called before
BUILT_IN = INSIDE / "macros" / "Read my hive.txt"
HONEY = FOLDER / "honey.txt"


def bring_along(patience: float = 5) -> None:
    """Take your hive, stickers and honey over from when the program had another name."""
    old, end = next((folder for folder in OLD_FOLDERS if folder.is_dir()), None), time.monotonic() + patience
    while old and not FOLDER.exists():
        try:
            old.rename(FOLDER)
        except OSError:  # right after an update the old program can still have something open in it
            if time.monotonic() > end:
                FOLDER.mkdir(parents=True, exist_ok=True)
                for file in (*old.glob("*.json"), *old.glob("honey.txt")):
                    shutil.copy2(file, FOLDER / file.name)
            time.sleep(0.2)


def forget_pictures() -> None:
    """Older versions kept a few pictures of what they couldn't read. Pictures of the game don't belong on your computer."""
    folder = FOLDER / "photos"
    try:
        for file in folder.glob("*.png"):
            file.unlink()
        if folder.is_dir():
            folder.rmdir()
    except OSError:  # something in it is still open, so the next time
        pass


def version() -> tuple[str, str]:
    """The number of this version, such as "0.01", and when it was made. `npm run deploy` counts it up."""
    try:
        found = json.loads((INSIDE / "app-version.json").read_text(encoding="utf-8"))
        return str(found["version"]), str(found["updatedAt"])
    except (OSError, ValueError, KeyError, TypeError):
        return "0.00", ""


def built_in() -> str:
    return BUILT_IN.read_text(encoding="utf-8")


def saved(name: str) -> str | None:
    """The hive or the stickers as they were the last time."""
    try:
        return (FOLDER / f"{name}.json").read_text(encoding="utf-8")
    except (OSError, ValueError):
        return None


def saved_at(name: str) -> float:
    """When that was, in seconds since 1970, or 0."""
    try:
        return (FOLDER / f"{name}.json").stat().st_mtime
    except OSError:
        return 0.0


def save(name: str, text: str) -> None:
    FOLDER.mkdir(parents=True, exist_ok=True)
    file, new = FOLDER / f"{name}.json", FOLDER / f"{name}.new"  # so that there is always a complete one
    new.write_text(text, encoding="utf-8")
    for tries in range(8):
        try:
            new.replace(file)
            return
        except PermissionError:  # a virus scanner can keep a new file busy for a moment
            time.sleep(0.04)
    file.write_text(text, encoding="utf-8")
    new.unlink(missing_ok=True)
