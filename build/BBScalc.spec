# What goes into BBScalc.exe. PyInstaller reads this, see build.py.
import json
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_submodules
from PyInstaller.utils.win32.versioninfo import (
    FixedFileInfo, StringFileInfo, StringStruct, StringTable, VarFileInfo, VarStruct, VSVersionInfo,
)

ROOT = Path(SPECPATH).parent
number = json.loads((ROOT / "app-version.json").read_text(encoding="utf-8"))["version"]

a = Analysis(
    ["start.py"],
    pathex=[str(ROOT)],
    datas=[
        (str(ROOT / "app-version.json"), "."),
        (str(ROOT / "macros" / "*.txt"), "macros"),
        (str(ROOT / "bbscalc" / "fonts" / "*"), "bbscalc/fonts"),
        (str(ROOT / "bbscalc" / "pictures"), "bbscalc/pictures"),
        (str(ROOT / "bbscalc" / "combos.json"), "bbscalc"),
        *collect_data_files("rapidocr"),
    ],
    hiddenimports=collect_submodules("rapidocr", on_error="ignore"),
    excludes=[
        "tkinter", "matplotlib", "pytest", "IPython", "torch", "paddle", "openvino", "MNN", "tensorrt", "sqlite3",
        "PySide6.QtNetwork", "PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtOpenGL", "PySide6.QtSvg",
    ],
)

# Big parts of Qt and OpenCV that the program never uses.
UNUSED = (
    "opengl32sw", "capi\\onnxruntime.dll", "opencv_videoio_ffmpeg", "qt6network", "qt6qml", "qt6quick", "qt6opengl",
    "qt6pdf", "qt6svg", "qt6virtualkeyboard", "imageformats", "iconengines", "translations", "qtuiotouch",
    "networkinformation", "\\tls\\", "pil\\_avif", "pil\\_webp", "pil\\_imagingft", "pil\\_imagingcms", "qdirect2d",
    "qminimal", "qoffscreen",
)


def path_in_program(item):
    return item[0].lower().replace("/", "\\")


a.binaries = [item for item in a.binaries if not any(part in path_in_program(item) for part in UNUSED)]
a.datas = [item for item in a.datas if not any(part in path_in_program(item) for part in UNUSED)]
# Some libraries are in there twice: next to their package, and once more at the top.
beside_a_package = {path_in_program(item).split("\\")[-1] for item in a.binaries if ".libs" in path_in_program(item)}
a.binaries = [item for item in a.binaries if "\\" in path_in_program(item) or path_in_program(item) not in beside_a_package]

four = (*map(int, number.split(".")), 0, 0)
about = VSVersionInfo(
    ffi=FixedFileInfo(filevers=four, prodvers=four),
    kids=[
        StringFileInfo([StringTable("040904B0", [
            StringStruct("FileDescription", "BBScalc"),
            StringStruct("FileVersion", number),
            StringStruct("InternalName", "BBScalc"),
            StringStruct("OriginalFilename", "BBScalc.exe"),
            StringStruct("ProductName", "BBScalc"),
            StringStruct("ProductVersion", number),
        ])]),
        VarFileInfo([VarStruct("Translation", [1033, 1200])]),
    ],
)

EXE(PYZ(a.pure), a.scripts, a.binaries, a.datas, [], name="BBScalc", console=False, upx=False, icon="icon.ico", version=about)
