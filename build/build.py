"""Makes dist/HiveHub.exe, tries whether it works, and puts it in dist/HiveHub.zip. Start this with: npm run build"""
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

import PyInstaller.__main__

ROOT = Path(__file__).resolve().parent.parent
PROGRAM = ROOT / "dist" / "HiveHub.exe"


def make() -> None:
    shutil.rmtree(ROOT / "dist", ignore_errors=True)
    PyInstaller.__main__.run([
        str(ROOT / "build" / "HiveHub.spec"), "--noconfirm", "--log-level", "WARN",
        "--distpath", str(PROGRAM.parent), "--workpath", str(ROOT / ".cache" / "build"),
    ])


def try_it() -> None:
    """Start the finished program with --check, away from your own hive and honey."""
    folder = Path(tempfile.mkdtemp(prefix="hivehub-"))
    try:
        done = subprocess.run([str(PROGRAM), "--check"], env={**os.environ, "LOCALAPPDATA": str(folder)}, timeout=300)
        if done.returncode:
            log = folder / "HiveHub" / "log.txt"
            print(log.read_text(encoding="utf-8") if log.exists() else "It didn't write a log.")
            sys.exit(f"HiveHub.exe doesn't work (exit code {done.returncode}).")
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def pack() -> None:
    """Browsers don't like to download a program, so there is a zip with only the program in it."""
    with zipfile.ZipFile(PROGRAM.with_suffix(".zip"), "w", zipfile.ZIP_DEFLATED) as file:
        file.write(PROGRAM, PROGRAM.name)


if sys.platform != "win32":
    sys.exit("HiveHub.exe can only be made on Windows.")
make()
try_it()
pack()
print(f"Made {PROGRAM.relative_to(ROOT)} ({PROGRAM.stat().st_size / 1e6:.0f} MB), and it works.")
