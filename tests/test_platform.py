# -*- coding: utf-8 -*-
"""Проверки платформенного слоя: Windows и Linux работают одинаково там, где можно,
и честно расходятся там, где нельзя (мьютекс/сокет, Проводник/xdg-open, «поверх всех»).

Файл запускается и в Windows, и в Linux. В Linux нужен экран (xvfb-run).
"""
import os
import subprocess
import sys
import tempfile
import tkinter as tk
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent if (HERE.parent / "app.py").exists() else HERE
sys.path.insert(0, str(ROOT))
os.environ["LOCALAPPDATA"] = tempfile.mkdtemp(prefix="tf_platform_settings_")

import app as ui  # noqa: E402
import codecs_tf  # noqa: E402
import core  # noqa: E402

WINDOWS = os.name == "nt"
fails = 0


def check(cond: bool, msg: str) -> None:
    global fails
    print(("  OK   " if cond else "  FAIL ") + msg)
    if not cond:
        fails += 1


def main() -> int:
    print("1. Имя ffmpeg и поиск рядом с программой")
    check(core.FFMPEG_NAME == ("ffmpeg.exe" if WINDOWS else "ffmpeg"),
          f"FFMPEG_NAME = {core.FFMPEG_NAME}")
    d = Path(tempfile.mkdtemp(prefix="tf_platform_ff_"))
    exe = d / core.FFMPEG_NAME
    exe.write_bytes(b"")
    with patch.object(core, "__file__", str(d / "core.py")):
        got = core.bundled_ffmpeg()
    # Пути сравниваем через resolve: на Windows временная папка может быть
    # записана коротко (C:\Users\RUNNER~1\...) и раскрыться в другое имя.
    same = bool(got) and Path(got).resolve() == exe.resolve()
    check(same, f"bundled_ffmpeg видит ffmpeg рядом с исходниками ({got})")

    print("\n2. Открытие папки системным средством")
    with patch.object(ui.os, "startfile", create=True) as startfile, \
            patch.object(ui.subprocess, "Popen") as popen:
        ui.open_path(d)
        if WINDOWS:
            startfile.assert_called_once_with(str(d))
            check(True, "Windows: os.startfile")
        else:
            popen.assert_called_once()
            check(popen.call_args[0][0][0] == "xdg-open", "Linux: xdg-open")

    print("\n3. Разбор буфера обмена (text/uri-list)")
    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as f:
        f.write(b"x")
        one = f.name
    space = Path(tempfile.mkdtemp(prefix="tf_platform_")) / "a b.png"
    space.write_bytes(b"x")
    from urllib.parse import quote
    text = f"copy\r\nfile://{one}\r\nfile://{quote(str(space))}\r\n/nonexistent/zzz.png\r\n"
    got = ui._parse_uri_list(text)
    check([p.name for p in got] == [Path(one).name, "a b.png"],
          f"пути и file://-ссылки разобраны: {[p.name for p in got]}")
    check(ui._parse_uri_list("") == [] and ui._parse_uri_list("just text") == [],
          "мусор в буфере — пустой список")
    check(ui._tk_bytes_text("0x66 0x69 0x6c 0x65") == "file", "байты Tk раскодированы")

    print("\n4. Настройки: папка по правилам платформы")
    with patch.dict(os.environ, {"LOCALAPPDATA": "", "APPDATA": ""}, clear=False):
        if WINDOWS:
            os.environ.pop("XDG_CONFIG_HOME", None)
            check(ui._base_dir().is_absolute(), "Windows без LOCALAPPDATA — домашняя папка, не падение")
        else:
            with patch.dict(os.environ, {"XDG_CONFIG_HOME": "/tmp/tf-xdg"}, clear=False):
                check(ui._base_dir() == Path("/tmp/tf-xdg"), "Linux: XDG_CONFIG_HOME")
            os.environ.pop("XDG_CONFIG_HOME", None)
            check(ui._base_dir() == Path.home() / ".config", "Linux: ~/.config по умолчанию")

    print("\n5. Одна копия программы")
    check(ui.another_copy_running() is False, "первая копия: имя свободно")
    check(ui.another_copy_running() is True, "вторая копия: имя занято (мьютекс/сокет)")

    print("\n6. Обновление ffmpeg — только Windows")
    check(codecs_tf.UPDATER_OK is WINDOWS, f"UPDATER_OK = {codecs_tf.UPDATER_OK}")
    got = codecs_tf.active_ffmpeg()
    check(got is None or Path(got).is_file(), "active_ffmpeg не падает на любой платформе")
    if not WINDOWS:
        check(got is None, "Linux: скачанных сборок нет — None")

    print("\n7. Окно «Кодеки…» на этой платформе")
    root = ui.App()
    root.withdraw()
    root.open_codecs()
    root.update()
    win = root.codecs_win
    if WINDOWS:
        check(bool(win.btn_update.winfo_manager()), "Windows: кнопки обновления видны")
    else:
        check(not win.btn_update.winfo_manager() and not win.btn_check.winfo_manager(),
              "Linux: кнопок обновления нет")
    rows = win.tree.get_children()
    check(len(rows) >= 15, f"таблица кодеков заполнена ({len(rows)} строк)")
    win.close()
    root._on_close()

    print("\n8. Значок окна")
    root2 = ui.App()
    root2.update()
    check(root2.winfo_exists() == 1, "второе окно создаётся без ошибок значка")
    root2._on_close()

    print("\nИтог:", "ВСЁ ХОРОШО" if fails == 0 else f"ПРОВАЛОВ: {fails}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
