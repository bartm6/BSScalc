"""Where things are: the macro, your hive, your stickers, your honey, the log and the number of this version."""
from __future__ import annotations

import json
import os
import shutil
import sys
import time
from pathlib import Path

from . import NAME

INSIDE = Path(sys._MEIPASS) if getattr(sys, "frozen", False) else Path(__file__).resolve().parent.parent
FOLDER = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / NAME
OLD_FOLDER = FOLDER.with_name("Bee Macro data")  # the first name of the program
BUILT_IN = INSIDE / "macros" / "Read my hive.txt"
HONEY = FOLDER / "honey.txt"


def bring_along() -> None:
    """Take the hive and the honey over from when the program was called Bee Macro."""
    if FOLDER.exists() or not OLD_FOLDER.is_dir():
        return
    try:
        OLD_FOLDER.rename(FOLDER)
    except OSError:  # something in it is still open
        FOLDER.mkdir(parents=True, exist_ok=True)
        for name in ("hive.json", "honey.txt"):
            if (OLD_FOLDER / name).is_file():
                shutil.copy2(OLD_FOLDER / name, FOLDER / name)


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
