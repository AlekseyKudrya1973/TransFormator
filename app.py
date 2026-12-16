# -*- coding: utf-8 -*-
"""
TransFormator — конвертер картинок и сборщик видео из картинок.

Вкладка «Автоконвертер»: бросил файлы — результат рядом с исходными.
Вкладка «Пакетная конвертация»: папка + выбранные файлы  ->  папка с названием
                        формата рядом с исходной (PDF разбивается по страницам).
Вкладка «Конвертация Картинки в Видео»: папка + файлы  ->  mp4/mkv/mov/webm/mpg/avi,
                        разрешение, к/с, одна картинка = один кадр или N секунд.
Темы: светлая и тёмная. Справка — кнопка в шапке (там же живой логотип).

Запуск: python app.py      Сборка: build.cmd
"""
from __future__ import annotations

import json
import os
import queue
import subprocess
import sys
import tempfile
import threading
import time
import traceback
from pathlib import Path

import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from PIL import Image, ImageDraw, ImageTk

import codecs_tf
import core
import i18n
from i18n import T, key_of

APP_NAME = "TransFormator"
APP_TITLE = "TransFormator — картинки и видео"
VERSION = "2.3.2"
# Шрифт интерфейса: в Windows он привычный, в Linux — DejaVu Sans (есть всегда).
FONT_FAMILY = "Segoe UI" if os.name == "nt" else "DejaVu Sans"
FONT_MONO = "Consolas" if os.name == "nt" else "DejaVu Sans Mono"
META_TEXT = "сохранять данные съёмки (дата, камера; без GPS)"
AUTHOR = "Алексей Кудря (Alex A. Lex)"

# перетаскивание файлов: без библиотеки программа работает, но зона не активна
try:
    from tkinterdnd2 import DND_FILES, TkinterDnD
    DND_OK = True
    _TkBase = TkinterDnD.Tk
except Exception:                                      # noqa: BLE001
    DND_FILES = None
    DND_OK = False
    _TkBase = tk.Tk

MUTEX_NAME = "TransFormator_SingleInstance_2"
_mutex_handle = None                                   # держим, чтобы не закрылся
_instance_sock = None                                  # Linux: слушающий сокет
AUTO_REQUESTS_DIR = Path(tempfile.gettempdir()) / APP_NAME / "auto-requests"
SHORTCUT_NAME = "TransFormator — Автоконвертер.lnk"
SHORTCUT_DESCRIPTION = "TransFormator — автоконвертация брошенных файлов"
SHORTCUT_SCRIPT = r"""$ErrorActionPreference = 'Stop'
$exe = $env:TF_EXE
$name = $env:TF_LINK_NAME
$desktop = $env:TF_DESKTOP
if (-not $desktop) { $desktop = [Environment]::GetFolderPath('Desktop') }
$sendto = $env:TF_SENDTO
if (-not $sendto) { $sendto = Join-Path $env:APPDATA 'Microsoft\Windows\SendTo' }
New-Item -ItemType Directory -Force -Path $sendto | Out-Null
$shell = New-Object -ComObject WScript.Shell
foreach ($folder in @($desktop, $sendto)) {
    $path = Join-Path $folder $name
    if (Test-Path -LiteralPath $path) { continue }
    $lnk = $shell.CreateShortcut($path)
    $lnk.TargetPath = $exe
    $lnk.Arguments = '--auto'
    $lnk.WorkingDirectory = Split-Path $exe -Parent
    $lnk.IconLocation = "$exe,0"
    $lnk.Description = $env:TF_DESCRIPTION
    $lnk.WindowStyle = 1
    $lnk.Save()
}
"""


def another_copy_running() -> bool:
    """True, если программа уже запущена.

    Windows — именованный мьютекс. Linux — абстрактный unix-сокет: файла на
    диске нет, после падения программы он исчезает сам, «зависших» замков нет.
    """
    global _mutex_handle, _instance_sock
    if os.name == "nt":
        try:
            import ctypes
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            _mutex_handle = kernel32.CreateMutexW(None, False, MUTEX_NAME)
            return ctypes.get_last_error() == 183      # ERROR_ALREADY_EXISTS
        except Exception:                              # noqa: BLE001
            return False
    try:
        import socket
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.bind("\0" + MUTEX_NAME)                   # абстрактное имя (Linux)
        sock.listen(1)
        _instance_sock = sock
        return False
    except OSError:
        return True                                    # имя занято — копия уже есть
    except Exception:                                  # noqa: BLE001
        return False


def focus_existing_window() -> None:
    """Поднять наверх окно уже запущенной копии."""
    if os.name != "nt":
        # Linux: просим работающую копию показаться — она слушает сокет
        try:
            import socket
            s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            s.settimeout(1.0)
            s.connect("\0" + MUTEX_NAME)
            s.sendall(b"raise")
            s.close()
        except OSError:
            pass
        return
    try:
        import ctypes
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        titles = [APP_TITLE, *i18n._TR.get(APP_TITLE, ())]
        hwnd = 0
        for title in titles:                           # окно могло быть на другом языке
            hwnd = user32.FindWindowW(None, title)
            if hwnd:
                break
        if hwnd:
            user32.ShowWindow(hwnd, 9)                 # SW_RESTORE
            user32.SetForegroundWindow(hwnd)
    except Exception:                                  # noqa: BLE001
        pass


def auto_files_from_args(argv: list[str]) -> list[Path]:
    """Файлы, переданные при запуске (ярлык «Авто» или «Отправить»)."""
    found: list[Path] = []
    for arg in argv[1:]:
        if not arg or arg.startswith("-"):
            continue
        try:
            path = Path(arg)
            if path.is_file():
                found.append(path)
        except OSError:
            continue
    return found


def send_auto_request(paths: list[Path]) -> None:
    """Передать файлы уже открытой копии — она обработает их сама.

    Небольшой JSON-файл в общей временной папке: его забирает работающее
    окно. Так не нужны сокеты и не появляется второе окно программы.
    """
    if not paths:
        return
    try:
        AUTO_REQUESTS_DIR.mkdir(parents=True, exist_ok=True)
        name = f"{os.getpid()}-{time.time_ns()}.json"
        part = AUTO_REQUESTS_DIR / (name + ".part")
        part.write_text(json.dumps({"files": [str(p) for p in paths]},
                                   ensure_ascii=False), encoding="utf-8")
        os.replace(part, AUTO_REQUESTS_DIR / name)
    except OSError:
        pass


def create_auto_shortcuts(exe: Path, desktop: Path | None = None,
                          sendto: Path | None = None) -> bool:
    """Создать ярлык на рабочем столе и пункт «Отправить» (Windows)."""
    if os.name != "nt":
        return False
    script_name = None
    try:
        exe = Path(exe).resolve()
        fd, script_name = tempfile.mkstemp(prefix="tf_shortcuts_", suffix=".ps1")
        os.close(fd)
        script = Path(script_name)
        script.write_text(SHORTCUT_SCRIPT, encoding="utf-8")
        env = os.environ.copy()
        env.update({"TF_EXE": str(exe), "TF_LINK_NAME": SHORTCUT_NAME,
                    "TF_DESCRIPTION": SHORTCUT_DESCRIPTION})
        if desktop is not None:
            env["TF_DESKTOP"] = str(desktop)
        if sendto is not None:
            env["TF_SENDTO"] = str(sendto)
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        result = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive",
             "-ExecutionPolicy", "Bypass", "-File", str(script)],
            env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            creationflags=flags, timeout=20, check=False)
        return result.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False
    finally:
        if script_name is not None:
            try:
                Path(script_name).unlink(missing_ok=True)
            except OSError:
                pass


def _known_folder(csidl: int) -> Path | None:
    """Папка рабочего стола / «Отправить» через Windows API."""
    if os.name != "nt":
        return None
    try:
        import ctypes
        from ctypes import wintypes

        buf = ctypes.create_unicode_buffer(32768)
        shell32 = ctypes.WinDLL("shell32", use_last_error=True)
        shell32.SHGetFolderPathW.argtypes = [
            wintypes.HWND, ctypes.c_int, wintypes.HANDLE,
            wintypes.DWORD, wintypes.LPWSTR]
        shell32.SHGetFolderPathW.restype = ctypes.c_long
        if shell32.SHGetFolderPathW(None, csidl, None, 0, buf) == 0 and buf.value:
            return Path(buf.value)
    except Exception:                                  # noqa: BLE001
        pass
    return None


def desktop_dir() -> Path | None:
    return _known_folder(0x0010)                       # CSIDL_DESKTOPDIRECTORY


def sendto_dir() -> Path | None:
    return _known_folder(0x0009)                       # CSIDL_SENDTO


def shortcuts_present(desktop: Path | None = None,
                      sendto: Path | None = None) -> bool:
    """Оба наших ярлыка на месте?"""
    desktop = Path(desktop) if desktop is not None else desktop_dir()
    sendto = Path(sendto) if sendto is not None else sendto_dir()
    if desktop is None or sendto is None:
        return False
    return ((desktop / SHORTCUT_NAME).is_file()
            and (sendto / SHORTCUT_NAME).is_file())


def remove_auto_shortcuts(desktop: Path | None = None,
                          sendto: Path | None = None) -> bool:
    """Убрать ярлык с рабочего стола и пункт «Отправить»."""
    if os.name != "nt":
        return False
    desktop = Path(desktop) if desktop is not None else desktop_dir()
    sendto = Path(sendto) if sendto is not None else sendto_dir()
    if desktop is None or sendto is None:
        return False
    ok = True
    for path in (desktop / SHORTCUT_NAME, sendto / SHORTCUT_NAME):
        try:
            path.unlink(missing_ok=True)
        except OSError:
            ok = False
    return ok


def _watch_instance(app: "App") -> None:
    """Linux: ждём просьбу «покажись» от второй копии и поднимаем окно."""
    if _instance_sock is not None:
        try:
            _instance_sock.settimeout(0)
            conn, _addr = _instance_sock.accept()
        except (BlockingIOError, OSError):
            conn = None
        if conn is not None:
            try:
                conn.recv(16)
            except OSError:
                pass
            conn.close()
            try:
                app.deiconify()
                app.lift()
                app.focus_force()
            except tk.TclError:
                pass
    try:
        app.after(250, lambda: _watch_instance(app))
    except tk.TclError:
        pass


def _tk_bytes_text(value) -> str:
    """Tk иногда отдаёт буфер как байты в виде «0x66 0x69 …» — раскодировать."""
    s = str(value)
    if "0x" in s:
        try:
            return bytes(int(x, 16) for x in s.split()).decode("utf-8", "replace")
        except ValueError:
            return s
    return s


def _parse_uri_list(text: str) -> list[Path]:
    """Текст из буфера (text/uri-list или строки путей) → существующие файлы."""
    import urllib.parse
    found: list[Path] = []
    for line in str(text).replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        line = line.strip()
        if not line or line in ("copy", "cut"):
            continue
        if line.startswith("file://"):
            path = urllib.parse.unquote(line[7:])
            if path.startswith("/") and len(path) > 2 and path[2] == ":":
                path = path[1:]                        # file:///C:/… → C:/…
        else:
            path = line
        p = Path(path)
        if p.is_file():
            found.append(p)
    return found


def open_path(target) -> None:
    """Открыть папку или файл системным средством (Проводник / файловый менеджер)."""
    path = str(target)
    if os.name == "nt":
        os.startfile(path)                             # noqa: S606
        return
    for cmd in (["xdg-open", path], ["gio", "open", path]):
        try:
            subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             start_new_session=True)
            return
        except OSError:
            continue
    raise OSError("xdg-open not found")


def clipboard_files(root=None) -> list[Path]:
    """Файлы, скопированные в файловом менеджере (Ctrl+C).

    Windows — CF_HDROP. Linux — text/uri-list из буфера: сначала xclip/xsel
    (если установлены), затем сам Tk (GNOME кладёт туда file://-ссылки).
    """
    if os.name == "nt":
        try:
            import ctypes
            from ctypes import wintypes

            user32 = ctypes.WinDLL("user32", use_last_error=True)
            shell32 = ctypes.WinDLL("shell32")
            user32.OpenClipboard.argtypes = [wintypes.HWND]
            user32.OpenClipboard.restype = wintypes.BOOL
            user32.GetClipboardData.argtypes = [wintypes.UINT]
            user32.GetClipboardData.restype = wintypes.HANDLE
            shell32.DragQueryFileW.argtypes = [wintypes.HANDLE, wintypes.UINT,
                                               wintypes.LPWSTR, wintypes.UINT]
            shell32.DragQueryFileW.restype = wintypes.UINT
            if not user32.OpenClipboard(None):
                return []
            try:
                if not user32.IsClipboardFormatAvailable(15):   # CF_HDROP
                    return []
                handle = user32.GetClipboardData(15)
                if not handle:
                    return []
                total = shell32.DragQueryFileW(handle, 0xFFFFFFFF, None, 0)
                found: list[Path] = []
                for i in range(total):
                    need = shell32.DragQueryFileW(handle, i, None, 0)
                    buf = ctypes.create_unicode_buffer(need + 1)
                    shell32.DragQueryFileW(handle, i, buf, need + 1)
                    found.append(Path(buf.value))
                return found
            finally:
                user32.CloseClipboard()
        except Exception:                              # noqa: BLE001
            return []
    texts: list[str] = []
    for cmd in (["xclip", "-selection", "clipboard", "-t", "text/uri-list", "-o"],
                ["xsel", "--clipboard", "--output"]):
        try:
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=3)
        except (OSError, subprocess.SubprocessError):
            continue
        if res.returncode == 0 and res.stdout.strip():
            texts.append(res.stdout)
    root = root or getattr(tk, "_default_root", None)
    if root is not None:
        for typ in ("text/uri-list", None):
            try:
                val = root.clipboard_get() if typ is None else root.clipboard_get(type=typ)
            except tk.TclError:
                continue
            texts.append(_tk_bytes_text(val))
    for text in texts:
        found = _parse_uri_list(text)
        if found:
            return found
    return []


def _base_dir() -> Path:
    """Куда класть настройки. Windows — %LOCALAPPDATA%, Linux — ~/.config.

    Если переменных нет (служба, урезанное окружение), Path.home() падает —
    тогда берём папку рядом с программой, но никогда не роняем запуск.
    """
    for var in ("LOCALAPPDATA", "APPDATA"):
        val = os.getenv(var)
        if val:
            return Path(val)
    if os.name != "nt":
        xdg = os.getenv("XDG_CONFIG_HOME")
        if xdg:
            return Path(xdg)
        try:
            return Path.home() / ".config"
        except Exception:                              # noqa: BLE001
            pass
    try:
        return Path.home()
    except Exception:                                  # noqa: BLE001
        return Path(sys.executable).resolve().parent


SETTINGS_DIR = _base_dir() / APP_NAME
SETTINGS_FILE = SETTINGS_DIR / "settings.json"
OLD_SETTINGS_DIR = _base_dir() / "ConverterPro"


# ------------------------------------------------------------------ темы ---

LIGHT = {
    "bg": "#f4f5f7", "card": "#ffffff", "card2": "#fbfaf9", "text": "#221f1c",
    "muted": "#6f6a64", "accent": "#e8802a", "accent_dark": "#c96a1a",
    "border": "#ded9d3", "tree_bg": "#ffffff", "tree_head": "#f0ebe5",
    "log_bg": "#fbfaf9", "trough": "#eae4dd", "go_off": "#f2d3b6",
    "go_off_fg": "#a8876a",
    "sel": "#fbe3cc", "tab_off": "#e6e1da", "tab_fg": "#5f5850",
    "ok": "#15803d", "err": "#b91c1c",
}
DARK = {
    "bg": "#1c1a18", "card": "#262320", "card2": "#221f1c", "text": "#f0eae3",
    "muted": "#a49b91", "accent": "#f09040", "accent_dark": "#d97a2a",
    "border": "#3a352f", "tree_bg": "#262320", "tree_head": "#2e2a26",
    "log_bg": "#221f1c", "trough": "#3a352f", "go_off": "#5c4632",
    "go_off_fg": "#c8ab8c",
    "sel": "#5a3b20", "tab_off": "#2c2823", "tab_fg": "#a49b91",
    "ok": "#4ade80", "err": "#f87171",
}
THEMES = {"light": LIGHT, "dark": DARK}

# активная вкладка — тот же оранжевый, что и акцент
TAB_ON_BG = "#e8802a"
TAB_ON_HOVER = "#f29a4a"
TAB_ON_FG = "#ffffff"


# ------------------------------------------------------------------ настройки ---

def load_settings() -> dict:
    for path in (SETTINGS_FILE, OLD_SETTINGS_DIR / "settings.json"):
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:                              # noqa: BLE001
            continue
    return {}


def save_settings(data: dict) -> bool:
    tmp = None
    try:
        SETTINGS_DIR.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=SETTINGS_DIR, mode="w", encoding="utf-8",
                                         delete=False) as part:
            tmp = Path(part.name)
            json.dump(data, part, ensure_ascii=False, indent=2)
        os.replace(tmp, SETTINGS_FILE)
        return True
    except OSError:
        return False
    finally:
        if tmp is not None:
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass


def human_size(num: float) -> str:
    return core.human_size(int(num))


# ------------------------------------------------------------- список файлов ---

class Toggle(tk.Frame):
    """Переключатель-пилюля, как в KeyFlows: оранжевый — включено."""

    WIDTH, HEIGHT = 44, 24

    def __init__(self, master, text: str, variable: tk.BooleanVar,
                 command=None, **kw):
        bg = kw.pop("bg", None) or "#ffffff"
        fg = kw.pop("fg", None) or "#221f1c"
        font = kw.pop("font", (FONT_FAMILY, 9))
        self.var = variable
        self.command = command
        self._bg = bg
        self._fg = fg
        super().__init__(master, bg=bg, **kw)
        self.canvas = tk.Canvas(self, width=self.WIDTH, height=self.HEIGHT,
                                bg=bg, highlightthickness=0, bd=0,
                                cursor="hand2")
        self.canvas.pack(side="left")
        self.label = tk.Label(self, text=text, bg=bg, fg=fg, font=font,
                              cursor="hand2")
        self.label.pack(side="left", padx=(8, 0))
        self._images: dict[tuple, ImageTk.PhotoImage] = {}
        for widget in (self, self.canvas, self.label):
            widget.bind("<Button-1>", self._click)
        self.var.trace_add("write", lambda *_: self._draw())
        self._draw()

    def bind(self, sequence=None, func=None, add=None):
        """Подсказка, повешенная на Toggle, работает и на его частях."""
        result = super().bind(sequence, func, add)
        if (sequence in ("<Enter>", "<Leave>")
                and hasattr(self, "canvas") and func is not None):
            self.canvas.bind(sequence, func, add)
            self.label.bind(sequence, func, add)
        return result

    def _click(self, _event=None) -> None:
        self.var.set(not self.var.get())
        if self.command:
            self.command()

    def configure(self, cnf=None, **kw):
        bg = kw.pop("bg", None)
        fg = kw.pop("fg", None)
        font = kw.pop("font", None)
        if bg is not None:
            self._bg = bg
            super().configure(bg=bg)
            self.canvas.configure(bg=bg)
            self.label.configure(bg=bg)
        if fg is not None:
            self._fg = fg
            self.label.configure(fg=fg)
        if font is not None:
            self.label.configure(font=font)
        if cnf is not None or kw:
            super().configure(cnf, **kw)
        if bg is not None or fg is not None:
            self._draw()

    config = configure

    def refresh(self) -> None:
        self._draw()

    def _draw(self) -> None:
        on = bool(self.var.get())
        pal = getattr(self.winfo_toplevel(), "pal", {})
        accent = pal.get("accent", "#e8802a")
        border = pal.get("border", "#ded9d3")
        key = (on, accent, border)
        image = self._images.get(key)
        if image is None:
            image = self._render(on, accent, border)
            self._images[key] = image
        self.canvas.delete("all")
        self.canvas.create_image(0, 0, anchor="nw", image=image)

    @classmethod
    def _render(cls, on: bool, accent: str, border: str) -> ImageTk.PhotoImage:
        scale = 4
        width, height = cls.WIDTH, cls.HEIGHT
        track = accent if on else border
        img = Image.new("RGBA", (width * scale, height * scale), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)
        draw.rounded_rectangle([0, 0, width * scale - 1, height * scale - 1],
                               radius=(height // 2) * scale, fill=track)
        knob = 18
        x = (width - 4 - knob) if on else 4
        draw.ellipse([x * scale, 4 * scale, (x + knob) * scale,
                      (knob + 4) * scale], fill="#ffffff")
        return ImageTk.PhotoImage(img.resize((width, height), Image.LANCZOS))

class ToolTip:
    """Всплывающая подсказка при наведении мыши.

    Показывается через полсекунды, гаснет при уходе курсора или клике.
    Оформление берётся из текущей темы (app.pal).
    """

    _open: "ToolTip | None" = None

    def __init__(self, widget, text: str, app: "App", delay: int = 550):
        self.widget = widget
        self.text = text
        self.app = app
        self.delay = delay
        self.tip: tk.Toplevel | None = None
        self._job = None
        widget.bind("<Enter>", self._enter, add="+")
        widget.bind("<Leave>", self._leave, add="+")
        widget.bind("<ButtonPress>", self._leave, add="+")

    # --- внутреннее ----------------------------------------------------------
    def _enter(self, _event=None) -> None:
        self._cancel()
        try:
            self._job = self.widget.after(self.delay, self._show)
        except tk.TclError:
            pass

    def _leave(self, _event=None) -> None:
        self._cancel()
        self.hide()

    def _cancel(self) -> None:
        if self._job is not None:
            try:
                self.widget.after_cancel(self._job)
            except tk.TclError:
                pass
            self._job = None

    def set_text(self, text: str) -> None:
        self.text = text

    def _show(self) -> None:
        self._job = None
        if self.tip is not None or not self.text:
            return
        if ToolTip._open is not None and ToolTip._open is not self:
            ToolTip._open.hide()
        pal = self.app.pal
        x = self.widget.winfo_rootx() + 12
        y = self.widget.winfo_rooty() + self.widget.winfo_height() + 8
        tip = tk.Toplevel(self.app)
        tip.wm_overrideredirect(True)
        try:
            tip.attributes("-topmost", True)
        except tk.TclError:
            pass
        tk.Label(tip, text=self.text, bg=pal["card"], fg=pal["text"],
                 font=(FONT_FAMILY, 9), justify="left", wraplength=420,
                 padx=10, pady=7, bd=1, relief="solid",
                 highlightthickness=0).pack()
        tip.update_idletasks()
        w, h = tip.winfo_reqwidth(), tip.winfo_reqheight()
        screen_w = tip.winfo_screenwidth()
        screen_h = tip.winfo_screenheight()
        x = min(max(4, x), screen_w - w - 8)
        y = min(max(4, y), screen_h - h - 8)
        tip.geometry(f"+{x}+{y}")
        self.tip = tip
        ToolTip._open = self

    def hide(self) -> None:
        if self.tip is not None:
            try:
                self.tip.destroy()
            except tk.TclError:
                pass
            self.tip = None
        if ToolTip._open is self:
            ToolTip._open = None


class FilePanel(ttk.Frame):
    """Папка + список файлов с галочками."""

    def __init__(self, master, *, app: "App", with_recursive: bool = True,
                 on_change=None, recent_key: str = ""):
        super().__init__(master, style="Card.TFrame")
        self.app = app
        self.on_change = on_change
        self.recent_key = recent_key
        self.folder = ""
        self.items: dict[str, dict] = {}
        self._gen = 0                                  # номер обхода папки
        self._q: queue.Queue = queue.Queue()
        try:
            self.preview_width = max(320, int(
                app.settings.get(f"preview_{recent_key}", 400)))
        except (TypeError, ValueError):
            self.preview_width = 400

        top = ttk.Frame(self, style="Card.TFrame")
        top.pack(fill="x", padx=14, pady=(12, 6))
        ttk.Label(top, text=T("Папка с исходными файлами:"), style="Card.TLabel",
                  font=(FONT_FAMILY, 10, "bold")).pack(side="left")
        self.var_folder = tk.StringVar()
        self.ent = ttk.Entry(top, textvariable=self.var_folder, font=(FONT_FAMILY, 10))
        self.ent.pack(side="left", fill="x", expand=True, padx=(10, 8))
        self.btn_browse = ttk.Button(top, text=T("Обзор…"), command=self.choose)
        self.btn_browse.pack(side="left")
        self.btn_reload = ttk.Button(top, text=T("Обновить"), command=self.reload)
        self.btn_reload.pack(side="left", padx=(6, 0))

        # недавние папки: выбираешь из списка — путь сразу подставляется выше
        recent = ttk.Frame(self, style="Card.TFrame")
        recent.pack(fill="x", padx=14)
        ttk.Label(recent, text=T("Недавние:"), style="CardMuted.TLabel").pack(side="left")
        self.cmb_recent = ttk.Combobox(recent, state="readonly", width=66, values=[])
        self.cmb_recent.pack(side="left", fill="x", expand=True, padx=(8, 0))
        self.cmb_recent.bind("<<ComboboxSelected>>", self._on_recent)

        self.var_rec = tk.BooleanVar(value=False)
        if with_recursive:
            opt = ttk.Frame(self, style="Card.TFrame")
            opt.pack(fill="x", padx=14)
            pal = app.pal
            self.tgl_rec = Toggle(opt, T("включая вложенные папки"), self.var_rec,
                                  command=self.reload, bg=pal["card"],
                                  fg=pal["muted"], font=(FONT_FAMILY, 9))
            self.tgl_rec.pack(side="left")

        self.split = tk.PanedWindow(self, orient=tk.HORIZONTAL, sashwidth=4,
                                    sashrelief=tk.FLAT, sashcursor="sb_h_double_arrow",
                                    showhandle=False, sashpad=0, bd=0,
                                    bg=self.app.pal["border"])
        self.split.pack(fill="both", expand=True, padx=14, pady=(6, 6))
        self._split_init_job = None
        self._split_press_width = None

        listbox = ttk.Frame(self.split, style="Card.TFrame")
        self.tree = ttk.Treeview(listbox, columns=("chk", "name", "kind", "size"),
                                 show="headings", height=9, selectmode="extended")
        self.tree.heading("chk", text="✓")
        self.tree.heading("name", text=T("Имя файла"))
        self.tree.heading("kind", text=T("Тип"))
        self.tree.heading("size", text=T("Размер"))
        self.tree.column("chk", width=34, anchor="center", stretch=False)
        self.tree.column("name", width=360, anchor="w", stretch=True)
        self.tree.column("kind", width=72, anchor="center", stretch=False)
        self.tree.column("size", width=88, anchor="e", stretch=False)
        sb = ttk.Scrollbar(listbox, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.split.add(listbox, stretch="always", minsize=320)

        self._preview_gen = 0
        self._preview_q: queue.Queue = queue.Queue()
        self._preview_path: Path | None = None
        self._preview_photo = None
        self._preview_pil = None
        self._preview_message: str | None = None
        self._preview_resize_job = None
        self._preview_text_id = None
        self._preview_wrap = 380

        self.preview_frame = tk.Frame(self.split, bg=self.app.pal["card"],
                                      highlightthickness=1,
                                      highlightbackground=self.app.pal["border"], bd=0)
        self.split.add(self.preview_frame, stretch="never", minsize=320)
        self.preview_canvas = tk.Canvas(self.preview_frame, width=300, height=150,
                                        bg=self.app.pal["card2"],
                                        highlightthickness=0, bd=0)
        self.preview_canvas.place(relx=0, rely=0, relwidth=1, relheight=1)
        self.preview_head = ttk.Label(self.preview_frame, text=T("Просмотр"),
                                      style="Treeview.Heading", anchor="w")
        self.preview_head.place(relx=0, rely=0, relwidth=1)
        self.preview_footer = ttk.Frame(self.preview_frame, style="Card.TFrame")
        self.preview_footer.place(relx=0, rely=1, relwidth=1, anchor="sw")
        self.preview_name = ttk.Label(self.preview_footer, text="", style="Card.TLabel",
                                      wraplength=380, justify="left")
        self.preview_name.pack(anchor="w", fill="x", pady=(8, 0))
        self.preview_meta = ttk.Label(self.preview_footer, text="", style="CardMuted.TLabel",
                                      wraplength=380, justify="left")
        self.preview_meta.pack(anchor="w", fill="x")
        self._show_preview_message(T("Выберите файл для просмотра"))
        self.preview_canvas.bind("<Configure>", self._on_preview_configure)
        self.preview_head.bind("<Configure>", self._on_preview_configure)
        self.preview_footer.bind("<Configure>", self._on_preview_configure)
        self.preview_frame.bind("<Configure>", self._on_preview_frame_configure)
        self.split.bind("<Configure>", self._on_split_configure)
        self.split.bind("<ButtonPress-1>", self._on_split_press, add="+")
        self.split.bind("<ButtonRelease-1>", self._on_split_release, add="+")

        self.tree.bind("<Button-1>", self._on_click)
        self.tree.bind("<space>", self._on_space)
        self.tree.bind("<Double-1>", self._on_double)
        self.tree.bind("<<TreeviewSelect>>", self._on_select)

        bottom = ttk.Frame(self, style="Card.TFrame")
        bottom.pack(fill="x", padx=14, pady=(0, 12))
        self.btn_all = ttk.Button(bottom, text=T("Выбрать все"), command=self.select_all)
        self.btn_all.pack(side="left")
        self.btn_none = ttk.Button(bottom, text=T("Снять все"), command=self.select_none)
        self.btn_none.pack(side="left", padx=6)
        self.lbl_count = ttk.Label(bottom, text=T("файлов не найдено"), style="CardMuted.TLabel")
        self.lbl_count.pack(side="left", padx=12)

        self.after(100, self._pump)

    # --- файлы ---------------------------------------------------------------
    def choose(self) -> None:
        """Окно «Обзор» открывается там, где последний раз выбирали папку."""
        start = self.folder
        if not start or not Path(start).is_dir():
            start = self.app.last_dir_of(self.recent_key)
        if not start or not Path(start).is_dir():
            try:
                start = str(Path.home())
            except Exception:                          # noqa: BLE001
                start = str(Path(sys.executable).resolve().parent)
        folder = filedialog.askdirectory(title=T("Выберите папку с файлами"),
                                         initialdir=start)
        if folder:
            self.app.remember_dir(self.recent_key, folder)
            self.set_folder(folder)

    def set_folder(self, folder: str) -> None:
        self.var_folder.set(folder)
        self.reload()

    def _on_recent(self, _event=None) -> None:
        chosen = self.cmb_recent.get().strip()
        if chosen and Path(chosen).is_dir():
            self.set_folder(chosen)

    def reload(self) -> None:
        folder = self.var_folder.get().strip().strip('"')
        self.folder = folder
        self._clear_preview()
        for iid in self.tree.get_children():
            self.tree.delete(iid)
        self.items.clear()
        self.app.autosave()                            # запомнить папку сразу
        if not folder or not Path(folder).is_dir():
            self.lbl_count.configure(text=T("файлов не найдено"))
            self._changed()
            return
        self._gen += 1
        self.lbl_count.configure(text=T("читаю папку…"))
        recursive = self.var_rec.get()
        threading.Thread(target=self._scan,
                         args=(folder, recursive, self._gen), daemon=True).start()

    def _scan(self, folder: str, recursive: bool, gen: int) -> None:
        try:
            files = core.list_sources(folder, recursive=recursive)
        except Exception:                              # noqa: BLE001
            files = []
        self._q.put((gen, files))                      # поток только кладёт в очередь

    def _pump(self) -> None:
        """Забрать список и готовые миниатюры в главном потоке."""
        try:
            while True:
                gen, files = self._q.get_nowait()
                if gen != self._gen:
                    continue                           # устаревший обход — выбрасываем
                self._fill(files)
        except queue.Empty:
            pass
        except tk.TclError:
            return
        try:
            while True:
                gen, result = self._preview_q.get_nowait()
                if gen != self._preview_gen:
                    continue                           # выбрана уже другая строка
                self._apply_preview(result)
        except queue.Empty:
            pass
        except tk.TclError:
            return
        try:
            self.after(100, self._pump)
        except tk.TclError:
            pass

    def _fill(self, files: list[Path]) -> None:
        self._clear_preview()
        for iid in self.tree.get_children():
            self.tree.delete(iid)
        self.items.clear()
        if files and self.recent_key:
            self.app.remember_recent(self.recent_key, self.folder)
        for f in files:
            try:
                size = f.stat().st_size
            except OSError:
                size = 0
            rel = f.name if f.parent == Path(self.folder) else str(f.relative_to(self.folder))
            iid = self.tree.insert("", "end",
                                   values=("☑", rel, core.kind_of(f), human_size(size)))
            self.items[iid] = {"path": f, "checked": True, "size": size}
        self._update_count()
        self._changed()

    # --- галочки -------------------------------------------------------------
    def _on_click(self, event) -> None:
        if self.tree.identify_column(event.x) != "#1":
            return
        row = self.tree.identify_row(event.y)
        if row:
            self._toggle(row)
            return "break"

    def _on_space(self, _event=None) -> None:
        for row in self.tree.selection():
            self._toggle(row, redraw=False)
        self._update_count()
        self._changed()

    def _on_double(self, event) -> None:
        row = self.tree.identify_row(event.y)
        if row:
            self._toggle(row)

    # --- просмотр выбранного файла -------------------------------------------
    def _on_select(self, _event=None) -> None:
        selection = self.tree.selection()
        if not selection:
            self._clear_preview()
            return
        focus = self.tree.focus()
        row = focus if focus in selection else selection[-1]
        item = self.items.get(row)
        if item:
            self._show_preview(item["path"])
        else:
            self._clear_preview()

    def _show_preview_message(self, text: str) -> None:
        self._preview_message = text
        self._preview_pil = None
        self._preview_photo = None
        self._draw_preview_message(text)

    def _draw_preview_message(self, text: str) -> None:
        self.preview_canvas.delete("all")
        width, height = self._preview_canvas_size()
        top, bottom = self._preview_overlays()
        area_height = max(1, height - top - bottom)
        self._preview_text_id = self.preview_canvas.create_text(
            width / 2, top + area_height / 2, text=text,
            fill=self.app.pal["muted"],
            font=(FONT_FAMILY, 9), width=max(80, width - 30), justify="center")

    def _preview_overlays(self) -> tuple[int, int]:
        header = self.preview_head.winfo_height()
        if header <= 1:
            header = self.preview_head.winfo_reqheight()
        footer = self.preview_footer.winfo_height()
        if footer <= 1:
            footer = self.preview_footer.winfo_reqheight()
        return header, footer

    def _preview_canvas_size(self) -> tuple[int, int]:
        width = self.preview_canvas.winfo_width()
        height = self.preview_canvas.winfo_height()
        if width <= 1:
            width = int(self.preview_canvas.cget("width"))
        if height <= 1:
            height = int(self.preview_canvas.cget("height"))
        return max(1, width), max(1, height)

    def _on_preview_configure(self, _event=None) -> None:
        if self._preview_resize_job is None:
            try:
                self._preview_resize_job = self.after(50, self._redraw_preview)
            except tk.TclError:
                pass

    def _on_split_configure(self, event=None) -> None:
        if self._split_init_job is not None:
            try:
                self.after_cancel(self._split_init_job)
            except tk.TclError:
                pass
        try:
            self._split_init_job = self.after(100, self._apply_split_width)
        except tk.TclError:
            self._split_init_job = None

    def _apply_split_width(self) -> None:
        self._split_init_job = None
        self._ensure_split_width()

    def _ensure_split_width(self) -> None:
        width = self.split.winfo_width()
        if width <= 300:
            return
        available = max(320, width - 4 - 320)
        preview = max(320, min(self.preview_width, available))
        actual = self.preview_frame.winfo_width()
        if abs(actual - preview) <= 1:
            return
        self.split.sash_place(0, max(0, width - preview - 4), 0)

    def _on_split_press(self, _event=None) -> None:
        if self._split_init_job is not None:
            try:
                self.after_cancel(self._split_init_job)
            except tk.TclError:
                pass
            self._split_init_job = None
        self._split_press_width = self.preview_frame.winfo_width()

    def _on_split_release(self, _event=None) -> None:
        start = self._split_press_width
        self._split_press_width = None
        if start is None:
            return
        width = self.preview_frame.winfo_width()
        if width < 320 or width == start:
            return
        self.preview_width = width
        self.app.autosave()

    def _on_preview_frame_configure(self, event=None) -> None:
        width = event.width if event is not None else self.preview_frame.winfo_width()
        if width <= 1:
            return
        wrap = max(120, width - 20)
        if wrap == self._preview_wrap:
            return
        self._preview_wrap = wrap
        self.preview_name.configure(wraplength=wrap)
        self.preview_meta.configure(wraplength=wrap)
        if self._split_press_width is None and self._split_init_job is None:
            self._ensure_split_width()

    def _redraw_preview(self) -> None:
        self._preview_resize_job = None
        try:
            if self._preview_pil is not None:
                self._render_preview_image()
            elif self._preview_message is not None:
                self._draw_preview_message(self._preview_message)
        except tk.TclError:
            pass

    def _render_preview_image(self) -> None:
        if self._preview_pil is None:
            return
        width, height = self._preview_canvas_size()
        top, bottom = self._preview_overlays()
        area_height = max(1, height - top - bottom)
        image = self._preview_pil.copy()
        image.thumbnail((max(1, width - 16), max(1, area_height - 16)),
                        Image.Resampling.LANCZOS)
        self._preview_photo = ImageTk.PhotoImage(image)
        self.preview_canvas.delete("all")
        self._preview_text_id = None
        self.preview_canvas.create_image(width / 2, top + area_height / 2,
                                         image=self._preview_photo, anchor="center")

    def _show_preview(self, path: Path) -> None:
        self._preview_gen += 1
        gen = self._preview_gen
        self._preview_path = path
        self.preview_name.configure(text=path.name)
        self.preview_meta.configure(text="")
        self._show_preview_message(T("Загрузка…"))
        threading.Thread(target=self._load_preview, args=(path, gen), daemon=True).start()

    def _clear_preview(self) -> None:
        self._preview_gen += 1
        self._preview_path = None
        self.preview_name.configure(text="")
        self.preview_meta.configure(text="")
        self._show_preview_message(T("Выберите файл для просмотра"))

    def _load_preview(self, path: Path, gen: int) -> None:
        try:
            result = self._preview_worker(path)
        except Exception as exc:                           # noqa: BLE001
            result = {"ok": False, "path": path, "error": str(exc)}
        self._preview_q.put((gen, result))

    @staticmethod
    def _preview_worker(path: Path) -> dict:
        size = path.stat().st_size
        ext = path.suffix.lower().lstrip(".")
        pages = None
        if ext == "pdf":
            pages = core._pdf_page_count(path)
            it = core._pdf_pages(path, dpi=96)
            try:
                frame = next(it)
            finally:
                it.close()
            kind = "pdf"
        else:
            it = core._open_frames(path)
            try:
                frame, _count = next(it)
            finally:
                it.close()
            kind = "image"
        if frame.mode not in ("RGB", "RGBA"):
            if "A" in frame.getbands() or "transparency" in frame.info:
                frame = frame.convert("RGBA")
            else:
                frame = frame.convert("RGB")
        width, height = frame.size
        frame.thumbnail((1600, 1600), Image.Resampling.LANCZOS)
        return {"ok": True, "path": path, "kind": kind, "fmt": ext.upper(),
                "width": width, "height": height, "pages": pages,
                "size": size, "image": frame}

    @staticmethod
    def _preview_file_meta(path: Path) -> str:
        try:
            size = path.stat().st_size
        except OSError:
            size = 0
        fmt = path.suffix.lstrip(".").upper() or "—"
        return f"{fmt} · {human_size(size)}"

    def _apply_preview(self, result: dict) -> None:
        path = result.get("path")
        if not result.get("ok"):
            if path is not None:
                self.preview_name.configure(text=path.name)
                self.preview_meta.configure(text=self._preview_file_meta(path))
            self._show_preview_message(T("Просмотр недоступен"))
            return
        self._preview_pil = result["image"]
        self._preview_message = None
        self._render_preview_image()
        self.preview_name.configure(text=path.name)
        if result["kind"] == "pdf":
            meta = T("PDF · страница 1 из {pages} · {size}",
                     pages=result["pages"], size=human_size(result["size"]))
        else:
            meta = (f"{result['fmt']} · {result['width']}×{result['height']} · "
                    f"{human_size(result['size'])}")
        self.preview_meta.configure(text=meta)

    def apply_theme(self) -> None:
        pal = self.app.pal
        self.split.configure(bg=pal["border"])
        self.preview_frame.configure(bg=pal["card"],
                                     highlightbackground=pal["border"])
        self.preview_canvas.configure(bg=pal["card2"])
        if self._preview_text_id is not None:
            try:
                self.preview_canvas.itemconfigure(self._preview_text_id,
                                                  fill=pal["muted"])
            except tk.TclError:
                self._preview_text_id = None

    def _toggle(self, row: str, redraw: bool = True) -> None:
        item = self.items.get(row)
        if not item:
            return
        item["checked"] = not item["checked"]
        if redraw:
            self._paint(row)
            self._update_count()
            self._changed()

    def _paint(self, row: str) -> None:
        self.tree.set(row, "chk", "☑" if self.items[row]["checked"] else "☐")

    def select_all(self) -> None:
        for row, item in self.items.items():
            item["checked"] = True
            self._paint(row)
        self._update_count()
        self._changed()

    def select_none(self) -> None:
        for row, item in self.items.items():
            item["checked"] = False
            self._paint(row)
        self._update_count()
        self._changed()

    def _update_count(self) -> None:
        total = len(self.items)
        chosen = sum(1 for i in self.items.values() if i["checked"])
        self.lbl_count.configure(text=T("выбрано {chosen} из {total}", chosen=chosen, total=total))

    def _changed(self) -> None:
        if self.on_change:
            self.on_change()

    def selected(self) -> list[Path]:
        return [i["path"] for i in self.items.values() if i["checked"]]

    def total(self) -> int:
        return len(self.items)


# ---------------------------------------------------------------- вкладки ---

class BaseTab(ttk.Frame):
    """Общее для двух вкладок: список, кнопки, прогресс, журнал."""

    hint = ""
    recent_key = ""                                    # "img" / "vid" — для «Недавних»

    def __init__(self, master, app: "App"):
        super().__init__(master, style="Bg.TFrame")
        self.app = app
        self.stop_event = threading.Event()
        self.worker: threading.Thread | None = None
        self.queue: queue.Queue = queue.Queue()
        self.last_out: Path | None = None

        pad = {"padx": 14}

        self.files = FilePanel(self, app=app, on_change=self._on_files_change,
                               recent_key=self.recent_key)
        self.files.pack(fill="both", expand=True, **pad, pady=(12, 0))

        self.options = ttk.Frame(self, style="Card.TFrame")
        self.options.pack(fill="x", **pad, pady=(12, 0))
        self.build_options(self.options)

        actions = ttk.Frame(self, style="Bg.TFrame")
        actions.pack(fill="x", **pad, pady=(12, 0))
        self.btn_go = tk.Button(actions, text="  " + T("Конвертировать") + "  ", command=self.start,
                                font=(FONT_FAMILY, 10, "bold"), bg=app.pal["accent"],
                                fg="white", activebackground=app.pal["accent"],
                                activeforeground="white", relief="flat", bd=0,
                                padx=10, pady=7, cursor="hand2",
                                disabledforeground="#e8edf8")
        self.btn_go.pack(side="left")
        self.btn_stop = ttk.Button(actions, text=T("Отмена"), command=self.cancel, state="disabled")
        self.btn_stop.pack(side="left", padx=8)
        self.btn_open = ttk.Button(actions, text=T("Открыть папку"), command=self.open_out,
                                   state="disabled")
        self.btn_open.pack(side="left")
        # куда сохраняла в прошлый раз — видно сразу, клик открывает папку
        self.lbl_last = tk.Label(actions, text="", bg=app.pal["bg"],
                                 fg=app.pal["muted"], font=(FONT_FAMILY, 8),
                                 cursor="hand2", anchor="w")
        self.lbl_last.pack(side="left", padx=10)
        self.lbl_last.bind("<Button-1>", lambda e: self.open_out())

        self.progress = ttk.Progressbar(actions, mode="determinate", maximum=100, length=240)
        self.progress.pack(side="right")
        self.lbl_status = ttk.Label(actions, text="", style="BgMuted.TLabel")
        self.lbl_status.pack(side="right", padx=10)

        logbox = ttk.Frame(self, style="Card.TFrame")
        logbox.pack(fill="both", expand=False, **pad, pady=(12, 14))
        head = ttk.Frame(logbox, style="Card.TFrame")
        head.pack(fill="x", padx=10, pady=(8, 0))
        ttk.Label(head, text=T("Журнал"), style="Card.TLabel",
                  font=(FONT_FAMILY, 9, "bold")).pack(side="left")
        self.lbl_hint = ttk.Label(head, text=T(self.hint), style="CardMuted.TLabel")
        self.lbl_hint.pack(side="right")
        body = ttk.Frame(logbox, style="Card.TFrame")
        body.pack(fill="both", expand=True, padx=10, pady=(4, 10))
        self.log = tk.Text(body, height=5, wrap="word", relief="flat", bd=0,
                           bg=app.pal["log_bg"], fg=app.pal["text"],
                           font=(FONT_MONO, 9), padx=10, pady=8, state="disabled")
        lsb = ttk.Scrollbar(body, orient="vertical", command=self.log.yview)
        self.log.configure(yscrollcommand=lsb.set)
        lsb.pack(side="right", fill="y")
        self.log.pack(side="left", fill="both", expand=True)
        self._retag_log()
        self.log.configure(state="normal")
        self.log.insert("end", T("Журнал пуст. Выберите папку и нажмите «Конвертировать».") + "\n", "dim")
        self.log.configure(state="disabled")

        self._set_go(False)
        self.after(120, self._poll)

    # --- тема ----------------------------------------------------------------
    def _retag_log(self) -> None:
        pal = self.app.pal
        # «Готово» — в цвет акцента, как и всё оформление; красный остаётся ошибкам
        self.log.tag_configure("ok", foreground=pal["accent"],
                               font=(FONT_FAMILY, 10, "bold"))
        self.log.tag_configure("err", foreground=pal["err"])
        self.log.tag_configure("dim", foreground=pal["muted"])
        self.log.tag_configure("head", foreground=pal["text"])

    def apply_theme(self) -> None:
        pal = self.app.pal
        self.files.apply_theme()
        if hasattr(self.files, "tgl_rec"):
            self.files.tgl_rec.configure(bg=pal["card"], fg=pal["muted"])
        self.lbl_last.configure(bg=pal["bg"], fg=pal["muted"])
        self.log.configure(bg=pal["log_bg"], fg=pal["text"], insertbackground=pal["text"])
        self._retag_log()
        self._set_go(not self._busy() and bool(self.files.selected()))

    def _set_go(self, on: bool) -> None:
        """Включить/выключить главную кнопку. Активная — оранжевая, как и всё в окне."""
        pal = self.app.pal
        self.btn_go.configure(
            state="normal" if on else "disabled",
            bg=pal["accent"] if on else pal["go_off"],
            activebackground=pal["accent_dark"] if on else pal["go_off"],
            cursor="hand2" if on else "arrow",
            fg="#ffffff",
            disabledforeground=pal["go_off_fg"])

    # --- наследники ----------------------------------------------------------
    def build_options(self, parent: ttk.Frame) -> None:
        raise NotImplementedError

    def collect_options(self) -> dict:
        """Настройки с полей окна — читаются ТОЛЬКО в главном потоке."""
        raise NotImplementedError

    def run_job(self, files: list[Path], opts: dict, progress, stop) -> core.Report:
        raise NotImplementedError

    def describe(self) -> str:
        return ""

    # --- общее ---------------------------------------------------------------
    def _on_files_change(self) -> None:
        n = len(self.files.selected())
        self._set_go(bool(n) and not self._busy())

    def _busy(self) -> bool:
        return self.worker is not None and self.worker.is_alive()

    def write_log(self, text: str, tag: str = "head") -> None:
        self.log.configure(state="normal")
        self.log.insert("end", text + "\n", tag)
        self.log.see("end")
        self.log.configure(state="disabled")

    def clear_log(self) -> None:
        self.log.configure(state="normal")
        self.log.delete("1.0", "end")
        self.log.configure(state="disabled")

    def start(self) -> None:
        if self._busy():
            return
        if self.winfo_toplevel().job_running(exclude=self):
            messagebox.showinfo(APP_NAME, T("Сначала дождитесь окончания другой работы — "
                                            "программа делает одну за раз."))
            return
        files = self.files.selected()
        if not files:
            messagebox.showwarning(APP_NAME, T("Не выбран ни один файл."))
            return
        opts = self.collect_options()                  # главный поток: читаем поля
        if not self.prepare(files, opts):              # спросить про существующее
            return
        self.stop_event.clear()
        self.clear_log()
        self.progress.configure(value=0)
        self._set_go(False)
        self.btn_stop.configure(state="normal")
        self.btn_open.configure(state="disabled")
        self.lbl_status.configure(text=T("работаю…"))
        self.write_log(T("{desc} · файлов: {n}", desc=self.describe(), n=len(files)), "head")
        if opts.get("note"):
            self.write_log(opts["note"], "err")
        if opts.get("overwrite"):
            self.write_log(T("пишу поверх существующих файлов"), "dim")
        self.worker = threading.Thread(target=self._work, args=(files, opts), daemon=True)
        self.worker.start()

    # --- переопределяют вкладки: что уже есть на диске и куда писать ----------
    def prepare(self, files, opts) -> bool:
        """Вернуть False, если пользователь передумал (нажал «Отмена»)."""
        return True

    def _work(self, files: list[Path], opts: dict) -> None:
        try:
            report = self.run_job(
                files, opts,
                progress=lambda done, total, name: self.queue.put(("prog", done, total, name)),
                stop=self.stop_event,
            )
            self.queue.put(("done", report))
        except core.Cancelled:
            self.queue.put(("cancel",))
        except Exception as exc:                       # noqa: BLE001
            self.queue.put(("fail", f"{exc}", traceback.format_exc()))

    def _poll(self) -> None:
        try:
            while True:
                msg = self.queue.get_nowait()
                kind = msg[0]
                if kind == "prog":
                    _, done, total, name = msg
                    self.progress.configure(maximum=max(1, total), value=done)
                    self.lbl_status.configure(text=f"{done} / {total} · {name}"[:70])
                elif kind == "done":
                    self._finish(msg[1])
                elif kind == "cancel":
                    self._reset(T("отменено пользователем"))
                    self.write_log(T("Остановлено пользователем. Часть файлов могла не успеть."), "err")
                    self.progress.configure(value=0)
                elif kind == "fail":
                    self._reset(T("ошибка"))
                    self.write_log(T("ОШИБКА: {msg}", msg=msg[1]), "err")
                    for line in msg[2].strip().splitlines()[-3:]:
                        self.write_log("  " + line.strip(), "dim")
                    self.progress.configure(value=0)
        except queue.Empty:
            pass
        except tk.TclError:
            return                                     # окно уже закрыто
        try:
            self.after(120, self._poll)
        except tk.TclError:
            pass

    def _reset(self, status: str = "") -> None:
        self._set_go(bool(self.files.selected()))
        self.btn_stop.configure(state="disabled")
        self.lbl_status.configure(text=status)

    def _finish(self, report: core.Report) -> None:
        self.last_out = report.out_dir
        self._reset(report.summary())
        self.app.autosave()                            # запомнить результат сразу
        self.progress.configure(value=self.progress["maximum"])
        for line in report.extra:
            self.write_log("• " + line, "dim")
        for name, why in report.skipped:
            self.write_log(T("пропущен {name}: {why}", name=name, why=why), "dim")
        for name, why in report.errors:
            self.write_log(T("ОШИБКА {name}: {why}", name=name, why=why), "err")
        summary = report.summary()
        self.write_log(summary[:1].upper() + summary[1:], "ok")   # «Готово файлов…»
        self.write_log(T("Папка результата: {path}", path=report.out_dir), "head")
        if report.out_dir.exists():
            self.btn_open.configure(state="normal")
            self.lbl_last.configure(text=T("прошлый результат: {path}", path=report.out_dir))

    def cancel(self) -> None:
        if self._busy():
            self.stop_event.set()
            self.btn_stop.configure(state="disabled")
            self.lbl_status.configure(text=T("останавливаю…"))

    def open_out(self) -> None:
        if self.last_out and Path(self.last_out).exists():
            try:
                open_path(self.last_out)
            except OSError as exc:
                messagebox.showerror(APP_NAME, T("не удалось открыть папку: {exc}", exc=exc))


class ImagesTab(BaseTab):
    hint = "картинки и PDF → другой формат"
    recent_key = "img"

    def build_options(self, parent: ttk.Frame) -> None:
        row = ttk.Frame(parent, style="Card.TFrame")
        row.pack(fill="x", padx=14, pady=12)

        ttk.Label(row, text=T("Сохранить в формате:"), style="Card.TLabel",
                  font=(FONT_FAMILY, 10, "bold")).pack(side="left")
        self.var_fmt = tk.StringVar(value="jpg")
        self.cmb_fmt = ttk.Combobox(row, textvariable=self.var_fmt, width=10, state="readonly",
                                    values=core.TARGET_FORMATS)
        self.cmb_fmt.pack(side="left", padx=(8, 18))
        self.cmb_fmt.bind("<<ComboboxSelected>>", lambda e: self._sync_quality())

        self.lbl_q = ttk.Label(row, text=T("Качество:"), style="Card.TLabel")
        self.lbl_q.pack(side="left")
        self.var_q = tk.IntVar(value=90)
        self.scale_q = ttk.Scale(row, from_=50, to=100, variable=self.var_q, length=150,
                                 command=lambda _v: self._q_text())
        self.scale_q.pack(side="left", padx=(8, 6))
        self.lbl_q_val = ttk.Label(row, text="90", style="CardMuted.TLabel", width=4)
        self.lbl_q_val.pack(side="left")

        ttk.Label(row, text=T("   PDF: каждая страница отдельным файлом"),
                  style="CardMuted.TLabel").pack(side="left")

        row2 = ttk.Frame(parent, style="Card.TFrame")
        row2.pack(fill="x", padx=14, pady=(0, 12))
        ttk.Label(row2, text=T("Размер:"), style="Card.TLabel",
                  font=(FONT_FAMILY, 10, "bold")).pack(side="left")
        self.var_size = tk.StringVar(value=T(list(core.SIZE_CHOICES)[0]))
        self.cmb_size = ttk.Combobox(row2, textvariable=self.var_size, width=16,
                                     state="readonly", values=shown(core.SIZE_CHOICES))
        self.cmb_size.pack(side="left", padx=(8, 18))
        pal = self.app.pal
        self.var_meta = tk.BooleanVar(value=True)
        self.tgl_meta = Toggle(row2, T(META_TEXT), self.var_meta, bg=pal["card"],
                               fg=pal["text"], font=(FONT_FAMILY, 9))
        self.tgl_meta.pack(side="left")
        self.var_over = tk.BooleanVar(value=False)
        row3 = ttk.Frame(parent, style="Card.TFrame")
        row3.pack(fill="x", padx=14, pady=(0, 12))
        self.tgl_over = Toggle(row3, T("Переписывать файл?"), self.var_over,
                               bg=pal["card"], fg=pal["text"],
                               font=(FONT_FAMILY, 9))
        self.tgl_over.pack(side="left")

    def apply_theme(self) -> None:
        super().apply_theme()
        pal = self.app.pal
        self.tgl_meta.configure(bg=pal["card"], fg=pal["text"])
        self.tgl_over.configure(bg=pal["card"], fg=pal["text"])

    def _q_text(self) -> None:
        self.lbl_q_val.configure(text=str(self.var_q.get()))

    def _sync_quality(self) -> None:
        on = self.var_fmt.get() in core.QUALITY_FORMATS
        st = "normal" if on else "disabled"
        self.scale_q.configure(state=st)
        self.lbl_q.configure(state=st)

    def describe(self) -> str:
        return T("Конвертация в {fmt}", fmt=self.var_fmt.get())

    def prepare(self, files, opts) -> bool:
        """Папка результата: переключатель решает — перезаписать или (1)."""
        src = Path(self.files.folder) if self.files.folder else Path(files[0]).parent
        folder = core.plan_dir(src, opts["target"])
        if core.holds_sources(folder, files) or core._same_dir(folder, src):
            # исходная папка сама называется как формат: писать «рядом» = в неё же
            messagebox.showwarning(
                APP_NAME,
                T("Вы пытаетесь перезаписать исходный файл — выберите другой формат"))
            return False
        if not folder.is_dir():
            opts["out_dir"] = str(folder)
            opts["overwrite"] = False
            return True
        if self.var_over.get():
            opts["out_dir"] = str(folder)
            opts["overwrite"] = True
        else:
            opts["out_dir"] = str(core.unique_dir(src.parent, opts["target"]))
            opts["overwrite"] = False
        return True

    def collect_options(self) -> dict:
        return {"target": self.var_fmt.get(), "quality": int(self.var_q.get()),
                "max_side": core.SIZE_CHOICES.get(key_of(self.var_size.get(), core.SIZE_CHOICES)),
                "keep_meta": bool(self.var_meta.get())}

    def run_job(self, files, opts, progress, stop) -> core.Report:
        return core.convert_images(
            files,
            target=opts["target"],
            quality=opts["quality"],
            progress=progress,
            stop=stop,
            out_dir=Path(opts["out_dir"]) if opts.get("out_dir") else None,
            overwrite=bool(opts.get("overwrite")),
            clear=bool(opts.get("clear")),
            source_dir=Path(self.files.folder) if self.files.folder else None,
            keep_meta=bool(opts.get("keep_meta")),
            max_side=opts.get("max_side"),
        )


class VideoTab(BaseTab):
    hint = "картинки → видео, одна картинка = один кадр"
    recent_key = "vid"

    def build_options(self, parent: ttk.Frame) -> None:
        row = ttk.Frame(parent, style="Card.TFrame")
        row.pack(fill="x", padx=14, pady=(12, 4))

        ttk.Label(row, text=T("Формат:"), style="Card.TLabel",
                  font=(FONT_FAMILY, 10, "bold")).pack(side="left")
        self.var_fmt = tk.StringVar(value="mp4")
        self.cmb_fmt = ttk.Combobox(row, textvariable=self.var_fmt, width=6,
                                    state="readonly", values=core.VIDEO_FORMATS)
        self.cmb_fmt.pack(side="left", padx=(8, 18))

        ttk.Label(row, text=T("Разрешение:"), style="Card.TLabel",
                  font=(FONT_FAMILY, 10, "bold")).pack(side="left")
        self.var_res = tk.StringVar(value=T(list(core.RESOLUTIONS)[1]))
        self.cmb_res = ttk.Combobox(row, textvariable=self.var_res, width=26,
                                    state="readonly", values=shown(core.RESOLUTIONS))
        self.cmb_res.pack(side="left", padx=(8, 18))

        ttk.Label(row, text=T("Кадров в секунду:"), style="Card.TLabel",
                  font=(FONT_FAMILY, 10, "bold")).pack(side="left")
        self.var_fps = tk.StringVar(value=f"{core.DEFAULT_FPS:g}")
        self.cmb_fps = ttk.Combobox(row, textvariable=self.var_fps, width=7,
                                    state="readonly",
                                    values=[f"{f:g}" for f in core.FPS_CHOICES])
        self.cmb_fps.pack(side="left", padx=(8, 18))

        row2 = ttk.Frame(parent, style="Card.TFrame")
        row2.pack(fill="x", padx=14, pady=(4, 12))

        ttk.Label(row2, text=T("Битрейт (кбит/с):"), style="Card.TLabel",
                  font=(FONT_FAMILY, 10, "bold")).pack(side="left")
        self.var_bitrate = tk.StringVar(value=str(core.DEFAULT_BITRATE))
        self.cmb_bitrate = ttk.Combobox(row2, textvariable=self.var_bitrate, width=7,
                                        state="readonly",
                                        values=shown(str(b) for b in core.BITRATES))
        self.cmb_bitrate.pack(side="left", padx=(8, 18))

        ttk.Label(row2, text=T("Кадр:"), style="Card.TLabel",
                  font=(FONT_FAMILY, 10, "bold")).pack(side="left")
        self.var_fit = tk.StringVar(value=T(list(core.FIT_MODES)[0]))
        self.cmb_fit = ttk.Combobox(row2, textvariable=self.var_fit, width=28,
                                    state="readonly", values=shown(core.FIT_MODES))
        self.cmb_fit.pack(side="left", padx=(8, 18))

        ttk.Label(row2, text=T("Картинка держится:"), style="Card.TLabel",
                  font=(FONT_FAMILY, 10, "bold")).pack(side="left")
        self.var_hold = tk.StringVar(value=T(list(core.HOLD_CHOICES)[0]))
        self.cmb_hold = ttk.Combobox(row2, textvariable=self.var_hold, width=7,
                                     state="readonly", values=shown(core.HOLD_CHOICES))
        self.cmb_hold.pack(side="left", padx=(8, 0))
        self.var_over = tk.BooleanVar(value=False)
        row3 = ttk.Frame(parent, style="Card.TFrame")
        row3.pack(fill="x", padx=14, pady=(0, 12))
        self.tgl_over = Toggle(row3, T("Переписывать файл?"), self.var_over,
                               bg=self.app.pal["card"], fg=self.app.pal["text"],
                               font=(FONT_FAMILY, 9))
        self.tgl_over.pack(side="left")

    def apply_theme(self) -> None:
        super().apply_theme()
        self.tgl_over.configure(bg=self.app.pal["card"], fg=self.app.pal["text"])

    def describe(self) -> str:
        hold = self.var_hold.get()
        return (T("Видео {fmt} · {res} · {fps} к/с · {br}", fmt=self.var_fmt.get(),
                  res=self.var_res.get(), fps=self.var_fps.get(), br=self.var_bitrate.get())
                + ("" if core.HOLD_CHOICES.get(key_of(hold, core.HOLD_CHOICES), 0) == 0
                   else T(" · по {hold} на картинку", hold=hold)))

    def collect_options(self) -> dict:
        br = key_of(self.var_bitrate.get().strip(), [str(b) for b in core.BITRATES])
        return {
            "fmt": self.var_fmt.get(),
            "size": core.RESOLUTIONS.get(key_of(self.var_res.get(), core.RESOLUTIONS)),
            "fps": float(self.var_fps.get().replace(",", ".") or core.DEFAULT_FPS),
            "bitrate": int(br) if br.isdigit() else None,
            "fit": core.FIT_MODES.get(key_of(self.var_fit.get(), core.FIT_MODES), "contain"),
            "hold": core.HOLD_CHOICES.get(key_of(self.var_hold.get(), core.HOLD_CHOICES), 0),
        }

    def prepare(self, files, opts) -> bool:
        """Видео с тем же именем: переключатель — перезаписать или (1)."""
        src = Path(self.files.folder) if self.files.folder else Path(files[0]).parent
        folder = core.plan_dir(src, opts["fmt"])
        name = src.name or "video"
        target = folder / f"{name}.{opts['fmt']}"
        if core._key(target) in {core._key(Path(f)) for f in files}:
            messagebox.showwarning(
                APP_NAME,
                T("Вы пытаетесь перезаписать исходный файл — выберите другой формат"))
            return False
        if not target.exists():
            opts["out_path"] = str(target)             # папка есть — пишем в неё
            opts["overwrite"] = False
            return True
        if self.var_over.get():
            opts["out_path"] = str(target)
            opts["overwrite"] = True
            return True
        folder.mkdir(parents=True, exist_ok=True)
        n = 1
        while (folder / f"{name} ({n}).{opts['fmt']}").exists():
            n += 1
        opts["out_path"] = str(folder / f"{name} ({n}).{opts['fmt']}")
        opts["overwrite"] = False
        return True

    def run_job(self, files, opts, progress, stop) -> core.Report:
        return core.make_video(
            files,
            fmt=opts["fmt"],
            size=opts["size"],
            fps=opts["fps"],
            fit=opts["fit"],
            bitrate=opts["bitrate"],
            progress=progress,
            stop=stop,
            out_path=Path(opts["out_path"]) if opts.get("out_path") else None,
            overwrite=bool(opts.get("overwrite")),
            source_dir=Path(self.files.folder) if self.files.folder else None,
            hold=opts.get("hold", 0),
        )


# ----------------------------------------------------------------- справка ---

HELP_TEXT = """\
ЧТО ЭТО

TransFormator переводит картинки из одного формата в другой и собирает
видео из картинок. Всё считается на этом компьютере: интернет не нужен,
ничего не отправляется в сеть, ничего не устанавливается. Единственное
исключение — кнопки «Проверить обновление» и «Обновить ffmpeg» в окне
«Кодеки…», и только по нажатию.


ВКЛАДКА «ПАКЕТНАЯ КОНВЕРТАЦИЯ» — картинка в другой формат

1. «Обзор…» — выберите папку с исходными файлами. Все файлы в ней сразу
   отмечены галочками (☑).
2. Щёлкните по квадратику слева, чтобы снять галочку с ненужного файла.
   Кнопки «Выбрать все» / «Снять все» — для всей папки разом. Галочка
   «включая вложенные папки» добавляет файлы из подпапок.
3. «Сохранить в формате» — 22 формата:
     • привычные: jpg, png, webp, avif, heic, bmp, tiff, gif, ico, pdf;
     • heic — формат фото с iPhone (качество 50–100, прозрачность держит);
     • для полиграфии и обмена: jp2 (JPEG 2000), tga, pcx, eps, sgi, dds;
     • без сжатия, «сырые»: ppm, pgm (серый), pbm (ч/б), xbm, qoi, icns.
4. «Качество» (50–100) работает для jpg, webp, avif, jp2 и tiff. 90 — разумно.
   У jp2 качество — это степень сжатия: 90 почти без потерь, 50 мельче.
5. «Размер» — уменьшить картинки: длинная сторона не больше 1920, 1280…
   пикселей. «как есть» — без изменений. Маленькие не увеличиваются.
6. «сохранять данные съёмки» — перенести дату, камеру и прочее из снимка.
   Координаты GPS вырезаются всегда. Поворот фото с телефона и цветовой
   профиль (например, iPhone) сохраняются в любом случае.
7. «Переписывать файл?» — включён: писать в существующую папку формата,
   заменяя файлы с теми же именами; выключен: создать рядом новую папку
   «jpg (1)».
8. «Конвертировать».

Анимированный GIF и многостраничный TIFF: каждый кадр — отдельным файлом,
снимок_кадр01.png, снимок_кадр02.png…

Прозрачность сохраняют png, webp, avif, gif, tiff, tga, dds, sgi, jp2, ico.
В jpg, bmp, pcx, eps, pgm, pbm она ложится на белый фон (формат не умеет альфу).
ECW, JLS, JXL и RAW (снимки с фотоаппарата) программа записать не может:
это отдельные библиотеки, которых в сборке нет.

Куда попадает результат:
    было:   C:\\Фото\\Снимки
    стало:  C:\\Фото\\jpg        (рядом с исходной папкой)

Если папка jpg уже существует, всё решает переключатель «Переписывать файл?».
Если исходная папка САМА называется jpg, программа покажет «Вы пытаетесь
перезаписать исходный файл — выберите другой формат» и ничего не тронет.
Если у двух исходных файлов получится одинаковое имя, второй станет
«имя (1).jpg», третий — «имя (2).jpg» и так далее.

PDF — это документ, а не картинка. Каждая его страница сохраняется
отдельным файлом: Скан_стр01.jpg, Скан_стр02.jpg…
Прозрачность (png с альфой) при сохранении в jpg, bmp или pdf ложится
на белый фон — иначе формат её не поддерживает.


ВКЛАДКА «КОНВЕРТАЦИЯ КАРТИНКИ В ВИДЕО» — картинки в видеопоследовательность

1. «Обзор…» — папка с картинками, галочки так же.
2. «Формат»: mp4 (играет везде), mkv (то же в другом контейнере),
   mov (для Apple и монтажных программ), webm (открытый, для браузера),
   mpg (MPEG-2 — старые плееры, DVD), avi (самый старый).
3. «Разрешение»: 720p, FullHD, 2K, 4K — или «как есть», тогда размер
   кадра берётся с первой картинки.
4. «Кадров в секунду»: 10, 15, 20, 23.97, 24, 25, 29.97, 30, 60 (по умолчанию 25).
   23.97 и 29.97 — «киношные» частоты, 60 — для плавной анимации.
5. «Битрейт (кбит/с)» — сколько данных на секунду:
   • «Авто» — программа сама держит постоянное качество;
   • 15000 (по умолчанию) — отличное качество, крупный файл;
   • 3000–8000 — разумно для интернета и телефона;
   • 200–1024 — маленькие файлы, качество заметно ниже.
6. «Кадр» — как картинка встаёт в рамку:
     • «Вписать целиком (с полями)» — видно всё, по краям чёрные поля;
     • «Заполнить с обрезкой краёв» — заполняет кадр целиком, лишнее
       обрезается;
     • «Растянуть по размеру» — без сохранения пропорций.
7. «Картинка держится» — «1 кадр» (покадровая анимация) или 0.5–10 секунд
   на каждую картинку (слайд-шоу).
8. «Переписывать файл?» — включён: заменить существующее видео; выключен:
   рядом появится «Кадры (1).mp4», «Кадры (2).mp4»…
9. «Конвертировать».

Если видео с таким именем уже есть, всё решает переключатель «Переписывать
файл?».

ОДНА КАРТИНКА = ОДИН КАДР (если «Картинка держится: 1 кадр»).
    100 картинок при 25 к/с — 4 секунды видео,
    100 картинок по 2 с     — 200 секунд (слайд-шоу).
Кадры анимированного GIF и страницы PDF идут в видео все по очереди.

Куда попадает результат:
    было:   C:\\Съёмка\\Кадры
    стало:  C:\\Съёмка\\mp4\\Кадры.mp4

Файлы идут по имени «по-человечески»: кадр_2 раньше кадр_10, переименовывать
с нулями не нужно. С подпапками — сначала по папкам, внутри по именам.
При отмене или ошибке недописанное видео удаляется, прежний файл не портится.


АВТОКОНВЕРТЕР — один или несколько файлов, без папок

1. Выберите «Сохранять в формате» и «Качество» — это запомнится.
2. Перетащите файлы мышкой в большую оранжевую зону (или «Выбрать файлы…»,
   или скопируйте файлы в Проводнике и нажмите Ctrl+V).
3. Всё сконвертируется само, без кнопки. Результат ложится РЯДОМ с исходным:
     C:\\Фото\\снимок.heic  →  C:\\Фото\\снимок.jpg
4. PDF можно бросать: каждая страница станет отдельным файлом рядом:
     C:\\Фото\\скан.pdf  →  C:\\Фото\\скан_стр01.jpg, скан_стр02.jpg …
5. Переключатель «Переписывать файл?»: включён — готовый файл с тем же именем
   заменяется; выключен — рядом появится снимок (1).jpg, снимок (2).jpg…
   Исходные файлы не затираются никогда: если результат совпал бы с исходным
   файлом (например, jpg → jpg), программа покажет «Вы пытаетесь перезаписать
   исходный файл — выберите другой формат» и ничего не заменит.
«Размер» и «сохранять данные съёмки» — как на вкладке «Пакетная конвертация».
6. Переключатель «окно поверх остальных» держит окно программы над другими —
   удобно, когда таскаете файлы из Проводника (только Windows).
7. Папку бросать не нужно: для папок есть вкладка «Пакетная конвертация».
8. Если бросить файлы на ярлык «TransFormator — Автоконвертер» на рабочем
   столе или выбрать его в «Отправить», программа запустится, сконвертирует
   файлы в сохранённый формат и закроется. При запуске ярлыком окно не
   показывается; если конвертация не удалась, окно откроется с журналом.
   Если TransFormator уже открыт, его окно не поднимается и не закрывается:
   файлы обрабатываются в фоне.
9. На Windows на вкладке «Автоконвертер» есть переключатель «ярлык на рабочем
   столе и в «Отправить»». Включили — программа создаёт ярлык и пункт меню;
   выключили — убирает их. Если ярлыки уже есть, переключатель включён.

Одна программа — одно окно: второй запуск не открывает вторую копию,
а поднимает уже открытую.

ОБЩЕЕ ДЛЯ ВСЕХ ВКЛАДОК

• «Отмена» останавливает работу; уже сделанные файлы остаются.
• Если папка формата (или видеофайл) уже есть, всё решает переключатель
  «Переписывать файл?»: включён — заменить готовое; выключен — рядом
  появится «(1)», «(2)»… В пакетной новой папке тоже будет «(1)».
• Внизу — журнал: что сделано, что пропущено и почему.
• «Открыть папку» открывает папку с результатом: в Проводнике (Windows)
  или в файловом менеджере (Linux).
• Форматы, папки, к/с и битрейт запоминаются до следующего запуска.
• Тема (светлая / тёмная) — переключатель в правом верхнем углу. Выбор тоже
  запоминается.
• Активная вкладка — оранжевая и крупнее, неактивная — серая.
• Логотип в шапке этой справки показывает три символа по кругу:
  картинка (графический файл) → шестерёнка (конвертация) → кинолента (видео).
  На рабочем столе Windows значок не анимируется — система этого не умеет,
  поэтому «живой» логотип живёт здесь.


ЕСЛИ ЧТО-ТО НЕ ТАК

• «пропущен» в журнале — файл не картинка, битый или защищён паролем.
• «картинка слишком большая» — больше 500 мегапикселей: такие файлы
  не открываются, чтобы программа не съела всю память и не зависла.
• HEIC с iPhone поддерживается: можно и читать (heic, heif), и сохранять в heic.
• Редкие форматы (EXR, DPX, HDR, JPEG-LS…) открываются через ffmpeg, из RAW
  (CR2, NEF, ARW, DNG…) берётся встроенная в снимок JPEG-копия. Если формат
  не открылся, журнал скажет, что это за файл и чего не хватает; кнопка
  «Кодеки…» покажет, что есть, и обновит ffmpeg с официального сайта
  (gyan.dev, с проверкой контрольной суммы). Встроенный ffmpeg остаётся
  запасным: «Вернуть встроенный» отменяет обновление.
• MPG (MPEG-2) лучше всего работает с размерами 720p и FullHD; на 2K и 4K
  некоторые старые плееры могут не открыть файл — тогда берите mp4.
• GIF как видео больше не предлагается: анимацию лучше делать в webm или mp4.
  GIF остался среди форматов картинок (это графический формат).
• Проверка самой программы без окна: TransFormator --selftest
  (в Windows — TransFormator.exe --selftest), отчёт converter_selftest.txt
  появится в папке временных файлов.


ЧТО НОВОГО В 2.3.2

• В «Пакетной конвертации» и «Конвертация Картинки в Видео» появился просмотр:
  щёлкните файл — справа покажется картинка, первый кадр GIF/TIFF/WebP или
  первая страница PDF; внизу имя, формат, размер и размеры.
• Галочка выбора перенесена в первую колонку; рядом «Имя», «Тип», «Размер».
• Окно просмотра по высоте равно списку, ширину можно менять мышью
  (по умолчанию 400 px); ширина запоминается отдельно для каждой вкладки.
• Просмотр загружается в фоне; если файл не открылся — «Просмотр недоступен».


ЧТО НОВОГО В 2.3.1

• Автоконвертация с ярлыка на рабочем столе и из меню «Отправить»:
  файлы конвертируются в сохранённый формат; при запуске ярлыком окно
  не показывается, а при ошибке открывается с журналом.
• На вкладке «Автоконвертер» (Windows) — переключатель «ярлык на рабочем
  столе и в «Отправить»»: включение создаёт ярлык и пункт меню, выключение
  убирает их.
• На вкладке «Автоконвертер» — переключатель «Переписывать файл?»: включённый
  заменяет готовый файл, выключенный создаёт рядом «(1)», «(2)»…;
  подпись «имя занято» убрана.
• Исходники защищены: при попытке перезаписать исходный файл программа
  показывает всплывающее сообщение «Вы пытаетесь перезаписать исходный
  файл — выберите другой формат» и не заменяет его; «(1)», «(2)» работает
  также в видео и пакетной конвертации.
• Переключатель «Переписывать файл?» добавлен также в видео и пакетную
  конвертацию; вместо вопросов при совпадении имени он сам выбирает
  «перезаписать» или «(1)».
• Если программа уже открыта, её окно не поднимается и не закрывается:
  файлы обрабатываются в фоне.
• Порядок вкладок: «Автоконвертер» → «Пакетная конвертация» →
  «Конвертация Картинки в Видео».


ЧТО НОВОГО В 2.2

• Программа работает не только в Windows, но и в Linux (Ubuntu 22.04 и новее):
  один файл-программа, ffmpeg внутри. Перетаскивание файлов и вставка из
  буфера (Ctrl+V) работают и там, «открыть папку» — через файловый менеджер.
• Обновление ffmpeg по кнопке — только в Windows (в Linux обновляют саму
  программу). Остальные кодеки, HEIC, PDF и редкие форматы — одинаково.
• В Linux нет переключателя «окно поверх остальных»: Tk там этого не умеет.


ЧТО НОВОГО В 2.1

• Исходные файлы защищены: программа не пишет в папку, где они лежат,
  а «очистка» удаляет только картинки.
• Фото с телефона больше не выходят боком; цвета iPhone (Display P3) и
  CMYK-сканов не блекнут; дата съёмки переносится, GPS — нет.
• Новое: «Размер» (уменьшение), все кадры GIF/TIFF, слайд-шоу в видео,
  сортировка «по-человечески», три языка (справа вверху).
• «Кодеки…»: что есть и чего нет, обновление ffmpeg по кнопке; RAW, EXR и
  другие редкие форматы открываются, а непонятный файл объясняется в журнале.
• Программа стала меньше: лишние библиотеки и второй ffmpeg убраны.
• 2.1.1: в разделе «Авторы» добавлен Илья Белых (Мрак).


АВТОРЫ

Идея, реализация — Алексей Кудря (Alex A. Lex).
Верификация, дополнения - Илья Белых (Мрак)
Программирование — AI DeepSeek (агент lead).
Исправления по аудиту — Claude (Anthropic).

Версия %VERSION% · 16.12.2026
""".replace("%VERSION%", VERSION)



def help_text() -> str:
    """Справка на текущем языке."""
    other = i18n.HELP.get(i18n.LANG)
    return other.replace("%VERSION%", VERSION) if other else HELP_TEXT


def shown(keys) -> list[str]:
    """Значения списка на текущем языке (ключи остаются русскими)."""
    return [T(str(k)) for k in keys]



class CodecsWindow(tk.Toplevel):
    """«Кодеки…»: что есть и чего нет; обновление ffmpeg — только по кнопке."""

    def __init__(self, app: "App"):
        super().__init__(app)
        self.app = app
        pal = app.pal
        self.title(T("Кодеки — {app}", app=APP_NAME))
        self.geometry("760x560")
        self.minsize(640, 440)
        self.configure(bg=pal["bg"])
        self.transient(app)
        self.q: queue.Queue = queue.Queue()
        self.stop = threading.Event()
        self.worker: threading.Thread | None = None
        previous = app.codecs_worker
        self._previous_worker = previous if previous is not None and previous.is_alive() else None

        top = ttk.Frame(self, style="Bg.TFrame")
        top.pack(fill="x", padx=14, pady=(12, 4))
        ttk.Label(top, text=T("Что умеет эта копия программы"), style="Bg.TLabel",
                  font=(FONT_FAMILY, 11, "bold")).pack(anchor="w")
        if codecs_tf.UPDATER_OK:
            intro = T("В интернет программа выходит только по кнопкам ниже: сайт "
                      "gyan.dev, проверка SHA-256. Встроенный ffmpeg остаётся запасным.")
        else:
            intro = T("Обновление ffmpeg — только в Windows. В Linux используется "
                      "встроенный ffmpeg или ffmpeg из системы (его ставят пакетным "
                      "менеджером). Остальные кодеки — внутри программы.")
        ttk.Label(top, text=intro,
                  style="BgMuted.TLabel", wraplength=720, justify="left").pack(anchor="w")

        body = ttk.Frame(self, style="Bg.TFrame")
        body.pack(fill="both", expand=True, padx=14, pady=6)
        cols = ("state", "ver", "why")
        self.tree = ttk.Treeview(body, columns=cols, show="tree headings", height=16)
        self.tree.heading("#0", text=T("Компонент"))
        self.tree.heading("state", text=T("Есть"))
        self.tree.heading("ver", text=T("Версия"))
        self.tree.heading("why", text=T("Для чего"))
        self.tree.column("#0", width=200)
        self.tree.column("state", width=50, anchor="center")
        self.tree.column("ver", width=170)
        self.tree.column("why", width=280)
        sb = ttk.Scrollbar(body, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        self.tree.tag_configure("no", foreground=pal["err"])

        self.lbl = ttk.Label(self, text="", style="BgMuted.TLabel", wraplength=720,
                             justify="left")
        self.lbl.pack(fill="x", padx=14)
        self.bar = ttk.Progressbar(self, mode="determinate", maximum=100)
        self.bar.pack(fill="x", padx=14, pady=(4, 0))

        foot = ttk.Frame(self, style="Bg.TFrame")
        foot.pack(fill="x", padx=14, pady=12)
        self.btn_check = ttk.Button(foot, text=T("Проверить обновление"), command=self.check)
        self.btn_update = ttk.Button(foot, text=T("Обновить ffmpeg"), command=self.update_ff)
        self.btn_back = ttk.Button(foot, text=T("Вернуть встроенный"), command=self.back)
        self.btn_cancel = ttk.Button(foot, text=T("Отмена"), command=self.stop.set,
                                     state="disabled")
        if codecs_tf.UPDATER_OK:                       # кнопки обновления — только Windows
            self.btn_check.pack(side="left")
            self.btn_update.pack(side="left", padx=(8, 0))
            self.btn_back.pack(side="left", padx=(8, 0))
            self.btn_cancel.pack(side="left", padx=(8, 0))
        ttk.Button(foot, text=T("Закрыть"), command=self.close).pack(side="right")
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.fill()
        self._poll_job = self.after(150, self._poll)

    def fill(self) -> None:
        import codecs_tf
        self.tree.delete(*self.tree.get_children())
        for name, ok, ver, why in codecs_tf.inventory():
            self.tree.insert("", "end", text=name, values=("✓" if ok else "✗", ver, why),
                             tags=() if ok else ("no",))
        busy = self.worker is not None and self.worker.is_alive()
        has = codecs_tf.active_ffmpeg() or codecs_tf.has_leftovers()
        self.btn_back.configure(state="normal" if has and not busy else "disabled")

    def _run(self, label: str, job) -> None:
        if self.worker is not None:
            return
        worker = self.app.codecs_worker
        if worker is not None and worker.is_alive():
            self.lbl.configure(text=T("Не получилось: {why}", why=T(
                "с кодеками уже идёт другая операция — дождитесь её конца")))
            return
        self.stop.clear()
        self.lbl.configure(text=label)
        self.bar.configure(value=0)
        for b in (self.btn_check, self.btn_update, self.btn_back):
            b.configure(state="disabled")
        self.btn_cancel.configure(state="normal")

        def body():
            try:
                self.q.put(("done", job()))
            except Exception as exc:                    # noqa: BLE001
                self.q.put(("fail", core._short_error(exc)))

        self.worker = threading.Thread(target=body, daemon=True)
        self.app.codecs_worker = self.worker           # переживает закрытие окна
        self.worker.start()

    def check(self) -> None:
        import codecs_tf

        def job():
            remote = codecs_tf.latest_version()
            local = codecs_tf.probe(core.find_ffmpeg())["version"]
            if codecs_tf.is_newer(remote, local):
                return T("Есть новее: ffmpeg {remote} (сейчас {local}). Нажмите «Обновить ffmpeg».",
                         remote=remote, local=codecs_tf.short_version(local) or "—")
            return T("Обновлять не нужно: ffmpeg {local} — последний выпуск ({remote}).",
                     local=codecs_tf.short_version(local), remote=remote)

        self._run(T("Спрашиваю gyan.dev, какой выпуск последний…"), job)

    def update_ff(self) -> None:
        import codecs_tf

        def progress(got, total):
            self.q.put(("progress", (got, total)))

        def job():
            path = codecs_tf.update_ffmpeg(progress=progress, stop=self.stop)
            ver = codecs_tf.short_version(codecs_tf.probe(path)["version"])
            return T("Готово: включён ffmpeg {ver}. Встроенный остаётся запасным.", ver=ver)

        self._run(T("Скачиваю ffmpeg с gyan.dev (около 100 МБ)…"), job)

    def back(self) -> None:
        import codecs_tf
        try:
            state = codecs_tf.use_bundled()
        except codecs_tf.Busy as exc:
            self.lbl.configure(text=T("Не получилось: {why}", why=str(exc)))
            return
        if state == "clean":
            self.lbl.configure(text=T("Скачанный ffmpeg удалён, работает встроенный."))
        elif state == "pending":
            self.lbl.configure(text=T("Работает встроенный ffmpeg; часть скачанных файлов занята "
                                      "и будет удалена при следующем нажатии."))
        elif codecs_tf.active_ffmpeg():
            self.lbl.configure(text=T("Скачанный ffmpeg занят и остаётся включённым. Закройте "
                                      "программы, которые его используют, и нажмите ещё раз."))
        else:
            self.lbl.configure(text=T("Не удалось удалить active.json. Работает встроенный ffmpeg."))
        self.fill()

    def _poll(self) -> None:
        try:
            while True:
                kind, val = self.q.get_nowait()
                if kind == "progress":
                    got, total = val
                    if total:
                        self.bar.configure(value=got * 100 / total)
                    self.lbl.configure(text=T("Скачано {got} из {total}",
                                              got=core.human_size(got),
                                              total=core.human_size(total) if total else "?"))
                    continue
                self.worker = None
                self.btn_cancel.configure(state="disabled")
                for b in (self.btn_check, self.btn_update):
                    b.configure(state="normal")
                self.bar.configure(value=100 if kind == "done" else 0)
                self.lbl.configure(text=val if kind == "done" else T("Не получилось: {why}", why=val))
                self.fill()
        except queue.Empty:
            pass
        if self.winfo_exists():
            if self._previous_worker is not None and not self._previous_worker.is_alive():
                self._previous_worker = None
                self.fill()
            self._poll_job = self.after(150, self._poll)

    def close(self) -> None:
        self.after_cancel(self._poll_job)
        self.stop.set()
        self.app.codecs_win = None
        self.destroy()


class HelpWindow(tk.Toplevel):
    """Справка: живой логотип (шестерёнка → кинолента) и описание работы."""

    _frames_cache: list | None = None

    def __init__(self, app: "App"):
        super().__init__(app)
        self.app = app
        pal = app.pal
        self.title(T("Справка — {app}", app=APP_NAME))
        self.geometry("820x680")
        self.minsize(620, 480)
        self.configure(bg=pal["bg"])
        self.transient(app)
        self._anim_job = None
        self._idx = 0

        head = tk.Frame(self, bg=pal["card"])
        head.pack(fill="x")
        self.canvas = tk.Canvas(head, width=150, height=110, bg=pal["card"],
                                highlightthickness=0)
        self.canvas.pack(side="left", padx=(14, 10), pady=10)
        self._qr_images: list[ImageTk.PhotoImage] = []
        self._qr_labels: list[tk.Label] = []
        self._build_donate(head)
        titles = tk.Frame(head, bg=pal["card"])
        titles.pack(side="left", fill="x", expand=True)
        self.lbl_title = tk.Label(titles, text=APP_NAME, bg=pal["card"],
                                  fg=pal["text"], font=(FONT_FAMILY, 18, "bold"),
                                  anchor="w")
        self.lbl_title.pack(fill="x", pady=(16, 0))
        self.lbl_sub = tk.Label(titles, text=T("картинка → шестерёнка → кинолента: конвертация и видео"),
                                bg=pal["card"], fg=pal["muted"],
                                font=(FONT_FAMILY, 9), anchor="w")
        self.lbl_sub.pack(fill="x")

        body = tk.Frame(self, bg=pal["bg"])
        body.pack(fill="both", expand=True, padx=14, pady=12)
        self.text = tk.Text(body, wrap="word", relief="flat", bd=0, bg=pal["log_bg"],
                            fg=pal["text"], font=(FONT_FAMILY, 10), padx=14, pady=12,
                            spacing1=2, spacing3=2, insertbackground=pal["text"])
        sb = ttk.Scrollbar(body, orient="vertical", command=self.text.yview)
        self.text.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.text.pack(side="left", fill="both", expand=True)
        self.text.insert("1.0", help_text())
        self.text.tag_configure("h", font=(FONT_FAMILY, 10, "bold"),
                                foreground=pal["accent"], spacing1=10, spacing3=2)
        self.text.tag_configure("k", font=(FONT_MONO, 9), background=pal["card2"])
        for header in i18n.HELP_HEADERS.get(i18n.LANG, i18n.HELP_HEADERS["ru"]):
            pos = self.text.search(header, "1.0", stopindex="end", nocase=False)
            if pos:
                self.text.tag_add("h", pos, f"{pos} lineend")
        self.text.configure(state="disabled")

        foot = tk.Frame(self, bg=pal["bg"])
        foot.pack(fill="x", padx=14, pady=(0, 12))
        ttk.Button(foot, text=T("Открыть README.txt"), command=self.open_readme).pack(side="left")
        ttk.Button(foot, text=T("Закрыть"), command=self.close).pack(side="right")

        self._start_anim()
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.bind("<Escape>", lambda _e: self.close())

    # --- шапка: QR-коды справа ----------------------------------------------
    def _build_donate(self, parent: tk.Frame) -> None:
        base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
        pal = self.app.pal
        suffix = "_orange" if getattr(self.app, "theme", "dark") == "light" else ""
        box = tk.Frame(parent, bg=pal["card"])
        box.pack(side="right", padx=(6, 16), pady=(8, 8))
        for label, filename in (
                ("Boosty", f"qr_boosty{suffix}.png"),
                (T("Сбер"), f"qr_sber{suffix}.png")):
            path = base / filename
            if not path.exists():
                continue
            try:
                im = Image.open(path).convert("RGBA")
                im.thumbnail((80, 80), Image.LANCZOS)
                photo = ImageTk.PhotoImage(im)
            except Exception:                          # noqa: BLE001
                continue
            self._qr_images.append(photo)
            block = tk.Frame(box, bg=pal["card"])
            block.pack(side="left", padx=(0, 12))
            lbl = tk.Label(block, text=label, bg=pal["card"], fg=pal["accent"],
                           font=(FONT_FAMILY, 9, "bold"))
            lbl.pack()
            self._qr_labels.append(lbl)
            tk.Label(block, image=photo, bg=pal["card"], bd=0).pack(pady=(2, 0))

    # --- анимация ------------------------------------------------------------
    def _photos(self) -> list:
        if HelpWindow._frames_cache:
            return HelpWindow._frames_cache
        import logo
        from PIL import ImageTk
        photos = []
        for im in logo.morph_frames(28, 140):
            photos.append(ImageTk.PhotoImage(im))
        HelpWindow._frames_cache = photos
        return photos

    def _start_anim(self) -> None:
        try:
            self._photos_list = self._photos()
        except Exception:                              # noqa: BLE001
            self._photos_list = []
        self._tick()

    def _tick(self) -> None:
        if not self.winfo_exists():
            return
        if self._photos_list:
            self._idx = (self._idx + 1) % len(self._photos_list)
            try:
                self.canvas.delete("all")
                self.canvas.create_image(75, 55, image=self._photos_list[self._idx])
            except tk.TclError:
                return
        try:
            self._anim_job = self.after(70, self._tick)
        except tk.TclError:
            pass

    # --- прочее --------------------------------------------------------------
    def open_readme(self) -> None:
        base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
        readme = Path(sys.executable).parent / "README.txt"
        if not readme.exists():
            readme = base / "README.txt"
        if readme.exists():
            try:
                open_path(readme)
            except OSError as exc:
                messagebox.showerror(APP_NAME, T("не удалось открыть папку: {exc}", exc=exc))
        else:
            messagebox.showinfo(APP_NAME, T("Файл README.txt не найден рядом с программой."))

    def close(self) -> None:
        if self._anim_job:
            try:
                self.after_cancel(self._anim_job)
            except tk.TclError:
                pass
        self.app.help_win = None
        self.destroy()


# ------------------------------------------------------------------- окно ---

class AutoTab(ttk.Frame):
    """«Автоконвертер»: бросил файл — он сконвертирован рядом с исходным."""

    HINT = ("Перетащите сюда файлы\n\n"
            "картинки любых форматов и PDF (страницы сохранятся рядом)\n"
            "можно несколько сразу")

    def __init__(self, master, app: "App"):
        super().__init__(master, style="Bg.TFrame")
        self.app = app
        self.queue: queue.Queue = queue.Queue()
        self.pending: list[Path] = []
        self._guard = core._LiveGuard()
        self.busy = False
        self.last_dir: Path | None = None
        self._flush_job = None
        self._batch_errors = 0
        self._source_warned = False
        self._build()
        self.apply_theme()
        self._sync_quality()
        self.after(120, self._poll)

    # --- вид -----------------------------------------------------------------
    def _build(self) -> None:
        pad = {"padx": 14}
        pal = self.app.pal

        opts = ttk.Frame(self, style="Card.TFrame")
        opts.pack(fill="x", **pad, pady=(12, 0))
        row = ttk.Frame(opts, style="Card.TFrame")
        row.pack(fill="x", padx=14, pady=(12, 6))

        ttk.Label(row, text=T("Сохранять в формате:"), style="Card.TLabel",
                  font=(FONT_FAMILY, 10, "bold")).pack(side="left")
        self.var_fmt = tk.StringVar(value="jpg")
        self.cmb_fmt = ttk.Combobox(row, textvariable=self.var_fmt, width=8,
                                    state="readonly", values=core.TARGET_FORMATS)
        self.cmb_fmt.pack(side="left", padx=(8, 18))
        self.cmb_fmt.bind("<<ComboboxSelected>>", lambda _e: self._sync_quality())

        self.lbl_q = ttk.Label(row, text=T("Качество:"), style="Card.TLabel")
        self.lbl_q.pack(side="left")
        self.var_q = tk.IntVar(value=90)
        self.scale_q = ttk.Scale(row, from_=50, to=100, variable=self.var_q,
                                 length=140, command=self._on_quality)
        self.scale_q.pack(side="left", padx=(6, 4))
        self.lbl_q_val = ttk.Label(row, text="90", style="Card.TLabel", width=3)
        self.lbl_q_val.pack(side="left")

        ttk.Label(row, text=T("Размер:"), style="Card.TLabel",
                  font=(FONT_FAMILY, 10, "bold")).pack(side="left", padx=(18, 0))
        self.var_size = tk.StringVar(value=T(list(core.SIZE_CHOICES)[0]))
        self.cmb_size = ttk.Combobox(row, textvariable=self.var_size, width=16,
                                     state="readonly", values=shown(core.SIZE_CHOICES))
        self.cmb_size.pack(side="left", padx=(8, 0))

        row2 = ttk.Frame(opts, style="Card.TFrame")
        row2.pack(fill="x", padx=14, pady=(0, 12))
        self.var_over = tk.BooleanVar(value=False)
        self.tgl_over = Toggle(row2, T("Переписывать файл?"), self.var_over,
                               bg=pal["card"], fg=pal["text"],
                               font=(FONT_FAMILY, 9))
        self.tgl_over.pack(side="left")
        self.var_top = tk.BooleanVar(value=False)
        self.tgl_top = Toggle(row2, T("окно поверх остальных"), self.var_top,
                              command=self._on_top, bg=pal["card"],
                              fg=pal["text"], font=(FONT_FAMILY, 9))
        if os.name == "nt":                            # в Linux Tk не умеет «поверх всех»
            self.tgl_top.pack(side="left", padx=18)
        self.var_meta = tk.BooleanVar(value=True)
        self.tgl_meta = Toggle(row2, T(META_TEXT), self.var_meta, bg=pal["card"],
                               fg=pal["text"], font=(FONT_FAMILY, 9))
        self.tgl_meta.pack(side="left")
        self.var_shortcuts = tk.BooleanVar(value=False)
        if os.name == "nt":
            row3 = ttk.Frame(opts, style="Card.TFrame")
            row3.pack(fill="x", padx=14, pady=(0, 12))
            self.tgl_shortcuts = Toggle(
                row3, T("ярлык на рабочем столе и в «Отправить»"),
                self.var_shortcuts, command=self._on_shortcuts,
                bg=pal["card"], fg=pal["text"], font=(FONT_FAMILY, 9))
            self.tgl_shortcuts.pack(side="left")

        self.zone = tk.Frame(self, bg=pal["card2"], highlightthickness=2,
                             highlightbackground=pal["accent"])
        self.zone.pack(fill="both", expand=True, **pad, pady=(12, 0))
        self.lbl_zone = tk.Label(self.zone, text=T(self.HINT), bg=pal["card2"],
                                 fg=pal["text"], font=(FONT_FAMILY, 11),
                                 justify="center")
        self.lbl_zone.pack(expand=True, fill="both")

        if DND_OK:
            for widget in (self.zone, self.lbl_zone):
                widget.drop_target_register(DND_FILES)
                widget.dnd_bind("<<Drop>>", self._on_drop)
        else:
            self.lbl_zone.configure(
                text=T(self.HINT) + T("\n\n(перетаскивание недоступно — кнопки ниже)"))

        actions = ttk.Frame(self, style="Bg.TFrame")
        actions.pack(fill="x", **pad, pady=(12, 0))
        self.btn_choose = ttk.Button(actions, text=T("Выбрать файлы…"), command=self.choose)
        self.btn_choose.pack(side="left")
        self.btn_paste = ttk.Button(actions, text=T("Из буфера (Ctrl+V)"), command=self.paste)
        self.btn_paste.pack(side="left", padx=8)
        self.btn_open = ttk.Button(actions, text=T("Открыть папку"),
                                   command=self.open_out, state="disabled")
        self.btn_open.pack(side="left")
        self.lbl_status = ttk.Label(actions, text="", style="BgMuted.TLabel")
        self.lbl_status.pack(side="right")

        logbox = ttk.Frame(self, style="Card.TFrame")
        logbox.pack(fill="both", expand=False, **pad, pady=(12, 14))
        body = ttk.Frame(logbox, style="Card.TFrame")
        body.pack(fill="both", expand=True, padx=10, pady=10)
        self.log = tk.Text(body, height=6, wrap="word", relief="flat", bd=0,
                           bg=pal["log_bg"], fg=pal["text"],
                           font=(FONT_MONO, 9), padx=10, pady=8, state="disabled")
        lsb = ttk.Scrollbar(body, orient="vertical", command=self.log.yview)
        self.log.configure(yscrollcommand=lsb.set)
        lsb.pack(side="right", fill="y")
        self.log.pack(side="left", fill="both", expand=True)
        self._retag_log()
        self.write_log(T("Журнал пуст. Перетащите файлы в зону выше или нажмите «Выбрать файлы…»."), "dim")
        self.app.bind("<Control-v>", self._on_ctrl_v, add="+")

    # --- параметры -----------------------------------------------------------
    def _on_quality(self, _value=None) -> None:
        try:
            self.var_q.set(int(round(float(self.scale_q.get()))))
        except (tk.TclError, ValueError):
            return
        self.lbl_q_val.configure(text=str(self.var_q.get()))

    def _sync_quality(self) -> None:
        on = self.var_fmt.get() in core.QUALITY_FORMATS
        st = "normal" if on else "disabled"
        self.scale_q.configure(state=st)
        self.lbl_q.configure(state=st)

    def _on_top(self) -> None:
        try:
            self.app.attributes("-topmost", bool(self.var_top.get()))
        except tk.TclError:
            pass
        self.app.autosave()

    def _on_shortcuts(self) -> None:
        enabled = bool(self.var_shortcuts.get())
        if not self.app.set_auto_shortcuts(enabled):
            self.var_shortcuts.set(not enabled)
            self.tgl_shortcuts.refresh()
            return
        self.app.autosave()

    def _retag_log(self) -> None:
        pal = self.app.pal
        self.log.tag_configure("ok", foreground=pal["accent"],
                               font=(FONT_FAMILY, 10, "bold"))
        self.log.tag_configure("err", foreground=pal["err"])
        self.log.tag_configure("dim", foreground=pal["muted"])
        self.log.tag_configure("head", foreground=pal["text"])

    def apply_theme(self) -> None:
        pal = self.app.pal
        self.zone.configure(bg=pal["card2"], highlightbackground=pal["accent"])
        self.lbl_zone.configure(bg=pal["card2"], fg=pal["text"])
        self.tgl_over.configure(bg=pal["card"], fg=pal["text"])
        self.tgl_top.configure(bg=pal["card"], fg=pal["text"])
        self.tgl_meta.configure(bg=pal["card"], fg=pal["text"])
        self.log.configure(bg=pal["log_bg"], fg=pal["text"],
                           insertbackground=pal["text"])
        self._retag_log()

    def write_log(self, text: str, tag: str = "head") -> None:
        self.log.configure(state="normal")
        self.log.insert("end", text + "\n", tag)
        self.log.see("end")
        self.log.configure(state="disabled")

    def _zone_default(self) -> None:
        text = T(self.HINT) if DND_OK else T(self.HINT) + T("\n\n(кнопки ниже)")
        self.lbl_zone.configure(text=text)

    # --- приём файлов --------------------------------------------------------
    def _on_drop(self, event) -> None:
        try:
            raw = self.app.tk.splitlist(event.data)
        except Exception:                              # noqa: BLE001
            raw = [event.data]
        self.add_paths(raw)

    def _on_ctrl_v(self, _event=None) -> None:
        try:
            if self.app.nb.index(self.app.nb.select()) != self.app.nb.index(self):
                return
        except tk.TclError:
            return
        self.paste()

    def add_paths(self, paths, wait: bool = False) -> None:
        files: list[Path] = []
        folders: list[Path] = []
        busy = self.winfo_toplevel().job_running(exclude=self)
        with self._guard.lock:
            for item in paths:
                text = str(item).strip().strip("{}")
                if not text:
                    continue
                p = Path(text)
                if p.is_dir():
                    folders.append(p)
                elif p.is_file():
                    files.append(p)
        if folders:
            self.write_log(T("Папку не бросаем — для папок вкладка «Пакетная конвертация»: {names}",
                             names=", ".join(f.name for f in folders[:3])), "dim")
        if not files:
            return
        if busy and not wait:
            self.write_log(T("Сейчас идёт другая работа — бросьте файлы после её окончания."), "err")
            return
        with self._guard.lock:
            self._guard.keys.update(core._key(p) for p in files)
        self.pending.extend(files)
        if self._flush_job is not None:
            try:
                self.after_cancel(self._flush_job)
            except tk.TclError:
                pass
        self._flush_job = self.after(350, self._flush)
        self.lbl_zone.configure(text=T("принято файлов: {n}\nконвертирую…", n=len(files)))

    def choose(self) -> None:
        try:
            start = str(self.last_dir or Path.home())
        except Exception:                              # noqa: BLE001
            start = ""
        names = filedialog.askopenfilenames(
            title=T("Выберите файлы для конвертации"),
            initialdir=start or None,
            filetypes=[(T("Картинки и PDF"),
                        " ".join("*" + e for e in sorted(core.SOURCE_EXTS - {".svg"}))),
                       (T("Все файлы"), "*.*")])
        if names:
            self.add_paths(list(names))

    def paste(self) -> None:
        files = clipboard_files(self)
        if not files:
            self.write_log(T("В буфере нет файлов. Скопируйте их в Проводнике (Ctrl+C)."), "dim")
            return
        self.add_paths(files)

    def open_out(self) -> None:
        if self.last_dir and Path(self.last_dir).is_dir():
            try:
                open_path(self.last_dir)
            except OSError as exc:
                self.write_log(T("не удалось открыть папку: {exc}", exc=exc), "err")

    # --- работа --------------------------------------------------------------
    def _flush(self) -> None:
        self._flush_job = None
        if not self.pending:
            return
        if self.busy or self.winfo_toplevel().job_running(exclude=self):
            self._flush_job = self.after(300, self._flush)
            return
        batch = list(dict.fromkeys(self.pending))      # без повторов, порядок тот же
        self.pending.clear()
        self.busy = True
        self._batch_errors = 0
        self._source_warned = False
        with self._guard.lock:
            self._guard.keys.update(core._key(p) for p in batch)
        self.lbl_status.configure(text=f"0 / {len(batch)}")
        opts = {"target": self.var_fmt.get(),
                "quality": int(self.var_q.get()),
                "overwrite": bool(self.var_over.get()),
                "keep_meta": bool(self.var_meta.get()),
                "max_side": core.SIZE_CHOICES.get(key_of(self.var_size.get(), core.SIZE_CHOICES))}
        threading.Thread(target=self._work, args=(batch, opts), daemon=True).start()

    def _work(self, batch: list[Path], opts: dict) -> None:
        total = len(batch)
        for idx, path in enumerate(batch, 1):
            try:
                # другие файлы пачки — тоже исходники: их не затираем даже с «перезаписывать»
                made = core.convert_one(path, opts["target"],
                                        quality=opts["quality"],
                                        overwrite=opts["overwrite"],
                                        keep_meta=opts["keep_meta"],
                                        max_side=opts["max_side"],
                                        protect=self._guard, brackets=True,
                                        forbid_source_overwrite=True)
                self.queue.put(("ok", idx, total, path, made))
            except Exception as exc:                   # noqa: BLE001
                self.queue.put(("err", idx, total, path, core._short_error(exc)))
        self.queue.put(("done",))

    def _poll(self) -> None:
        try:
            while True:
                msg = self.queue.get_nowait()
                kind = msg[0]
                if kind == "ok":
                    _, idx, total, path, made = msg
                    self.last_dir = made[0].parent if made else path.parent
                    names = ", ".join(p.name for p in made[:3])
                    if len(made) > 3:
                        names += f" (+{len(made) - 3})"
                    try:
                        size = core.human_size(sum(p.stat().st_size for p in made))
                    except OSError:
                        size = "?"
                    self.write_log(T("Готово: {src} → {names} ({size})", src=path.name, names=names,
                                     size=size), "ok")
                    self.lbl_status.configure(text=f"{idx} / {total}")
                    self.btn_open.configure(state="normal")
                elif kind == "err":
                    _, idx, total, path, why = msg
                    self._batch_errors += 1
                    self.write_log(T("ОШИБКА {name}: {why}", name=path.name, why=why), "err")
                    if (why == T("Вы пытаетесь перезаписать исходный файл — выберите другой формат")
                            and not self._source_warned):
                        self._source_warned = True
                        messagebox.showwarning(APP_NAME, why)
                    self.lbl_status.configure(text=f"{idx} / {total}")
                elif kind == "done":
                    self.busy = False
                    if not self.pending:
                        self._guard = core._LiveGuard()
                        self._zone_default()
                        self.app._auto_tab_finished(self._batch_errors == 0)
        except queue.Empty:
            pass
        except tk.TclError:
            return
        try:
            self.after(120, self._poll)
        except tk.TclError:
            pass


class App(_TkBase):
    def __init__(self, background: bool = False):
        super().__init__()
        self._background = bool(background)
        if self._background:
            self.withdraw()                             # запуск ярлыком — без окна
        self.settings = load_settings()
        # язык: сохранённый, иначе — язык Windows (ru / tr / остальное — en)
        i18n.set_lang(self.settings.get("lang") or i18n.system_lang())
        self.restart = False                           # True — пересоздать окно (смена языка)
        self._auto_close = False                       # запущено ярлыком — закрыться после работы
        self._auto_request_active = False              # файлы пришли от второй копии
        self._instance_started = time.time()
        self.theme = "dark" if self.settings.get("theme") == "dark" else "light"
        self.help_win: HelpWindow | None = None
        self.codecs_win: CodecsWindow | None = None
        self.codecs_worker: threading.Thread | None = None
        self._save_job = None
        self.tips: list = []                     # всплывающие подсказки
        self.merge_mode = self.settings.get("merge_mode", "ask")  # ask/overwrite/new
        self.merge_clear = bool(self.settings.get("merge_clear", False))
        # последние пути: списки «Недавние» и папка, где открывать «Обзор»
        self.recent = {
            "img": list(self.settings.get("recent_img") or []),
            "vid": list(self.settings.get("recent_vid") or []),
        }
        self.last_dir = {
            "img": self.settings.get("last_dir_img") or "",
            "vid": self.settings.get("last_dir_vid") or "",
        }
        self.title(T(APP_TITLE))
        self.configure(bg=self.pal["bg"])
        # Окно не должно вылезать за край экрана: на 1366×768 и в маленьком
        # виртуальном экране кнопки внизу иначе оказываются за границей.
        win_w = min(1060, max(760, self.winfo_screenwidth() - 40))
        win_h = min(830, max(600, self.winfo_screenheight() - 90))
        self.geometry(f"{win_w}x{win_h}")
        self.minsize(min(940, win_w - 20), min(720, win_h - 20))
        self._icon()
        self._style()

        head = ttk.Frame(self, style="Bg.TFrame")
        head.pack(fill="x", padx=18, pady=(16, 4))
        row1 = ttk.Frame(head, style="Bg.TFrame")
        row1.pack(fill="x")
        self.lbl_name = ttk.Label(row1, text=APP_NAME, style="Title.TLabel")
        self.lbl_name.pack(side="left")

        ttk.Label(row1, text=f"v{VERSION}", style="BgMuted.TLabel").pack(side="right")
        self.btn_help = ttk.Button(row1, text=T("Справка"), command=self.open_help)
        self.btn_help.pack(side="right", padx=(0, 10))
        self.btn_codecs = ttk.Button(row1, text=T("Кодеки…"), command=self.open_codecs)
        self.btn_codecs.pack(side="right", padx=(0, 8))
        self.var_dark = tk.BooleanVar(value=self.theme == "dark")
        self.tgl_theme = Toggle(row1, T("Тёмная тема"), self.var_dark,
                                command=self._on_theme, bg=self.pal["bg"],
                                fg=self.pal["text"], font=(FONT_FAMILY, 9))
        self.tgl_theme.pack(side="right", padx=(0, 12))
        names = list(i18n.LANGS.values())
        self.var_lang = tk.StringVar(value=i18n.LANGS[i18n.LANG])
        self.cmb_lang = ttk.Combobox(row1, textvariable=self.var_lang, width=9,
                                     state="readonly", values=names)
        self.cmb_lang.pack(side="right", padx=(0, 14))
        self.cmb_lang.bind("<<ComboboxSelected>>", self._on_lang)
        self.lbl_lang = ttk.Label(row1, text=T("Язык:"), style="BgMuted.TLabel")
        self.lbl_lang.pack(side="right", padx=(0, 6))

        # подзаголовок — отдельной строкой во всю ширину, чтобы ничего не наезжало
        self.lbl_tag = ttk.Label(head, text=T("конвертация картинок из почти любого графического формата в другой графический формат или видео"),
                                 style="BgMuted.TLabel")
        self.lbl_tag.pack(anchor="w", pady=(2, 0))

        self.nb = ttk.Notebook(self)
        self.nb.pack(fill="both", expand=True, padx=18, pady=(10, 0))
        self.tab_img = ImagesTab(self.nb, self)
        self.tab_vid = VideoTab(self.nb, self)
        self.auto_tab = AutoTab(self.nb, self)
        self.nb.add(self.auto_tab, text="   " + T("Автоконвертер") + "   ")
        self.nb.add(self.tab_img, text="   " + T("Пакетная конвертация") + "   ")
        self.nb.add(self.tab_vid, text="   " + T("Конвертация Картинки в Видео") + "   ")
        self._make_tips()

        foot = ttk.Frame(self, style="Bg.TFrame")
        foot.pack(fill="x", padx=18, pady=(0, 12))
        ttk.Label(foot, text=T("Результат кладётся в папку с названием формата рядом с исходной"),
                  style="BgMuted.TLabel").pack(side="left")

        self._restore()
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.after(350, self._poll_auto_requests)

    # --- всплывающие подсказки ----------------------------------------------
    def tip(self, widget, text: str) -> None:
        """Повесить подсказку на виджет (ошибки не роняют программу)."""
        try:
            self.tips.append(ToolTip(widget, text, self))
        except tk.TclError:
            pass

    def _make_tips(self) -> None:
        """Подсказки ко всем органам управления."""
        self.tip(self.tgl_theme, T("Светлая или тёмная тема. Выбор запоминается"))
        self.tip(self.btn_codecs, T("Какие форматы и кодеки есть; обновить ffmpeg с официального сайта (только по кнопке)"))
        self.tip(self.cmb_lang, T("Язык интерфейса. Окно перестроится сразу, выбор запоминается"))
        self.tip(self.btn_help, T("Подробная справка: что делает каждая вкладка, ограничения и что делать при ошибках"))

        for key, tab in (("img", self.tab_img), ("vid", self.tab_vid)):
            panel = tab.files
            self.tip(panel.ent, T("Путь к папке с исходными файлами. Можно вписать вручную и нажать «Обновить»"))
            self.tip(panel.btn_browse, T("Выбрать папку. Откроется там, где выбирали в прошлый раз"))
            self.tip(panel.btn_reload, T("Перечитать папку заново"))
            self.tip(panel.cmb_recent, T("Последние 12 папок — выберите, чтобы сразу переключиться"))
            if hasattr(panel, "tgl_rec"):
                self.tip(panel.tgl_rec, T("Добавить файлы из подпапок"))
            self.tip(panel.tree, T("Список файлов. Клик по ☑ слева включает или исключает файл"))
            self.tip(panel.btn_all, T("Отметить все найденные файлы"))
            self.tip(panel.btn_none, T("Снять все галочки"))
            self.tip(panel.lbl_count, T("Сколько файлов найдено и сколько выбрано"))
            self.tip(tab.btn_go, T("Начать конвертацию выбранных файлов"))
            self.tip(tab.btn_stop, T("Остановить работу. Уже сделанные файлы останутся"))
            self.tip(tab.btn_open, T("Открыть папку с результатом в Проводнике"))
            self.tip(tab.lbl_last, T("Куда сохраняли в прошлый раз. Нажмите, чтобы открыть папку"))
            self.tip(tab.progress, T("Сколько файлов уже готово"))
            self.tip(tab.log, T("Журнал: что сделано, что пропущено и почему"))

        self.tip(self.tab_img.cmb_fmt, T("Формат сохранения — 22 варианта, от jpg до heic и eps"))
        self.tip(self.tab_img.scale_q, T("Качество: 100 — лучше и больше файл, 50 — мельче. Влияет не на все форматы"))
        size_tip = T("Уменьшить картинки: длинная сторона не больше выбранного. Маленькие картинки не увеличиваются")
        meta_tip = T("Перенести дату съёмки, камеру и прочие данные снимка. Координаты GPS вырезаются всегда. Поворот и цвета сохраняются в любом случае")
        self.tip(self.tab_img.cmb_size, size_tip)
        self.tip(self.tab_img.tgl_meta, meta_tip)
        over_tip = T("Включить — заменять существующие файлы; выключить — рядом появится «(1)», «(2)»…")
        self.tip(self.tab_img.tgl_over, over_tip)
        self.tip(self.tab_vid.tgl_over, over_tip)
        self.tip(self.tab_vid.cmb_hold, T("Сколько держится каждая картинка: «1 кадр» — как раньше (покадровая анимация), 2 с — слайд-шоу"))

        self.tip(self.tab_vid.cmb_fmt, T("Формат видео: mp4 играет везде, mkv — то же в другом контейнере, webm — для браузера, mpg — для старых плееров"))
        self.tip(self.tab_vid.cmb_res, T("Размер кадра. «Как есть» — по первой картинке"))
        self.tip(self.tab_vid.cmb_fps, T("Сколько картинок в секунду: 25 — обычное видео, 60 — плавно, 10 — медленно"))
        self.tip(self.tab_vid.cmb_bitrate, T("Качество и размер файла. «Авто» — программа подбирает сама"))
        self.tip(self.tab_vid.cmb_fit, T("Как картинка встаёт в кадр: с полями, с обрезкой краёв или растянуть"))

        auto = self.auto_tab
        self.tip(auto.cmb_fmt, T("В какой формат конвертировать брошенные файлы"))
        self.tip(auto.scale_q, T("Качество для форматов со сжатием: jpg, webp, avif, heic, jp2, tiff"))
        self.tip(auto.tgl_over,
                 T("Включить — заменять существующий файл; выключить — рядом появится «(1)», «(2)»…"))
        self.tip(auto.tgl_top, T("Держать окно поверх остальных — удобно, когда таскаете файлы из Проводника"))
        self.tip(auto.cmb_size, size_tip)
        self.tip(auto.tgl_meta, meta_tip)
        if hasattr(auto, "tgl_shortcuts"):
            self.tip(auto.tgl_shortcuts,
                     T("Включить — создать ярлык и пункт «Отправить», выключить — убрать"))
        self.tip(auto.zone, T("Перетащите картинки или PDF. Результат появится рядом с исходным файлом"))
        self.tip(auto.btn_choose, T("Выбрать файлы в диалоге — если перетаскивать неудобно"))
        self.tip(auto.btn_paste, T("Вставить файлы, скопированные в Проводнике (Ctrl+C, затем Ctrl+V)"))
        self.tip(auto.btn_open, T("Открыть папку с последним результатом"))
        self.tip(auto.log, T("История: что сконвертировано и что не получилось"))

    # --- значок --------------------------------------------------------------
    def _icon(self) -> None:
        base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
        if os.name != "nt":
            # В Linux iconbitmap(.ico) не работает — значок задаётся картинкой PNG
            for p in (base / "icon.png", Path(__file__).resolve().parent / "icon.png"):
                try:
                    if p.is_file():
                        self._icon_img = tk.PhotoImage(file=str(p))
                        self.iconphoto(True, self._icon_img)
                        return
                except Exception:                      # noqa: BLE001
                    continue
            return
        for p in (base / "icon.ico", Path(sys.executable).parent / "icon.ico"):
            try:
                if p.is_file():
                    self.iconbitmap(str(p))
                    return
            except Exception:                          # noqa: BLE001
                continue

    # --- палитра -------------------------------------------------------------
    @property
    def pal(self) -> dict:
        return THEMES[self.theme]

    def _on_lang(self, _event=None) -> None:
        chosen = self.var_lang.get()
        code = next((c for c, n in i18n.LANGS.items() if n == chosen), i18n.LANG)
        self.change_lang(code)

    def job_running(self, exclude=None) -> bool:
        """Идёт ли в окне работа (кроме вкладки exclude). В окне — одна работа за раз."""
        if any(t._busy() for t in (self.tab_img, self.tab_vid) if t is not exclude):
            return True
        return self.auto_tab is not exclude and bool(self.auto_tab.busy or self.auto_tab.pending)

    def change_lang(self, code: str) -> None:
        """Сменить язык: сохранить всё и пересоздать окно (main() откроет его снова)."""
        if code == i18n.LANG or code not in i18n.LANGS:
            return
        codecs_busy = self.codecs_worker is not None and self.codecs_worker.is_alive()
        if self.job_running() or codecs_busy:
            messagebox.showinfo(APP_NAME, T("Язык сменится после окончания работы."))
            self.var_lang.set(i18n.LANGS[i18n.LANG])
            return
        settings = self._collect()
        settings["lang"] = code
        if not save_settings(settings):
            self.var_lang.set(i18n.LANGS[i18n.LANG])
            messagebox.showerror(APP_NAME, T("Не удалось сохранить настройки."))
            return
        self.restart = True
        self._on_close()

    def _on_theme(self) -> None:
        self.set_theme("dark" if self.var_dark.get() else "light")

    def set_theme(self, name: str) -> None:
        if name not in THEMES:
            return
        self.theme = name
        self.var_dark.set(name == "dark")
        self.configure(bg=self.pal["bg"])
        self._style()
        self.tgl_theme.configure(bg=self.pal["bg"], fg=self.pal["text"])
        self.tgl_theme.refresh()
        self.tab_img.apply_theme()
        self.tab_vid.apply_theme()
        self.auto_tab.apply_theme()
        self.autosave()                                # тему тоже запоминаем сразу

    def _style(self) -> None:
        pal = self.pal
        st = ttk.Style(self)
        try:
            st.theme_use("clam")
        except tk.TclError:
            pass
        st.configure(".", font=(FONT_FAMILY, 10))
        st.configure("Bg.TFrame", background=pal["bg"])
        st.configure("Card.TFrame", background=pal["card"], relief="flat")
        st.configure("Card.TLabel", background=pal["card"], foreground=pal["text"])
        st.configure("CardMuted.TLabel", background=pal["card"], foreground=pal["muted"])
        st.configure("Card.TCheckbutton", background=pal["card"], foreground=pal["text"])
        st.configure("Bg.TCheckbutton", background=pal["bg"], foreground=pal["text"])
        st.configure("BgMuted.TLabel", background=pal["bg"], foreground=pal["muted"])
        st.configure("Bg.TLabel", background=pal["bg"], foreground=pal["text"])
        st.configure("Title.TLabel", background=pal["bg"], foreground=pal["text"],
                     font=(FONT_FAMILY, 16, "bold"))
        st.configure("TNotebook", background=pal["bg"], borderwidth=0, tabmargins=(0, 6, 0, 0))
        # Активная вкладка — оранжевая, крупнее и с белым текстом;
        # неактивная — серая, мельче, текст тёмно-серый. Одинаково в обеих темах.
        st.configure("TNotebook.Tab", font=(FONT_FAMILY, 9), padding=(14, 6),
                     background=pal["tab_off"], foreground=pal["tab_fg"], borderwidth=0)
        st.map("TNotebook.Tab",
               background=[("selected", TAB_ON_BG), ("active", TAB_ON_HOVER),
                           ("!selected", pal["tab_off"])],
               foreground=[("selected", TAB_ON_FG), ("!selected", pal["tab_fg"])],
               font=[("selected", (FONT_FAMILY, 11, "bold")),
                     ("!selected", (FONT_FAMILY, 9))],
               padding=[("selected", (22, 12)), ("!selected", (14, 5))],
               relief=[("selected", "flat"), ("!selected", "flat")],
               expand=[("selected", (0, 0, 0, 3)), ("!selected", (0, 0, 0, 0))])
        st.configure("Treeview", background=pal["tree_bg"], fieldbackground=pal["tree_bg"],
                     foreground=pal["text"], rowheight=24, font=(FONT_FAMILY, 9),
                     bordercolor=pal["border"])
        st.configure("Treeview.Heading", font=(FONT_FAMILY, 9, "bold"),
                     background=pal["tree_head"], foreground=pal["text"],
                     bordercolor=pal["border"])
        st.map("Treeview", background=[("selected", pal["sel"])],
               foreground=[("selected", pal["text"])])
        st.map("Treeview.Heading", background=[("active", pal["sel"])])
        st.configure("TButton", padding=(10, 5), background=pal["card"],
                     foreground=pal["text"], bordercolor=pal["border"])
        st.map("TButton", background=[("active", pal["sel"])],
               foreground=[("disabled", pal["muted"])])
        st.configure("TCheckbutton", background=pal["card"], foreground=pal["text"])
        st.map("TCheckbutton", background=[("active", pal["card"])])
        st.configure("TEntry", fieldbackground=pal["card2"], foreground=pal["text"],
                     bordercolor=pal["border"], insertcolor=pal["text"])
        st.configure("TCombobox", fieldbackground=pal["card2"], foreground=pal["text"],
                     background=pal["card"], bordercolor=pal["border"],
                     arrowcolor=pal["text"])
        st.map("TCombobox", fieldbackground=[("readonly", pal["card2"])],
               foreground=[("readonly", pal["text"])])
        st.configure("TSpinbox", fieldbackground=pal["card2"], foreground=pal["text"],
                     background=pal["card"], bordercolor=pal["border"],
                     arrowcolor=pal["text"])
        st.configure("TScrollbar", background=pal["tree_head"], troughcolor=pal["bg"],
                     bordercolor=pal["bg"], arrowcolor=pal["text"])
        st.map("TScrollbar", background=[("active", pal["sel"])])
        st.configure("Horizontal.TProgressbar", background=pal["accent"],
                     troughcolor=pal["trough"], bordercolor=pal["trough"],
                     lightcolor=pal["accent"], darkcolor=pal["accent"])
        st.configure("TScale", background=pal["accent"], troughcolor=pal["trough"],
                     sliderlength=18)
        st.configure("Vertical.TScrollbar", background=pal["tree_head"],
                     troughcolor=pal["card2"], arrowcolor=pal["text"])

    # --- справка -------------------------------------------------------------
    def ask_overwrite(self, title: str, text: str, detail: str, new_text: str,
                      allow_clear: bool = False) -> str | None:
        """Спросить про существующие файлы.

        Возвращает «overwrite», «overwrite_clear» (перезаписать с очисткой),
        «new» или None (отмена).
        """
        if self.merge_mode in ("overwrite", "new"):
            if self.merge_mode == "overwrite" and allow_clear and self.merge_clear:
                return "overwrite_clear"
            return self.merge_mode
        pal = self.pal
        top = tk.Toplevel(self)
        top.title(title)
        top.configure(bg=pal["card"])
        top.transient(self)
        top.resizable(False, False)
        top.grab_set()
        result: dict[str, str | None] = {"v": None}

        ttk.Label(top, text=text, style="Card.TLabel",
                  font=(FONT_FAMILY, 11, "bold")).pack(anchor="w", padx=20, pady=(18, 6))
        ttk.Label(top, text=detail, style="CardMuted.TLabel",
                  wraplength=520).pack(anchor="w", padx=20)

        remember = tk.BooleanVar(value=False)
        clear_it = tk.BooleanVar(value=False)

        def pick(kind: str) -> None:
            if kind == "overwrite" and clear_it.get():
                kind = "overwrite_clear"
            result["v"] = kind
            if remember.get():
                # «запомнить» хранит только базовый выбор; очистку — тоже, если отметили
                self.merge_mode = "overwrite" if kind.startswith("overwrite") else kind
                self.merge_clear = bool(clear_it.get())
                self.autosave()
            top.destroy()

        row = ttk.Frame(top, style="Card.TFrame")
        row.pack(fill="x", padx=20, pady=(16, 8))
        btn_over = tk.Button(row, text=T("Перезаписать"), command=lambda: pick("overwrite"),
                             font=(FONT_FAMILY, 10, "bold"), bg=pal["accent"], fg="white",
                             activebackground=pal["accent_dark"], activeforeground="white",
                             relief="flat", bd=0, padx=14, pady=6, cursor="hand2")
        btn_over.pack(side="left")
        btn_new = ttk.Button(row, text=new_text, command=lambda: pick("new"))
        btn_new.pack(side="left", padx=8)
        ttk.Button(row, text=T("Отмена"), command=top.destroy).pack(side="left")

        if allow_clear:
            tk.Checkbutton(top, text=T("очистить папку перед записью (старые картинки удалятся, другие файлы останутся)"),
                           variable=clear_it, bg=pal["card"], fg=pal["text"],
                           activebackground=pal["card"], activeforeground=pal["text"],
                           selectcolor=pal["card2"], font=(FONT_FAMILY, 9),
                           highlightthickness=0, bd=0).pack(anchor="w", padx=20, pady=(2, 2))

        tk.Checkbutton(top, text=T("запомнить выбор и больше не спрашивать"),
                       variable=remember, bg=pal["card"], fg=pal["muted"],
                       activebackground=pal["card"], activeforeground=pal["text"],
                       selectcolor=pal["card2"], font=(FONT_FAMILY, 9),
                       highlightthickness=0, bd=0).pack(anchor="w", padx=20, pady=(0, 16))

        top.bind("<Escape>", lambda e: top.destroy())
        btn_new.focus_set()
        top.update_idletasks()
        x = self.winfo_rootx() + (self.winfo_width() - top.winfo_width()) // 2
        y = self.winfo_rooty() + (self.winfo_height() - top.winfo_height()) // 3
        top.geometry(f"+{max(0, x)}+{max(0, y)}")
        top.wait_window()
        return result["v"]

    def open_help(self) -> None:
        if self.help_win is not None and self.help_win.winfo_exists():
            self.help_win.lift()
            self.help_win.focus_force()
            return
        self.help_win = HelpWindow(self)

    def open_codecs(self) -> None:
        if self.codecs_win is not None and self.codecs_win.winfo_exists():
            self.codecs_win.lift()
            return
        self.codecs_win = CodecsWindow(self)

    # --- настройки -----------------------------------------------------------
    def autosave(self) -> None:
        """Сохранить настройки в ближайшие 0.7 с (папки, форматы, тема, результат)."""
        if self._save_job is not None:
            try:
                self.after_cancel(self._save_job)
            except tk.TclError:
                pass
        try:
            self._save_job = self.after(700, self._save_now)
        except tk.TclError:
            self._save_now()

    def _save_now(self) -> None:
        self._save_job = None
        try:
            save_settings(self._collect())
        except tk.TclError:
            pass

    # --- последние пути -------------------------------------------------------
    def last_dir_of(self, key: str) -> str:
        """Папка, в которой надо открыть «Обзор»."""
        return self.last_dir.get(key, "")

    def remember_dir(self, key: str, folder: str) -> None:
        """Запомнить папку, выбранную в «Обзоре»."""
        if not folder:
            return
        self.last_dir[key] = str(Path(folder))
        self.autosave()

    def remember_recent(self, key: str, folder: str) -> None:
        """Добавить папку в список «Недавние» (без повторов, не больше 12)."""
        if not folder:
            return
        path = str(Path(folder))
        items = [p for p in self.recent.get(key, []) if str(p).lower() != path.lower()]
        items.insert(0, path)
        self.recent[key] = items[:12]
        self.last_dir[key] = path
        self.refresh_recent()
        self.autosave()

    def refresh_recent(self) -> None:
        """Показать списки «Недавние» в обеих вкладках."""
        for key, tab in (("img", self.tab_img), ("vid", self.tab_vid)):
            try:
                values = self.recent.get(key, [])
                tab.files.cmb_recent.configure(values=values)
                # в поле показываем текущую папку, если она в списке
                folder = tab.files.folder
                shown = next((v for v in values
                              if str(v).lower() == str(folder).lower()), "")
                tab.files.cmb_recent.set(shown)
            except (AttributeError, tk.TclError):
                pass

    def _restore(self) -> None:
        s = self.settings
        if s.get("merge_mode") in ("overwrite", "new"):
            self.merge_mode = s["merge_mode"]
            self.merge_clear = bool(s.get("merge_clear", False))
        for key, panel in (("rec_img", self.tab_img.files),
                           ("rec_vid", self.tab_vid.files)):
            if s.get(key):
                panel.var_rec.set(True)
                panel.tgl_rec.refresh()
        if s.get("folder_img"):
            self.tab_img.files.set_folder(s["folder_img"])
        if s.get("folder_vid"):
            self.tab_vid.files.set_folder(s["folder_vid"])
        if s.get("fmt_img") in core.TARGET_FORMATS:
            self.tab_img.var_fmt.set(s["fmt_img"])
        self.tab_img.var_q.set(int(s.get("quality", 90)))
        self.tab_img.lbl_q_val.configure(text=str(self.tab_img.var_q.get()))
        if s.get("fmt_vid") in core.VIDEO_FORMATS:
            self.tab_vid.var_fmt.set(s["fmt_vid"])
        if s.get("res") in core.RESOLUTIONS:
            self.tab_vid.var_res.set(T(s["res"]))
        if s.get("fit") in core.FIT_MODES:
            self.tab_vid.var_fit.set(T(s["fit"]))
        self.tab_vid.var_fps.set(str(s.get("fps", core.DEFAULT_FPS)))
        self.tab_vid.var_bitrate.set(T(str(s.get("bitrate", core.DEFAULT_BITRATE))))
        if s.get("hold") in core.HOLD_CHOICES:
            self.tab_vid.var_hold.set(T(s["hold"]))
        if s.get("size_img") in core.SIZE_CHOICES:
            self.tab_img.var_size.set(T(s["size_img"]))
        self.tab_img.var_meta.set(bool(s.get("meta_img", True)))
        self.tab_img.tgl_meta.refresh()
        self.tab_img.var_over.set(bool(s.get("img_over", False)))
        self.tab_img.tgl_over.refresh()
        self.tab_vid.var_over.set(bool(s.get("vid_over", False)))
        self.tab_vid.tgl_over.refresh()
        self.tab_img._sync_quality()
        self.refresh_recent()
        # «Автоконвертер»
        if s.get("auto_fmt") in core.TARGET_FORMATS:
            self.auto_tab.var_fmt.set(s["auto_fmt"])
        self.auto_tab.var_q.set(int(s.get("auto_quality", self.tab_img.var_q.get())))
        self.auto_tab.lbl_q_val.configure(text=str(self.auto_tab.var_q.get()))
        self.auto_tab.var_over.set(bool(s.get("auto_over", False)))
        self.auto_tab.tgl_over.refresh()
        self.auto_tab.var_top.set(bool(s.get("topmost", False)))
        self.auto_tab.tgl_top.refresh()
        if s.get("auto_size") in core.SIZE_CHOICES:
            self.auto_tab.var_size.set(T(s["auto_size"]))
        self.auto_tab.var_meta.set(bool(s.get("auto_meta", True)))
        self.auto_tab.tgl_meta.refresh()
        if self.auto_tab.var_top.get():
            try:
                self.attributes("-topmost", True)
            except tk.TclError:
                pass
        self.auto_tab._sync_quality()
        self.auto_tab.var_shortcuts.set(shortcuts_present())
        if hasattr(self.auto_tab, "tgl_shortcuts"):
            self.auto_tab.tgl_shortcuts.refresh()
        # где в прошлый раз лежал результат — кнопка и подпись работают сразу
        for key, tab in (("last_out_img", self.tab_img),
                         ("last_out_vid", self.tab_vid)):
            path = s.get(key)
            if path and Path(path).is_dir():
                tab.last_out = Path(path)
                tab.btn_open.configure(state="normal")
                tab.lbl_last.configure(text=T("прошлый результат: {path}", path=path))

    def start_auto(self, files: list[Path]) -> None:
        """Запуск ярлыком: вкладка «Автоконвертер», файлы, закрытие после работы."""
        if not files:
            return
        self._auto_close = True
        self.nb.select(self.auto_tab)
        paths = [str(p) for p in files]
        self.after(250, lambda: self.auto_tab.add_paths(paths, wait=True))

    def set_auto_shortcuts(self, enabled: bool) -> bool:
        """Включить/выключить ярлык на рабочем столе и пункт «Отправить»."""
        if os.name != "nt":
            return False
        if enabled:
            if getattr(sys, "frozen", False):
                exe = Path(sys.executable)
            else:
                exe = Path(__file__).with_name("TransFormator.exe")
            if not exe.is_file():
                messagebox.showwarning(
                    APP_NAME, T("Ярлыки можно создать только из собранной программы."))
                return False
            ok = create_auto_shortcuts(exe, desktop_dir(), sendto_dir())
            ok = ok and shortcuts_present()
        else:
            ok = remove_auto_shortcuts()
        if not ok:
            messagebox.showwarning(APP_NAME, T("Не удалось изменить ярлыки."))
        return ok

    def _auto_tab_finished(self, ok: bool = True) -> None:
        """Автоконвертер закончил пачку — закрыть окно, если его открыл ярлык."""
        request = self._auto_request_active
        self._auto_request_active = False
        if not ok:
            self._auto_close = False                 # ошибка — оставить окно с журналом
            if self._background or request:
                self._background = False
                try:
                    self.deiconify()
                    self.lift()
                    self.focus_force()
                except tk.TclError:
                    pass
            return
        if not self._auto_close:
            return
        if self.job_running(exclude=self.auto_tab):
            return
        self._auto_close = False
        self.after(250, self._on_close)

    def _poll_auto_requests(self) -> None:
        """Забрать файлы, которые вторая копия оставила для открытого окна."""
        try:
            received: list[Path] = []
            if AUTO_REQUESTS_DIR.is_dir():
                requests = sorted(AUTO_REQUESTS_DIR.glob("*.json"),
                                  key=lambda p: p.stat().st_mtime)
                for request in requests:
                    try:
                        # старые запросы (например, после падения) не трогаем
                        if request.stat().st_mtime < self._instance_started - 10:
                            continue
                        data = json.loads(request.read_text(encoding="utf-8"))
                        for item in data.get("files", []):
                            path = Path(item)
                            if path.is_file():
                                received.append(path)
                        request.unlink(missing_ok=True)
                    except (OSError, ValueError):
                        continue
            if received:
                self._auto_request_active = True
                self.auto_tab.add_paths(received, wait=True)
        except (OSError, tk.TclError):
            pass
        try:
            self.after(300, self._poll_auto_requests)
        except tk.TclError:
            pass

    def _collect(self) -> dict:
        return {
            "folder_img": self.tab_img.files.folder,
            "folder_vid": self.tab_vid.files.folder,
            "preview_img": self.tab_img.files.preview_width,
            "preview_vid": self.tab_vid.files.preview_width,
            "last_out_img": str(self.tab_img.last_out or ""),
            "last_out_vid": str(self.tab_vid.last_out or ""),
            "recent_img": self.recent.get("img", []),
            "recent_vid": self.recent.get("vid", []),
            "last_dir_img": self.last_dir.get("img", ""),
            "last_dir_vid": self.last_dir.get("vid", ""),
            "rec_img": bool(self.tab_img.files.var_rec.get()),
            "rec_vid": bool(self.tab_vid.files.var_rec.get()),
            "fmt_img": self.tab_img.var_fmt.get(),
            "quality": int(self.tab_img.var_q.get()),
            "fmt_vid": self.tab_vid.var_fmt.get(),
            "res": key_of(self.tab_vid.var_res.get(), core.RESOLUTIONS),
            "fit": key_of(self.tab_vid.var_fit.get(), core.FIT_MODES),
            "fps": self.tab_vid.var_fps.get(),
            "bitrate": key_of(self.tab_vid.var_bitrate.get(), [str(b) for b in core.BITRATES]),
            "merge_mode": self.merge_mode,
            "merge_clear": self.merge_clear,
            "auto_fmt": self.auto_tab.var_fmt.get(),
            "auto_quality": int(self.auto_tab.var_q.get()),
            "auto_over": bool(self.auto_tab.var_over.get()),
            "topmost": bool(self.auto_tab.var_top.get()),
            "img_over": bool(self.tab_img.var_over.get()),
            "vid_over": bool(self.tab_vid.var_over.get()),
            "hold": key_of(self.tab_vid.var_hold.get(), core.HOLD_CHOICES),
            "size_img": key_of(self.tab_img.var_size.get(), core.SIZE_CHOICES),
            "meta_img": bool(self.tab_img.var_meta.get()),
            "auto_size": key_of(self.auto_tab.var_size.get(), core.SIZE_CHOICES),
            "auto_meta": bool(self.auto_tab.var_meta.get()),
            "theme": self.theme,
            "lang": i18n.LANG,
        }

    def _on_close(self) -> None:
        try:
            self.last_tab = self.nb.index(self.nb.select())
        except tk.TclError:
            self.last_tab = 0
        HelpWindow._frames_cache = None                # картинки привязаны к этому окну
        ToolTip._open = None
        for tab in (self.tab_img, self.tab_vid):
            tab.stop_event.set()
        if self._save_job is not None:
            try:
                self.after_cancel(self._save_job)
            except tk.TclError:
                pass
            self._save_job = None
        if not self.restart:
            save_settings(self._collect())
        for job in self.tk.splitlist(self.tk.call("after", "info")):
            self.tk.call("after", "cancel", job)
        self.destroy()


# ---------------------------------------------------------------- самотест ---

def _selftest() -> int:
    """Скрытая проверка собранного .exe: картинки, PDF, видео. Отчёт — в TEMP."""
    import tempfile

    from PIL import Image

    tmp = Path(tempfile.mkdtemp(prefix="transformator_selftest_"))
    os.environ["LOCALAPPDATA"] = str(tmp / "profile")
    lines = [f"временно: {tmp}"]
    ok = True
    try:
        src = tmp / "src" / "Проба"
        src.mkdir(parents=True)
        for i in range(4):
            Image.new("RGB", (320, 240), (i * 50, 80, 160)).save(src / f"k{i}.png")
        import pymupdf
        doc = pymupdf.open()
        for i in range(2):
            page = doc.new_page()
            page.insert_text((72, 72), f"page {i}", fontsize=20)
        doc.save(str(src / "doc.pdf"))
        doc.close()
        # окно (Tk) в собранном виде: откуда Tcl берёт свою библиотеку.
        # На Linux без экрана (сервер, CI) окно создать нельзя — это не поломка
        # программы, поэтому проверку пропускаем с пометкой, а не валим самотест.
        try:
            r = _TkBase()
            ok = ok and DND_OK
            r.withdraw()
            tcl_lib = str(r.tk.call("info", "library"))
            r.destroy()
            lines.append(f"tk: окно создаётся, библиотека Tcl: {tcl_lib}")
        except Exception as exc:                       # noqa: BLE001
            msg = str(exc)
            no_screen = ("no display name" in msg) or ("couldn't connect to display" in msg)
            if no_screen:
                lines.append("tk: нет экрана — проверка окна пропущена")
            else:
                ok = False
                lines.append("tk: ОШИБКА " + msg)
        # значок и морф логотипа тоже проверяем: без них окно «Справка» пустое
        try:
            import logo
            logo.make_icon(64)
            logo.morph_frames(4, 64)
            lines.append("логотип: значки и кадры морфа строятся")
        except Exception as exc:                       # noqa: BLE001
            ok = False
            lines.append("логотип: ОШИБКА " + str(exc))

        files = core.list_sources(src)
        lines.append(f"найдено файлов: {len(files)}")

        r1 = core.convert_images(files, "jpg")
        n1 = len(list(r1.out_dir.iterdir()))
        lines.append(f"jpg: {n1} файлов (ожидалось 4+2=6)")
        ok = ok and n1 == 6

        r2 = core.make_video(files, "mp4", size=(1280, 720), fps=25)
        vid = r2.out_dir / f"{src.name}.mp4"
        exists = vid.exists() and vid.stat().st_size > 2000
        lines.append(f"mp4: {'есть' if exists else 'НЕТ'}, кадров {r2.frames}, "
                     f"размер {human_size(vid.stat().st_size) if exists else 0}")
        ok = ok and exists and r2.frames == 6

        r3 = core.make_video(files, "webm", size=(640, 360), fps=10, bitrate=1000)
        webm = r3.out_dir / f"{src.name}.webm"
        ok3 = webm.exists() and webm.stat().st_size > 1000
        lines.append(f"webm: {'есть' if ok3 else 'НЕТ'}, кадров {r3.frames}")
        ok = ok and ok3

        # HEIC (фото с iPhone): сохранить и обратно прочитать
        heic_src = src / "фото.heic"
        Image.new("RGB", (240, 160), (120, 90, 60)).save(heic_src)
        rh = core.convert_images([heic_src], "jpg")
        ok4 = (rh.out_dir / "фото.jpg").exists()
        lines.append(f"heic: библиотека {'есть' if core.HEIF_OK else 'НЕТ'}, "
                     f"конвертация {'ok' if ok4 else 'НЕТ'}")
        ok = ok and ok4

        solo = src / "одиночка.png"
        Image.new("RGB", (120, 80), (90, 140, 200)).save(solo)
        one = core.convert_one(solo, "jpg")
        ok5 = bool(one) and one[0].parent == src and one[0].name == "одиночка.jpg"
        lines.append(f"одиночная конвертация рядом: {'ok' if ok5 else 'НЕТ'}")
        ok = ok and ok5

        # 2.1: исходная папка с именем формата не трогается
        same = tmp / "src2" / "jpg"
        same.mkdir(parents=True)
        Image.new("RGB", (40, 30)).save(same / "a.jpg")
        before = (same / "a.jpg").read_bytes()
        r6 = core.convert_images([same / "a.jpg"], "jpg", out_dir=same,
                                 overwrite=True, clear=True, source_dir=same)
        ok6 = (same / "a.jpg").read_bytes() == before and r6.out_dir.name == "jpg (1)"
        lines.append(f"защита исходной папки: {'ok' if ok6 else 'НЕТ'}")
        ok = ok and ok6

        # 2.1: слайд-шоу — 2 картинки по 1 с при 10 к/с = 20 кадров
        pngs = [f for f in files if f.suffix.lower() == ".png"][:2]
        r7 = core.make_video(pngs, "mp4", size=(320, 240), fps=10, hold=1,
                             out_path=tmp / "slides.mp4")
        ok7 = r7.frames == 20 and (tmp / "slides.mp4").exists()
        lines.append(f"слайд-шоу: кадров {r7.frames} (ожидалось 20)")
        ok = ok and ok7

        # 2.1: цветовой профиль (ImageCms внутри сборки)
        from PIL import ImageCms
        srgb = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
        Image.new("RGB", (16, 16), (200, 50, 50)).save(src / "icc.png", icc_profile=srgb)
        made = core.convert_one(src / "icc.png", "jpg")
        with Image.open(made[0]) as im_icc:
            ok8 = bool(im_icc.info.get("icc_profile"))
        lines.append(f"цветовой профиль: {'ok' if ok8 else 'НЕТ'}")
        ok = ok and ok8
        lines.append(f"перетаскивание: {'доступно' if DND_OK else 'нет библиотеки'}")
        lines.append(f"ffmpeg: {core.find_ffmpeg()}")
        # кодеки: всё нужное на месте; EXR открывается запасным путём через ffmpeg
        import codecs_tf
        import subprocess
        missing = [name.strip() for name, have, _v, _w in codecs_tf.inventory()
                   if not have and name.strip() not in ("libjxl",)]
        lines.append("кодеки: " + ("всё на месте" if not missing else "НЕТ: " + ", ".join(missing)))
        exr = tmp / "probe.exr"
        subprocess.run([core.find_ffmpeg(), "-hide_banner", "-loglevel", "error", "-f", "lavfi",
                        "-i", "testsrc=size=64x48", "-frames:v", "1", "-update", "1", str(exr)],
                       capture_output=True, timeout=60, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        frame, _n = next(core._open_frames(exr))
        ok9 = frame.size == (64, 48) and frame.info.get("tf_note")
        lines.append(f"EXR через ffmpeg: {'ok' if ok9 else 'НЕТ'}")
        import ssl                                     # нужен для «Обновить ffmpeg» (https)
        import urllib.request                          # noqa: F401
        ctx = ssl.create_default_context()
        ok10 = ctx.verify_mode == ssl.CERT_REQUIRED and ctx.check_hostname
        lines.append(f"https для обновления: {'ok, ' + ssl.OPENSSL_VERSION if ok10 else 'НЕТ'}")
        ok = ok and bool(ok10)
        ok = ok and not missing and bool(ok9)
    except Exception as exc:                           # noqa: BLE001
        ok = False
        lines.append("ОШИБКА: " + str(exc))
        lines.append(traceback.format_exc())

    lines.insert(0, f"РЕЗУЛЬТАТ: {'OK' if ok else 'ПРОВАЛ'}  ({APP_NAME} {VERSION})")
    report = Path(tempfile.gettempdir()) / "converter_selftest.txt"
    try:
        report.write_text("\n".join(lines), encoding="utf-8")
    except Exception:                                  # noqa: BLE001
        pass
    try:
        import shutil
        shutil.rmtree(tmp, ignore_errors=True)
    except Exception:                                  # noqa: BLE001
        pass
    return 0 if ok else 1


def main() -> None:
    if "--selftest" in sys.argv:
        sys.exit(_selftest())
    auto_files = auto_files_from_args(sys.argv)
    if another_copy_running():                        # одна копия программы
        if auto_files:
            send_auto_request(auto_files)             # открытая копия сама обработает
            return                                    # не поднимаем окно — работаем в фоне
        focus_existing_window()
        return
    first, tab = True, None
    while True:                                       # смена языка = новое окно
        app = App(background=bool(auto_files) if first else False)
        if first:
            if "--video" in sys.argv:
                app.nb.select(2)
            if "--auto" in sys.argv:
                app.nb.select(0)
            if "--dark" in sys.argv:
                app.set_theme("dark")
            if "--help" in sys.argv:
                app.after(400, app.open_help)
            if auto_files:
                app.start_auto(auto_files)
        elif tab is not None:
            app.nb.select(tab)
        if os.name != "nt":
            app.after(250, lambda: _watch_instance(app))   # вторая копия просит показаться
        app.mainloop()
        if not app.restart:
            break
        first, tab = False, app.last_tab


if __name__ == "__main__":
    main()
