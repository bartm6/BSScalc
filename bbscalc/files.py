"""Where things are: the macro, your hive, your honey, the settings, the log and the number of this version."""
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
PHOTOS = FOLDER / "photos"
BUILT_IN = INSIDE / "macros" / "Read my hive.txt"
HONEY = FOLDER / "honey.txt"
_SETTINGS = FOLDER / "settings.json"


def bring_along() -> None:
    """Take the hive, the honey and the settings over from when the program was called Bee Macro."""
    if FOLDER.exists() or not OLD_FOLDER.is_dir():
        return
    try:
        OLD_FOLDER.rename(FOLDER)
    except OSError:  # something in it is still open
        FOLDER.mkdir(parents=True, exist_ok=True)
        for name in ("hive.json", "honey.txt", "settings.json"):
            if (OLD_FOLDER / name).is_file():
                shutil.copy2(OLD_FOLDER / name, FOLDER / name)


def version() -> tuple[str, str]:
    """The number of this version, such as "0.01", and when it was made. `npm run deploy` counts it up."""
    try:
        found = json.loads((INSIDE / "app-version.json").read_text(encoding="utf-8"))
        return str(found["version"]), str(found["updatedAt"])
    except (OSError, ValueError, KeyError, TypeError):
        return "0.00", ""


def built_in() -> str:
    return BUILT_IN.read_text(encoding="utf-8")


def hive() -> str | None:
    """The hive as it was the last time."""
    try:
        return (FOLDER / "hive.json").read_text(encoding="utf-8")
    except (OSError, ValueError):
        return None


def write_hive(text: str) -> None:
    FOLDER.mkdir(parents=True, exist_ok=True)
    new = FOLDER / "hive.new"  # so that there is always a complete one
    new.write_text(text, encoding="utf-8")
    for tries in range(8):
        try:
            new.replace(FOLDER / "hive.json")
            return
        except PermissionError:  # a virus scanner can keep a new file busy for a moment
            time.sleep(0.04)
    (FOLDER / "hive.json").write_text(text, encoding="utf-8")
    new.unlink(missing_ok=True)


def settings() -> dict:
    try:
        found = json.loads(_SETTINGS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return found if isinstance(found, dict) else {}


def write_settings(values: dict) -> None:
    FOLDER.mkdir(parents=True, exist_ok=True)
    _SETTINGS.write_text(json.dumps(values, indent=1), encoding="utf-8")
