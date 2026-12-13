# -*- coding: utf-8 -*-
"""Находки ревью 2.1 (круг 1): каждая проверка падает, если её исправление убрать."""
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
WORK = Path(tempfile.mkdtemp(prefix="tf_r1_"))
os.environ["LOCALAPPDATA"] = str(WORK / "appdata")          # настоящий профиль не трогаем

import core  # noqa: E402
import codecs_tf  # noqa: E402
import i18n  # noqa: E402
from PIL import Image  # noqa: E402

fails = 0
WINDOWS = os.name == "nt"


class SkipSection(Exception):
    """Проверка возможна только в Windows (обновление ffmpeg) — пропускаем."""


def check(cond, msg: str) -> None:
    global fails
    print(("  OK   " if cond else "  FAIL ") + msg)
    if not cond:
        fails += 1


def section(title: str, fn) -> None:
    print("\n" + title)
    try:
        fn()
    except SkipSection as exc:
        print("  ПРОПУЩЕНО " + str(exc))
    except Exception as exc:                                  # noqa: BLE001
        check(False, f"раздел упал: {exc.__class__.__name__}: {exc}")


def fresh(name: str) -> Path:
    d = WORK / name
    shutil.rmtree(d, ignore_errors=True)
    d.mkdir(parents=True)
    return d


BUNDLED = core.bundled_ffmpeg()


def f1_part_name_is_a_source():
    d = fresh("f1")
    Image.new("RGB", (40, 30), "red").save(d / "photo.png")
    Image.new("RGB", (40, 30), "blue").save(d / "photo.~part.jpg", "JPEG")   # настоящий снимок
    before = {p.name: p.read_bytes() for p in d.iterdir()}
    batch = sorted(d.iterdir())
    for overwrite in (False, True):
        for src in batch:
            core.convert_one(src, "jpg", overwrite=overwrite, protect=batch)
        check(all((d / n).read_bytes() == b for n, b in before.items()),
              f"исходники целы, перезапись={overwrite} (photo.~part.jpg не затёрт)")
    # видео: чужой файл на месте прежнего временного имени
    v = fresh("f1v")
    Image.new("RGB", (32, 24), "green").save(v / "a.png")
    out = v / "film.mp4"
    sentinel = v / "film.~part.mp4"
    sentinel.write_bytes(b"not ours")
    core.make_video([v / "a.png"], "mp4", out_path=out)
    check(sentinel.read_bytes() == b"not ours", "видео: файл с прежним временным именем не тронут")


def f3_clear_preserves_documents():
    src = fresh("f3/Снимки")
    Image.new("RGB", (20, 20), "red").save(src / "new.png")
    out = WORK / "f3" / "jpg"
    out.mkdir()
    import pymupdf
    doc = pymupdf.open()
    doc.new_page()
    doc.new_page()
    doc.save(str(out / "invoice.pdf"))
    doc.close()
    pdf_bytes = (out / "invoice.pdf").read_bytes()
    (out / "notes.jpg").write_text("это текст, а не картинка", encoding="utf-8")
    Image.new("RGB", (20, 20), "blue").save(out / "stale.jpg")
    core.convert_images([src / "new.png"], "jpg", out_dir=out, overwrite=True, clear=True)
    check((out / "invoice.pdf").exists() and (out / "invoice.pdf").read_bytes() == pdf_bytes,
          "PDF в папке результата не удалён очисткой")
    check((out / "notes.jpg").exists(), "текст с расширением .jpg не удалён")
    check(not (out / "stale.jpg").exists(), "старая настоящая картинка удалена (очистка работает)")


def f5_heic_privacy():
    if not core.HEIF_OK:
        check(False, "нет pillow-heif")
        return
    d = fresh("f5")
    ex = Image.Exif()
    ex[0x010F] = "CamMaker"
    ex[0x0132] = "2024:01:01 10:00:00"
    ex[0x8825] = {1: "N", 2: (55.0, 45.0, 0.0)}
    Image.new("RGB", (64, 48), "green").save(d / "src.jpg", exif=ex.tobytes())
    with Image.open(d / "src.jpg") as s:
        check(bool(s.getexif().get_ifd(0x8825)), "в исходнике GPS есть (проверка честная)")
    for keep in (False, True):
        with Image.open(d / "src.jpg") as s:
            s.load()
            core.save_image(s, d / f"out_{keep}.heic", "heic", keep_meta=keep)
        with Image.open(d / f"out_{keep}.heic") as o:
            e = o.getexif()
            gps = bool(e.get_ifd(0x8825)) if 0x8825 in e else False
            check(not gps, f"heic, галочка={keep}: GPS нет")
            check((e.get(0x010F) == "CamMaker") == keep, f"heic, галочка={keep}: камера {'есть' if keep else 'нет'}")


def f8_pdf_pixel_cap():
    import pymupdf
    d = fresh("f8")
    doc = pymupdf.open()
    doc.new_page(width=14400, height=14400)          # 200×200 дюймов
    doc.new_page(width=600, height=14400)            # узкая высокая
    doc.save(str(d / "big.pdf"))
    doc.close()
    old = core.PDF_MAX_PIXELS
    core.PDF_MAX_PIXELS = 1_000_000                  # учебный предел: нужно < 10 dpi
    try:
        sizes = [im.size for im in core._pdf_pages(d / "big.pdf", dpi=200)]
    finally:
        core.PDF_MAX_PIXELS = old
    check(len(sizes) == 2, f"обе страницы отрисованы ({sizes})")
    check(all(w * h <= 1_000_000 for w, h in sizes), f"каждая страница не больше предела ({sizes})")


def f9_fallback_still_images_only():
    d = fresh("f9")
    subprocess.run([BUNDLED, "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i",
                    "testsrc=size=64x48:duration=1", "-pix_fmt", "yuv420p", str(d / "movie.mp4")],
                   check=True)
    shutil.copy(d / "movie.mp4", d / "broken.png")
    (d / "pic.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10">'
                               '<rect width="10" height="10"/></svg>', encoding="utf-8")
    subprocess.run([BUNDLED, "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i",
                    "testsrc=size=64x48", "-frames:v", "1", "-update", "1", str(d / "ok.exr")], check=True)
    rep = core.convert_images([d / "broken.png", d / "pic.svg", d / "ok.exr"], "png", out_dir=d / "out")
    errs = dict(rep.errors)
    check("broken.png" in errs and "распознать" in errs["broken.png"],
          f"видео под именем .png не открывается как картинка ({errs.get('broken.png')})")
    check("SVG" in errs.get("pic.svg", ""), f"SVG — пояснение ({errs.get('pic.svg')})")
    check((d / "out" / "ok.png").exists(), "EXR по-прежнему открывается через ffmpeg")


def f11_redirect_policy():
    try:
        codecs_tf._get("https://127.0.0.1:1/x", timeout=2)
        check(False, "чужой адрес должен быть отвергнут до соединения")
    except ValueError:
        check(True, "чужой https-адрес отвергнут до соединения")
    except Exception as exc:                                  # noqa: BLE001
        check(False, f"чужой адрес: пошло соединение ({exc.__class__.__name__})")
    import urllib.request
    h = codecs_tf._GyanRedirect()
    req = urllib.request.Request("https://www.gyan.dev/ffmpeg/builds/x.zip")
    ok_req = h.redirect_request(req, None, 303, "See Other", {}, "https://www.gyan.dev/ffmpeg/builds/packages/x.zip")
    check(ok_req is not None and ok_req.full_url.startswith("https://www.gyan.dev/"),
          "перенаправление внутри gyan.dev разрешено")
    for bad in ("http://www.gyan.dev/x.zip", "https://evil.example/x.zip"):
        try:
            h.redirect_request(req, None, 302, "Found", {}, bad)
            check(False, f"перенаправление на {bad} должно быть отвергнуто")
        except RuntimeError:
            check(True, f"перенаправление на {bad} отвергнуто")


def f12_manifest_confined():
    store = codecs_tf.store_dir()
    store.mkdir(parents=True, exist_ok=True)
    data = {"path": BUNDLED, "sha256": hashlib.sha256(Path(BUNDLED).read_bytes()).hexdigest()}
    (store / "active.json").write_text(json.dumps(data), encoding="utf-8")
    check(codecs_tf.active_ffmpeg() is None, "путь вне папки кодеков не принимается, даже с верной суммой")
    outside = fresh("f12_outside")
    (outside / "keep.txt").write_text("x", encoding="utf-8")
    data = {"path": str(outside / "ffmpeg.exe"), "sha256": "0" * 64}
    (store / "active.json").write_text(json.dumps(data), encoding="utf-8")
    codecs_tf.use_bundled()
    check((outside / "keep.txt").exists(), "«Вернуть встроенный» не удаляет папку вне хранилища")
    (store / "active.json").unlink(missing_ok=True)


def f13_frozen_uses_only_embedded():
    meipass = fresh("f13_mei")
    saved = (getattr(sys, "frozen", None), getattr(sys, "_MEIPASS", None))
    sys.frozen, sys._MEIPASS = True, str(meipass)
    try:
        got = core.bundled_ffmpeg()
        check(got is None, f"в сборке без встроенного ffmpeg чужой не берётся ({got})")
        shutil.copy(BUNDLED, meipass / core.FFMPEG_NAME)
        check(core.bundled_ffmpeg() == str(meipass / core.FFMPEG_NAME), "встроенный берётся из сборки")
    finally:
        if saved[0] is None:
            del sys.frozen
        else:
            sys.frozen = saved[0]
        if saved[1] is None:
            del sys._MEIPASS
        else:
            sys._MEIPASS = saved[1]


def f15_every_encoder_smoked():
    real = core._ffmpeg_cmd

    def broken_webm(ff, fmt, size, fps, out, bitrate=None):
        cmd = real(ff, fmt, size, fps, out, bitrate)
        if fmt == "webm":
            cmd = cmd[:-1] + ["-no_such_option", "1", cmd[-1]]
        return cmd

    core._ffmpeg_cmd = broken_webm
    try:
        codecs_tf._smoke(BUNDLED)
        check(False, "ffmpeg, который не пишет webm, должен быть отвергнут")
    except RuntimeError as exc:
        check("webm" in str(exc), f"отвергнут с указанием webm ({exc})")
    finally:
        core._ffmpeg_cmd = real


def _zip(entries: dict) -> Path:
    p = WORK / f"z{len(list(WORK.glob('z*.zip')))}.zip"
    with zipfile.ZipFile(p, "w", zipfile.ZIP_STORED) as zf:
        for name, src in entries.items():
            zf.write(src, name)
    return p


def f16_zip_contract():
    if not WINDOWS:
        raise SkipSection("обновление ffmpeg — только Windows")
    z = _zip({"bin/ffmpeg.exe": BUNDLED})
    try:
        path = codecs_tf.install_ffmpeg(z, "9.9", hashlib.sha256(z.read_bytes()).hexdigest())
        check(Path(path).is_file(), "архив с bin/ffmpeg.exe в корне принимается")
    except Exception as exc:                                  # noqa: BLE001
        check(False, f"корневой bin/ffmpeg.exe: {exc}")
    codecs_tf.use_bundled()
    z = _zip({"x/bin/ffmpeg.exe": BUNDLED})
    old = codecs_tf.MAX_DOWNLOAD
    codecs_tf.MAX_DOWNLOAD = 1000
    try:
        codecs_tf.install_ffmpeg(z, "9.9", hashlib.sha256(z.read_bytes()).hexdigest())
        check(False, "распакованный файл больше предела должен быть отвергнут")
    except RuntimeError:
        check(codecs_tf.active_ffmpeg() is None, "слишком большой файл в архиве отвергнут")
    finally:
        codecs_tf.MAX_DOWNLOAD = old
        codecs_tf.use_bundled()
    # пустая контрольная сумма — понятный отказ, не IndexError
    import http.server
    import threading

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):                                     # noqa: N802
            body = b"9.9" if self.path.endswith("release-version") else b""
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}/"
    saved = (codecs_tf._get, codecs_tf.VERSION_URL, codecs_tf.SHA_URL, codecs_tf.ZIP_URL)
    import urllib.request
    codecs_tf._get = lambda url, timeout=30: urllib.request.urlopen(url, timeout=timeout)
    codecs_tf.VERSION_URL, codecs_tf.SHA_URL, codecs_tf.ZIP_URL = (base + "release-version", base + "s.sha256",
                                                                     base + "z.zip")
    try:
        codecs_tf.update_ffmpeg()
        check(False, "пустая контрольная сумма должна дать отказ")
    except RuntimeError as exc:
        check("SHA-256" in str(exc), f"пустая сумма — понятный отказ ({exc})")
    except Exception as exc:                                  # noqa: BLE001
        check(False, f"пустая сумма — непонятная ошибка {exc.__class__.__name__}")
    finally:
        codecs_tf._get, codecs_tf.VERSION_URL, codecs_tf.SHA_URL, codecs_tf.ZIP_URL = saved
        srv.shutdown()


def f17_language_switch():
    import app as ui
    ui.save_settings({"lang": "en"})
    root = ui.App()
    root.withdraw()
    root.auto_tab.pending.append(WORK / "dropped.png")        # бросили файл, ещё не принят
    from unittest.mock import patch
    with patch.object(ui.messagebox, "showinfo") as notice:
        root.change_lang("tr")
    check(notice.call_count == 1, "смена языка отложена с пояснением")
    check(root.restart is False, "пока бросок не обработан, язык не меняется (работа не теряется)")
    root.auto_tab.pending.clear()
    root._on_close()
    # смена языка не оставляет таймеров старого окна (в exe каждый дал бы окошко ошибки с «ОК»)
    ui.save_settings({"lang": "ru"})
    a1 = ui.App()
    a1.withdraw()
    a1.tk.eval("set ::tf_bgerr {}; proc bgerror {msg} {lappend ::tf_bgerr $msg}")
    a1.update()
    a1.change_lang("en")
    a2 = ui.App()
    a2.withdraw()
    import time
    end = time.time() + 1.5
    while time.time() < end:
        a2.update()
        time.sleep(0.05)
    errs = a1.tk.eval("set ::tf_bgerr")
    check(not errs, f"после смены языка нет фоновых ошибок Tk ({errs[:80]})")
    check(ui.load_settings().get("lang") == "en" and not a2.restart, "новое окно открылось один раз, язык en")
    a2._on_close()
    ui.save_settings({"lang": "ru"})


def f18_apng_listed():
    d = fresh("f18")
    frames = [Image.new("RGB", (16, 16), c) for c in ("red", "green")]
    frames[0].save(d / "anim.apng", "PNG", save_all=True, append_images=frames[1:])
    names = [p.name for p in core.list_sources(d)]
    check("anim.apng" in names, f".apng виден в папке ({names})")


def f19_unicode_digits():
    d = fresh("f19")
    for n in ("①2.png", "①10.png", "снимок.png"):
        Image.new("RGB", (8, 8)).save(d / n)
    try:
        names = [p.name for p in core.list_sources(d)]
        check(len(names) == 3, f"все файлы видны ({names})")
    except Exception as exc:                                  # noqa: BLE001
        check(False, f"список папки упал: {exc.__class__.__name__}")


def f21_release_gate():
    text = (ROOT / "build.cmd").read_text(encoding="utf-8")
    check("tests\\test_ui.py" in text, "build.cmd гоняет и тест окна")
    after = text.split("--selftest", 1)[1].splitlines()[1] if "--selftest" in text else ""
    check("errorlevel 1 goto fail" in after, "build.cmd проверяет код выхода самопроверки exe")


def main() -> int:
    i18n.set_lang("ru")
    for title, fn in (("F1. Временное имя не совпадает с исходником", f1_part_name_is_a_source),
                      ("F3. Очистка не удаляет документы", f3_clear_preserves_documents),
                      ("F5. HEIC: GPS и галочка", f5_heic_privacy),
                      ("F8. Огромные страницы PDF", f8_pdf_pixel_cap),
                      ("F9. Запасной путь — только картинки", f9_fallback_still_images_only),
                      ("F11. Перенаправления при скачивании", f11_redirect_policy),
                      ("F12. Запись о скачанном ffmpeg", f12_manifest_confined),
                      ("F13. Сборка берёт только свой ffmpeg", f13_frozen_uses_only_embedded),
                      ("F15. Проба всех кодировщиков", f15_every_encoder_smoked),
                      ("F16. Содержимое архива", f16_zip_contract),
                      ("F17. Смена языка во время броска", f17_language_switch),
                      ("F18. APNG в папке", f18_apng_listed),
                      ("F19. Необычные цифры в именах", f19_unicode_digits),
                      ("F21. Проверки при сборке", f21_release_gate)):
        section(title, fn)
    shutil.rmtree(WORK, ignore_errors=True)
    print("\nИтог:", "ВСЁ ХОРОШО" if fails == 0 else f"ПРОВАЛОВ: {fails}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
