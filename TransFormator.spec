# -*- mode: python ; coding: utf-8 -*-
# Ужатая сборка TransFormator: один файл, ffmpeg только внутри, без лишних библиотек.
# Запуск: build.cmd (Windows) / ./build.sh (Linux) или
#   python -m PyInstaller --noconfirm --clean TransFormator.spec
import os

from PyInstaller.utils.hooks import collect_all

heif_datas, heif_bins, heif_hidden = collect_all("pillow_heif")

# В Windows ffmpeg называется ffmpeg.exe, в Linux — ffmpeg.
FFMPEG = "ffmpeg.exe" if os.name == "nt" else "ffmpeg"

# то, что тянется транзитивно, но программе не нужно
EXCLUDES = [
    "PyInstaller", "setuptools", "pkg_resources", "_distutils_hack", "pip",
    "pefile", "altgraph", "win32ctypes",
    "numpy", "matplotlib", "cv2", "imageio_ffmpeg", "onnxruntime", "networkx",
    "pymupdf4llm", "pymupdf_layout", "pymupdf.layout", "yaml", "tabulate", "psutil",
    "google", "flatbuffers", "packaging",
    "tkinter.test", "test", "unittest", "pydoc", "pydoc_data", "doctest",
    "lib2to3", "xmlrpc", "sqlite3", "curses", "asyncio",
    "PIL.ImageQt", "PIL.ImageShow", "PyQt5", "PyQt6", "PySide2", "PySide6",
]

a = Analysis(
    ["app.py"],
    pathex=[],
    binaries=[(FFMPEG, ".")] + heif_bins,
    datas=heif_datas + [
        ("qr_boosty.png", "."), ("qr_sber.png", "."),
        ("qr_boosty_orange.png", "."), ("qr_sber_orange.png", "."),
    ]
    + ([("icon.png", ".")] if os.name != "nt" else []),
    hiddenimports=heif_hidden + ["codecs_tf", "i18n", "logo",
                                 "PIL._tkinter_finder"],
    hookspath=[],
    excludes=EXCLUDES,
    noarchive=False,
    optimize=1,
)


def keep(entry) -> bool:
    dest = entry[0].replace("\\", "/").lower()
    # исходники и заголовки MuPDF для разработчиков — в программе не нужны
    if dest.startswith("pymupdf/mupdf-devel") or dest.startswith("pymupdf/layout"):
        return False
    # tkdnd: только своя платформа и оба варианта Tcl (8 и 9).
    # В Windows — win-x64/win-x64-tcl9, в Linux — linux-x64/linux-x64-tcl9.
    if "tkinterdnd2/tkdnd/" in dest:
        if os.name == "nt":
            wanted = ("/win-x64/", "/win-x64-tcl9/")
        else:
            wanted = ("/linux-x64/", "/linux-x64-tcl9/")
        if not any(w in dest for w in wanted):
            return False
    return True


a.datas = [d for d in a.datas if keep(d)]
a.binaries = [b for b in a.binaries if keep(b)]

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="TransFormator",
    icon="icon.ico" if os.name == "nt" else None,
    debug=False,
    strip=False,
    upx=False,
    console=False,
    runtime_tmpdir=None,
)
