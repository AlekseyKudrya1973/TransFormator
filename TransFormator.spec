# -*- mode: python ; coding: utf-8 -*-
# Ужатая сборка TransFormator: один exe, ffmpeg только внутри, без лишних библиотек.
# Запуск: build.cmd (или  python -m PyInstaller --noconfirm --clean TransFormator.spec)
from PyInstaller.utils.hooks import collect_all

heif_datas, heif_bins, heif_hidden = collect_all("pillow_heif")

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
    binaries=[("ffmpeg.exe", ".")] + heif_bins,
    datas=heif_datas,
    hiddenimports=heif_hidden + ["codecs_tf", "i18n", "logo"],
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
    # tkdnd: только Windows x64 — и под Tcl/Tk 8 (win-x64), и под Tcl/Tk 9
    # (win-x64-tcl9: на Python 3.15 встроен Tcl 9, без этой папки drag&drop
    # не грузится). Остальные платформы не нужны.
    if "tkinterdnd2/tkdnd/" in dest:
        if "/win-x64/" not in dest and "/win-x64-tcl9/" not in dest:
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
    icon="icon.ico",
    debug=False,
    strip=False,
    upx=False,
    console=False,
    runtime_tmpdir=None,
)
