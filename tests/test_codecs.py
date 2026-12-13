# -*- coding: utf-8 -*-
"""Кодеки: таблица, запасное открытие, обновление ffmpeg (сайт подменён локальным сервером)."""
import hashlib
import http.server
import io
import json
import os
import shutil
import socket
import sys
import tempfile
import threading
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
WORK = Path(tempfile.mkdtemp(prefix="tf_codecs_"))
os.environ["LOCALAPPDATA"] = str(WORK / "appdata")          # не трогать настоящий профиль

import core  # noqa: E402
import codecs_tf  # noqa: E402
import i18n  # noqa: E402
from PIL import Image  # noqa: E402

fails = 0


def check(cond: bool, msg: str) -> None:
    global fails
    print(("  OK   " if cond else "  FAIL ") + msg)
    if not cond:
        fails += 1


BUNDLED = core.bundled_ffmpeg()


def serve(files: dict[str, bytes]):
    """Локальный «gyan.dev»: отдаёт заданные файлы по http://127.0.0.1:порт/."""
    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):                                   # noqa: N802
            body = files.get(self.path.lstrip("/"))
            if body is None:
                self.send_response(404)
                self.end_headers()
                return
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}/"


def point_to(base: str) -> None:
    codecs_tf.VERSION_URL = base + "release-version"
    codecs_tf.ZIP_URL = base + "ffmpeg-release-essentials.zip"
    codecs_tf.SHA_URL = codecs_tf.ZIP_URL + ".sha256"


def make_zip(exe: Path, inner="ffmpeg-9.9-essentials_build/bin/ffmpeg.exe") -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as zf:
        zf.write(exe, inner)
        zf.writestr("ffmpeg-9.9-essentials_build/README.txt", "x")
    return buf.getvalue()


def main() -> int:
    i18n.set_lang("ru")
    print("1. Таблица «Кодеки…»")
    rows = codecs_tf.inventory()
    names = {r[0].strip(): r for r in rows}
    for name in ("Pillow", "WebP", "AVIF", "HEIC / HEIF (pillow-heif)", "PDF (PyMuPDF)", "ffmpeg",
                 "libx264", "libvpx-vp9", "mpeg2video", "mpeg4"):
        check(name in names and names[name][1], f"есть: {name} ({names.get(name, ('', '', ''))[2]})")
    check("встроенный" in names["ffmpeg"][2], "ffmpeg помечен как встроенный")
    check(codecs_tf.video_encoder_ok("webm") == (True, "libvpx-vp9"), "кодировщик webm найден")
    old = codecs_tf.probe
    codecs_tf.probe = lambda ff: {"version": "9", "encoders": {"libx264"}, "decoders": set()}
    try:
        check(codecs_tf.video_encoder_ok("webm")[0] is False, "нет libvpx-vp9 → webm недоступен")
        try:
            core.make_video([ROOT / "icon.png"], "webm", out_path=WORK / "v.webm")
            check(False, "make_video без кодировщика должен отказать")
        except RuntimeError as exc:
            check("libvpx-vp9" in str(exc) and "Кодеки" in str(exc), f"понятный отказ: {exc}")
        check(not (WORK / "v.webm").exists(), "пустое видео не создано")
    finally:
        codecs_tf.probe = old

    print("\n2. Запасное открытие незнакомых файлов")
    src = WORK / "src"
    src.mkdir()
    import subprocess
    for ext in ("exr", "dpx", "hdr"):
        subprocess.run([BUNDLED, "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i",
                        "testsrc=size=320x240", "-frames:v", "1", "-update", "1", str(src / f"t_{ext}.{ext}")],
                       check=True)
    small, big = io.BytesIO(), io.BytesIO()
    Image.new("RGB", (160, 120), "blue").save(small, "JPEG")
    Image.new("RGB", (1200, 800), (200, 10, 10)).save(big, "JPEG")
    (src / "raw.cr2").write_bytes(b"II*\x00" + b"\x00" * 64 + small.getvalue() + b"\xff\xd9junk" * 40
                                  + big.getvalue() + b"\x00" * 500)
    (src / "empty.nef").write_bytes(b"II*\x00" + b"\x00" * 400)
    # RAW, который Pillow открыл бы как TIFF-миниатюру 160×120: внутри — копия 1200×800
    tif = io.BytesIO()
    Image.new("RGB", (160, 120), "blue").save(tif, "TIFF")
    (src / "tiffraw.arw").write_bytes(tif.getvalue() + big.getvalue())
    (src / "pic.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg"/>', encoding="utf-8")
    (src / "pic.jxl").write_bytes(b"\xff\x0a" + b"\x00" * 40)
    files = core.list_sources(src)
    check(len(files) == 8, f"незнакомые файлы видны в списке ({[f.name for f in files]})")
    rep = core.convert_images(files, "png", out_dir=WORK / "out")
    made = {p.name for p in (WORK / "out").iterdir()}
    check({"t_exr.png", "t_dpx.png", "t_hdr.png", "raw.png"} <= made, f"EXR/DPX/HDR/RAW сконвертированы ({made})")
    with Image.open(WORK / "out" / "raw.png") as im:
        check(im.size == (1200, 800) and im.getpixel((5, 5))[0] > 150, "из RAW взята крупная копия, не миниатюра")
    with Image.open(WORK / "out" / "tiffraw.png") as im:
        check(im.size == (1200, 800), f"RAW на основе TIFF: взята копия, а не TIFF-миниатюра ({im.size})")
    with Image.open(WORK / "out" / "t_exr.png") as im:
        check(im.size == (320, 240), "EXR открыт ffmpeg в исходном размере")
    errs = dict(rep.errors)
    check("JPEG XL" in errs.get("pic.jxl", "") and "Кодеки" in errs.get("pic.jxl", ""),
          f"JPEG XL: понятное пояснение ({errs.get('pic.jxl')})")
    check("Nikon NEF" in errs.get("empty.nef", ""), f"RAW без копии: пояснение ({errs.get('empty.nef')})")
    check("SVG" in errs.get("pic.svg", ""), f"SVG: пояснение ({errs.get('pic.svg')})")
    check(any("открыто через ffmpeg" in e for e in rep.extra), "в журнале пометка «открыто через ffmpeg»")
    # ПОЛОЖИТЕЛЬНЫЙ контроль: обычный PNG через запасной путь не идёт
    Image.new("RGB", (10, 10)).save(src / "ok.png")
    frame, _n = next(core._open_frames(src / "ok.png"))
    check("tf_note" not in frame.info, "обычная картинка открывается Pillow без пометок")
    # картинка с чужим расширением (PNG внутри .exr) — Pillow откроет сам
    shutil.copy(src / "ok.png", src / "fake.exr")
    frame, _n = next(core._open_frames(src / "fake.exr"))
    check(frame.size == (10, 10), "файл с неверным расширением всё равно открывается")
    # видео из EXR
    rep_v = core.make_video([src / "t_exr.exr", src / "raw.cr2"], "mp4", size=(320, 240),
                            out_path=WORK / "mix.mp4")
    check((WORK / "mix.mp4").stat().st_size > 1000 and rep_v.frames == 2 and not rep_v.errors,
          f"видео из EXR и RAW собрано ({rep_v.summary()})")

    print("\n3. Обновление ffmpeg (локальный сервер вместо gyan.dev)")
    if not codecs_tf.UPDATER_OK:
        print("  ПРОПУЩЕНО: обновление ffmpeg — только Windows")
    else:
        check(codecs_tf.is_newer("9.1", "9.0.2-essentials_build-www.gyan.dev"), "9.1 новее 9.0.2")
        check(not codecs_tf.is_newer("9.0.2", "9.0.2-essentials_build"), "9.0.2 не новее 9.0.2")
        check(not codecs_tf.is_newer("8.1", "9.0"), "8.1 не новее 9.0")
        good_zip = make_zip(Path(BUNDLED))
        sha = hashlib.sha256(good_zip).hexdigest()
        # 3а. https обязателен
        point_to("http://127.0.0.1:1/")
        try:
            codecs_tf.latest_version()
            check(False, "http без s должен отказать")
        except ValueError as exc:
            check("https" in str(exc), "по http не качаем — только https")
        # дальше — сервер по http; проверку https временно выключаем (её проверили выше)
        real_get = codecs_tf._get

        def plain_get(url, timeout=30):
            import urllib.request
            return urllib.request.urlopen(url, timeout=timeout)

        codecs_tf._get = plain_get
        try:
            # 3б. архив подменён → ничего не установлено
            srv, base = serve({"release-version": b"9.9\n", "ffmpeg-release-essentials.zip": good_zip + b"X",
                               "ffmpeg-release-essentials.zip.sha256": sha.encode()})
            point_to(base)
            try:
                codecs_tf.update_ffmpeg()
                check(False, "подменённый архив должен быть отвергнут")
            except RuntimeError as exc:
                check("контрольной суммой" in str(exc), f"подмена поймана: {exc}")
            check(codecs_tf.active_ffmpeg() is None and core.find_ffmpeg() == BUNDLED, "остался встроенный ffmpeg")
            check(not (codecs_tf.store_dir() / "download.zip.part").exists(), "недокачанный архив удалён")
            srv.shutdown()
            # 3в. мусор вместо версии
            srv, base = serve({"release-version": b"<html>", "ffmpeg-release-essentials.zip": good_zip,
                               "ffmpeg-release-essentials.zip.sha256": sha.encode()})
            point_to(base)
            try:
                codecs_tf.update_ffmpeg()
                check(False, "ответ-мусор должен отказать")
            except RuntimeError as exc:
                check("непонятный ответ" in str(exc), "непонятная версия — отказ")
            srv.shutdown()
            # 3г. архив без ffmpeg.exe
            bad = make_zip(ROOT / "icon.png", inner="x/README.txt")
            srv, base = serve({"release-version": b"9.9", "ffmpeg-release-essentials.zip": bad,
                               "ffmpeg-release-essentials.zip.sha256": hashlib.sha256(bad).hexdigest().encode()})
            point_to(base)
            try:
                codecs_tf.update_ffmpeg()
                check(False, "архив без ffmpeg должен отказать")
            except RuntimeError as exc:
                check("bin/ffmpeg.exe" in str(exc), "нет bin/ffmpeg.exe — отказ")
            srv.shutdown()
            # 3д. «ffmpeg», который не работает (подделка) — проверка пробной сборкой
            fake = make_zip(ROOT / "icon.png")
            srv, base = serve({"release-version": b"9.9", "ffmpeg-release-essentials.zip": fake,
                               "ffmpeg-release-essentials.zip.sha256": hashlib.sha256(fake).hexdigest().encode()})
            point_to(base)
            try:
                codecs_tf.update_ffmpeg()
                check(False, "неработающий ffmpeg должен быть отвергнут")
            except Exception as exc:                            # noqa: BLE001
                check("проверку" in str(exc) or isinstance(exc, OSError), f"неработающий ffmpeg отвергнут: {exc}")
            check(codecs_tf.active_ffmpeg() is None, "после отказа включённого скачанного нет")
            check(not any(codecs_tf.store_dir().glob("ffmpeg-*")), "папка отвергнутой версии удалена")
            srv.shutdown()
            # 3е. правильный архив → включается, find_ffmpeg берёт его
            srv, base = serve({"release-version": b"9.9", "ffmpeg-release-essentials.zip": good_zip,
                               "ffmpeg-release-essentials.zip.sha256": (sha + "  ffmpeg-release-essentials.zip\n").encode()})
            point_to(base)
            seen = []
            path = codecs_tf.update_ffmpeg(progress=lambda g, t: seen.append((g, t)))
            check(Path(path).is_file() and codecs_tf.active_ffmpeg() == path, "новый ffmpeg установлен и включён")
            check(core.find_ffmpeg() == path, "программа берёт скачанный ffmpeg")
            check(seen and seen[-1][0] == len(good_zip), "прогресс дошёл до конца")
            meta = json.loads((codecs_tf.store_dir() / "active.json").read_text(encoding="utf-8"))
            check(meta["sha256"] == hashlib.sha256(Path(path).read_bytes()).hexdigest(), "записан SHA-256 exe")
            r = core.make_video([ROOT / "icon.png"], "mp4", out_path=WORK / "new.mp4")
            check((WORK / "new.mp4").stat().st_size > 500, "видео собирается скачанным ffmpeg")
            # 3ж. скачанный exe подменили на диске → не используется
            with open(path, "r+b") as f:
                f.seek(1000)
                f.write(b"EVIL")
            check(codecs_tf.active_ffmpeg() is None and core.find_ffmpeg() == BUNDLED,
                  "подменённый на диске ffmpeg не запускается, работает встроенный")
            # 3з. «Вернуть встроенный»
            codecs_tf.use_bundled()
            check(not (codecs_tf.store_dir() / "active.json").exists()
                  and not any(codecs_tf.store_dir().glob("ffmpeg-*")), "«Вернуть встроенный» убирает скачанный")
            # 3и. отмена загрузки
            ev = threading.Event()
            ev.set()
            try:
                codecs_tf.update_ffmpeg(stop=ev)
                check(False, "отмена должна прервать")
            except InterruptedError:
                check(codecs_tf.active_ffmpeg() is None, "отмена: ничего не установлено")
            srv.shutdown()
        finally:
            codecs_tf._get = real_get

    print("\n4. Окно «Кодеки…» открывается на всех языках")
    import app as ui
    for code in ("ru", "en", "tr"):
        ui.save_settings({"lang": code})
        root = ui.App()
        root.withdraw()
        root.open_codecs()
        root.update()
        win = root.codecs_win
        rows = win.tree.get_children()
        check(len(rows) >= 15, f"{code}: в окне {len(rows)} строк")
        check(str(win.btn_back.cget("state")) == "disabled", f"{code}: «Вернуть встроенный» неактивна без скачанного")
        win.close()
        root._on_close()
    ui.save_settings({"lang": "ru"})

    shutil.rmtree(WORK, ignore_errors=True)
    print("\nИтог:", "ВСЁ ХОРОШО" if fails == 0 else f"ПРОВАЛОВ: {fails}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
