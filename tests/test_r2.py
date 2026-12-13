# -*- coding: utf-8 -*-
"""Ревью 2.1, круг 2.

R2-* — мои тесты к патчам astra второго круга; A-* — тесты astra (текстом из её
заключения) к моим правкам первого круга. Каждый обязан краснеть при откате.
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import zipfile
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
WORK = Path(tempfile.mkdtemp(prefix="tf_r2_"))
os.environ["LOCALAPPDATA"] = str(WORK / "appdata")          # настоящий профиль не трогаем

import core  # noqa: E402
import codecs_tf  # noqa: E402
import i18n  # noqa: E402
from i18n import T, key_of  # noqa: E402
from PIL import Image  # noqa: E402

fails = 0
WINDOWS = os.name == "nt"
BUNDLED = core.bundled_ffmpeg()
REAL_SMOKE = codecs_tf._smoke
REAL_STORE = codecs_tf.store_dir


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
    finally:
        codecs_tf.store_dir = REAL_STORE
        codecs_tf._smoke = REAL_SMOKE
        i18n.set_lang("ru")


def fresh(name: str) -> Path:
    d = WORK / name
    shutil.rmtree(d, ignore_errors=True)
    d.mkdir(parents=True)
    return d


def own_store(name: str) -> Path:
    store = fresh(name) / "codecs"
    store.mkdir()
    codecs_tf.store_dir = lambda: store
    return store


def make_zip(exe: Path, name: str) -> tuple[Path, str]:
    z = WORK / f"{name}.zip"
    with zipfile.ZipFile(z, "w", zipfile.ZIP_STORED) as zf:
        zf.write(exe, "pkg/bin/ffmpeg.exe")
    return z, hashlib.sha256(z.read_bytes()).hexdigest()


def install(exe: Path, version: str, name: str, stop=None) -> str:
    if not WINDOWS:
        raise SkipSection("обновление ffmpeg — только Windows")
    z, sha = make_zip(exe, name)
    return codecs_tf.install_ffmpeg(z, version, sha, stop=stop)


def digest(p) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def managed(store: Path) -> list[str]:
    return sorted(d.name for d in store.iterdir() if codecs_tf._managed(d.name))


def variant_exe() -> Path:
    """Рабочий ffmpeg с другим SHA-256 (лишние байты в конце PE не мешают запуску)."""
    p = WORK / "ffmpeg_variant.exe"
    if not p.exists():
        p.write_bytes(Path(BUNDLED).read_bytes() + b"tf-variant")
    return p


def collector(root):
    root.tk.eval("set ::tf_bgerr {}; proc bgerror {msg} {lappend ::tf_bgerr $msg}")
    return lambda: root.tk.eval("set ::tf_bgerr")


def pump(root, seconds: float) -> None:
    end = time.time() + seconds
    while time.time() < end:
        root.update()
        time.sleep(0.03)


# ======================================================= мои тесты к патчам astra ===

def r2_xmp_in_exif():
    d = fresh("r2xmp")
    marker = "55.7558N-37.6173E-tf"
    packet = (f'<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">'
              f'<rdf:Description exif:GPSLatitude="{marker}" xmlns:exif="http://ns.adobe.com/exif/1.0/"/>'
              f'</rdf:RDF></x:xmpmeta>').encode()
    ex = Image.Exif()
    ex[0x010F] = "CamMaker"
    ex[700] = packet
    Image.new("RGB", (40, 30), "red").save(d / "src.jpg", exif=ex.tobytes())
    with Image.open(d / "src.jpg") as s:
        e = s.getexif()
        check(700 in e and e.get(0x010F) == "CamMaker", "в исходнике есть тег 700 и камера (проверка честная)")
    for target in ("jpg", "png", "heic"):
        with Image.open(d / "src.jpg") as s:
            s.load()
            core.save_image(s, d / f"out.{target}", target, keep_meta=True)
        with Image.open(d / f"out.{target}") as o:
            e = o.getexif()
            raw = e.tobytes() if len(e) else b""
            check(700 not in e and marker.encode() not in raw,
                  f"{target}: XMP из EXIF (тег 700) не перенесён")
            if target == "jpg":
                check(e.get(0x010F) == "CamMaker", "jpg: камера при этом перенесена")


def r2_cancel_during_smoke():
    store = own_store("r2c")
    first = install(Path(BUNDLED), "9.8", "r2c_old")
    before = ((store / "active.json").read_bytes(), digest(first))
    stop = threading.Event()

    def smoke_then_cancel(path):
        REAL_SMOKE(path)
        stop.set()                                     # «Отмена» во время пробы

    codecs_tf._smoke = smoke_then_cancel
    try:
        install(variant_exe(), "9.9", "r2c_new", stop=stop)
        check(False, "отмена во время пробы должна остановить установку")
    except InterruptedError:
        check(True, "отмена во время пробы остановила установку")
    check(((store / "active.json").read_bytes(), digest(codecs_tf.active_ffmpeg())) == before,
          "включённый ffmpeg прежний")
    check(not any(n.startswith("ffmpeg-9.9") for n in managed(store)), "новой версии в хранилище нет")


def r2_codecs_window_close():
    import app as ui
    ui.save_settings({"lang": "ru"})
    root = ui.App()
    root.withdraw()
    errors = collector(root)
    for wait in (0.0, 0.4):                            # сразу и после одного перезапуска таймера
        root.open_codecs()
        pump(root, wait)
        root.codecs_win.close()
        pump(root, 0.5)
    got = errors()
    check(not got, f"закрытие окна «Кодеки» не оставляет фоновых ошибок ({got[:80]})")
    root._on_close()


def r2_build_runs_r1():
    text = (ROOT / "build.cmd").read_text(encoding="utf-8")
    lines = [ln.strip() for ln in text.splitlines()]
    pyi = next(i for i, ln in enumerate(lines) if "PyInstaller" in ln)
    r1 = [i for i, ln in enumerate(lines) if ln.startswith("python") and "tests\\test_r1.py" in ln]
    check(bool(r1) and r1[0] < pyi and lines[r1[0]].endswith("|| goto fail"),
          "build.cmd гоняет test_r1 до сборки и останавливается при провале")
    src = (HERE / "test_r1.py").read_text(encoding="utf-8")
    check("patch.object(ui.messagebox" in src, "в test_r1 окно-сообщение подменено (сборка не зависнет)")


# ========================================== тесты astra к моим правкам круга 1 ===

def a1_f20_cancel_on_last_progress():
    d = fresh("f20/Снимки")
    Image.new("RGB", (32, 24), "red").save(d / "кадр.png")
    out = d.parent / "film.mp4"
    out.write_bytes(b"old video bytes")
    sentinel = d.parent / "film.~part.mp4"
    sentinel.write_bytes(b"unrelated")
    stop = threading.Event()
    calls = []

    def progress(i, n, name):
        calls.append((i, n, name))
        if (i, n, name) == (1, 1, "кадр.png"):
            stop.set()

    try:
        core.make_video([d / "кадр.png"], "mp4", out_path=out, progress=progress, stop=stop)
        check(False, "должно быть core.Cancelled")
    except core.Cancelled:
        check(True, "отмена на последнем кадре — core.Cancelled")
    check(out.read_bytes() == b"old video bytes" and sentinel.read_bytes() == b"unrelated",
          "прежнее видео и посторонний файл не тронуты")
    check(not list(d.parent.glob(".~part-*")), "временного файла не осталось")
    check(not any(name == "film.mp4" for _, _, name in calls), f"нет сообщения о готовом film.mp4 ({calls})")


def cmyk_profile() -> Path | None:
    """Первая CMYK-профиль-профиль ICC в системе (Windows — RSWOP.icm, Linux — colord)."""
    from PIL import ImageCms
    cands: list[Path] = []
    root = os.environ.get("SystemRoot")
    if root:
        cands.append(Path(root) / "System32/spool/drivers/color/RSWOP.icm")
    for base in ("/usr/share/color/icc", "/usr/local/share/color/icc"):
        if Path(base).is_dir():
            cands += sorted(Path(base).rglob("*.icc")) + sorted(Path(base).rglob("*.icm"))
    for p in cands:
        try:
            with p.open("rb") as f:
                prof = ImageCms.ImageCmsProfile(f)
            if prof.profile.xcolor_space.strip().upper() == "CMYK":
                return p
        except Exception:                                  # noqa: BLE001
            continue
    return None


def a2_f7_profiled_cmyk_resize():
    from PIL import ImageCms
    prof = cmyk_profile()
    if prof is None:
        raise SkipSection("в системе нет CMYK-профиля ICC")
    icc = prof.read_bytes()
    d = fresh("f7")
    img = Image.new("CMYK", (96, 64))
    for x0, color in ((0, (20, 170, 40, 110)), (32, (150, 35, 190, 65)), (64, (0, 0, 0, 180))):
        img.paste(color, (x0, 0, x0 + 32, 64))
    img.save(d / "scan.tif", icc_profile=icc)
    with Image.open(d / "scan.tif") as s:
        check(s.mode == "CMYK" and s.info.get("icc_profile") == icc, "исходник CMYK с профилем")
        s.load()
        src = s.copy()
    cmyk = ImageCms.ImageCmsProfile(Path(prof).open("rb"))
    srgb = ImageCms.createProfile("sRGB")
    ref = ImageCms.profileToProfile(src, cmyk, srgb, outputMode="RGB").resize((24, 16), Image.LANCZOS)
    old = src.convert("RGB").resize((24, 16), Image.LANCZOS).convert("CMYK")
    old = ImageCms.profileToProfile(old, cmyk, srgb, outputMode="RGB")
    check(list(ref.getdata()) != list(old.getdata()), "контроль: старый и новый путь дают разные пиксели")
    made = core.convert_one(d / "scan.tif", "png", max_side=24)
    made = made[0] if isinstance(made, (list, tuple)) else made
    with Image.open(made) as o:
        got = o.convert("RGB")
    check(got.size == (24, 16) and list(got.getdata()) == list(ref.getdata()),
          "пиксели = профиль → sRGB, затем уменьшение")


def a3_xmp_removed_before_encoding():
    d = fresh("xmp")
    marker = "GPS-59.9343N-30.3351E"
    packet = (f'<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">'
              f'<rdf:Description xmlns:tf="urn:tf" tf:where="{marker}"/></rdf:RDF></x:xmpmeta>').encode()
    ex = Image.Exif()
    ex[0x010F] = "CamMaker"
    Image.new("RGB", (40, 30), "blue").save(d / "src.jpg", exif=ex.tobytes(), xmp=packet)
    with Image.open(d / "src.jpg") as s:
        check(marker.encode() in (s.info.get("xmp") or b""), "в исходнике есть XMP с координатами")
    for keep in (False, True):
        for target in ("jpg", "png", "webp", "avif", "heic"):
            with Image.open(d / "src.jpg") as s:
                s.load()
                core.save_image(s, d / f"o{int(keep)}.{target}", target, keep_meta=keep)
            out = d / f"o{int(keep)}.{target}"
            with Image.open(out) as o:
                x = o.info.get("xmp") or b""
                x = x.encode() if isinstance(x, str) else x
                make = o.getexif().get(0x010F)
            check(marker.encode() not in x and marker.encode() not in out.read_bytes(),
                  f"{target}, галочка={keep}: XMP нет")
            if core._PIL_FORMAT.get(target, target.upper()) in core._EXIF_FORMATS:
                check((make == "CamMaker") == keep, f"{target}, галочка={keep}: камера по галочке")
    seen = []
    real_save = Image.Image.save

    def spy(self, *a, **kw):
        seen.append("xmp" in self.info)
        return real_save(self, *a, **kw)

    with Image.open(d / "src.jpg") as s, patch.object(Image.Image, "save", spy):
        s.load()
        core.save_image(s, d / "spy.jpg", "jpg", keep_meta=True)
    check(seen == [False], f"кодировщик получает картинку без XMP ({seen})")


def a5_key_of_across_languages():
    i18n.set_lang("en")
    en = T("Заполнить с обрезкой краёв")
    i18n.set_lang("tr")
    check(key_of(en, core.FIT_MODES) == "Заполнить с обрезкой краёв", "английский текст → ключ при TR")
    tr = T("Как есть (по первой картинке)")
    i18n.set_lang("ru")
    check(key_of(tr, core.RESOLUTIONS) == "Как есть (по первой картинке)", "турецкий текст → ключ при RU")
    check(key_of("нет такого", core.FIT_MODES) == "нет такого", "незнакомый текст возвращается как есть")
    import app as ui
    want = {"fit": "Заполнить с обрезкой краёв", "res": "Как есть (по первой картинке)",
            "bitrate": "Авто", "hold": "2 с", "size_img": "1280 px"}
    ui.save_settings(dict(want, lang="en"))
    a1 = ui.App()
    a1.withdraw()
    a1.change_lang("tr")
    raw = json.loads(ui.SETTINGS_FILE.read_text(encoding="utf-8"))
    check(all(raw.get(k) == v for k, v in want.items()) and raw.get("lang") == "tr",
          f"в настройках после EN→TR русские ключи ({ {k: raw.get(k) for k in want} })")
    a2 = ui.App()
    a2.withdraw()
    got = a2._collect()
    check(all(got.get(k) == v for k, v in want.items()), "второе окно собрало те же значения")
    a2._on_close()
    ui.save_settings({"lang": "ru"})


def a6_same_version_smoke_keeps_live():
    store = own_store("a6")
    first = install(Path(BUNDLED), "9.9", "a6_ok")
    snap = ((store / "active.json").read_bytes(), first, digest(first))
    seen = []

    def spy(path):
        seen.append((Path(path), codecs_tf.active_ffmpeg()))
        REAL_SMOKE(path)

    codecs_tf._smoke = spy
    try:
        install(ROOT / "icon.png", "9.9", "a6_bad")
        check(False, "кандидат-не-ffmpeg должен быть отвергнут пробой")
    except Exception:                                  # noqa: BLE001
        check(True, "проба отвергла кандидата")
    check(bool(seen) and seen[0][0].parent.name.startswith(".staging-") and seen[0][0].parent.parent == store,
          f"проба идёт в .staging-* внутри хранилища ({seen[:1]})")
    check(bool(seen) and seen[0][1] == first, "во время пробы включён прежний ffmpeg")
    check(((store / "active.json").read_bytes(), codecs_tf.active_ffmpeg(), digest(first)) == snap,
          "после отказа запись и файл прежние")
    check(not [n for n in managed(store) if n.startswith(".staging-")], "временной папки не осталось")


def a7_publish_order_and_prune():
    store = own_store("a7")
    install(Path(BUNDLED), "9.8", "a7_98")
    for n in (".staging-abandoned", ".old-abandoned"):
        (store / n).mkdir()
    (store / "unrelated").mkdir()
    (store / "unrelated" / "keep.txt").write_text("x", encoding="utf-8")
    smoked = []
    codecs_tf._smoke = lambda p: (REAL_SMOKE(p), smoked.append(p))
    real_replace = os.replace
    at_publish = []

    def spy_replace(src, dst):
        if Path(dst).name == "active.json":
            pending = json.loads(Path(src).read_text(encoding="utf-8"))
            exe = Path(pending["path"])
            prev = json.loads((store / "active.json").read_text(encoding="utf-8"))
            at_publish.append(exe.is_file() and digest(exe) == pending["sha256"] and bool(smoked)
                              and bool(prev.get("path")))
        return real_replace(src, dst)

    with patch.object(codecs_tf.os, "replace", spy_replace):
        new = install(Path(BUNDLED), "9.9", "a7_99")
    check(at_publish == [True], f"к записи active.json новый файл готов и проверен, прежняя запись цела ({at_publish})")
    check(codecs_tf.active_ffmpeg() == new, "включён новый")
    check(managed(store) == [Path(new).parent.name], f"осталась одна версия ({managed(store)})")
    check((store / "unrelated" / "keep.txt").exists(), "посторонняя папка цела")
    outside = fresh("a7_outside")
    (outside / "keep.txt").write_text("x", encoding="utf-8")
    junction = store / ".old-junction"
    subprocess.run(["cmd", "/c", "mklink", "/J", str(junction), str(outside)], capture_output=True, check=True)
    try:
        for i in (1, 2):
            state = codecs_tf.use_bundled()
            check(state == "clean" and core.find_ffmpeg() == BUNDLED,
                  f"«Вернуть встроенный» №{i}: чисто, работает встроенный ({state})")
            check(managed(store) == [".old-junction"], f"№{i}: скачанных папок нет ({managed(store)})")
        check((outside / "keep.txt").exists(), "очистка не пошла по точке соединения")
    finally:
        os.rmdir(junction)


def a8_manifest_failure_preserves_activation():
    store = own_store("a8")
    for which in ("manifest", "first"):
        codecs_tf.use_bundled()
        first = install(Path(BUNDLED), "9.9", f"a8_{which}_a")
        snap = ((store / "active.json").read_bytes(), digest(first))
        real_replace = os.replace
        state = {"done": False}

        def failing(src, dst, which=which):
            hit = Path(dst).name == "active.json" if which == "manifest" else True
            if hit and not state["done"]:
                state["done"] = True
                raise PermissionError("tf: занято")
            return real_replace(src, dst)

        try:
            with patch.object(codecs_tf.os, "replace", failing):
                install(variant_exe(), "9.9", f"a8_{which}_b")
            check(False, f"{which}: сбой должен дойти до вызывающего")
        except PermissionError:
            check(True, f"{which}: сбой передан вызывающему")
        check(((store / "active.json").read_bytes(), digest(codecs_tf.active_ffmpeg())) == snap,
              f"{which}: прежняя запись и прежний ffmpeg включены")
        left = [n for n in managed(store) if n != Path(first).parent.name]
        check(not left and not (store / "active.tmp").exists(), f"{which}: мусора не осталось ({left})")


class _Srv:
    def __init__(self, zip_bytes: bytes):
        import http.server
        sha = hashlib.sha256(zip_bytes).hexdigest().encode()

        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self):                                     # noqa: N802
                body = {"/v": b"9.9", "/s": sha + b"  ffmpeg.zip\n", "/z": zip_bytes}[self.path]
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *a):
                pass

        self.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{self.srv.server_address[1]}"
        self.saved = (codecs_tf._get, codecs_tf.VERSION_URL, codecs_tf.SHA_URL, codecs_tf.ZIP_URL)
        codecs_tf.VERSION_URL, codecs_tf.SHA_URL, codecs_tf.ZIP_URL = base + "/v", base + "/s", base + "/z"

    def close(self):
        codecs_tf._get, codecs_tf.VERSION_URL, codecs_tf.SHA_URL, codecs_tf.ZIP_URL = self.saved
        self.srv.shutdown()


def a9_cancel_at_eof_and_during_smoke():
    import urllib.request
    store = own_store("a9")
    first = install(Path(BUNDLED), "9.8", "a9_old")
    snap = ((store / "active.json").read_bytes(), digest(first))
    z, _ = make_zip(variant_exe(), "a9_new")
    srv = _Srv(z.read_bytes())
    stop = threading.Event()

    class EofCancel:
        def __init__(self, resp):
            self.resp, self.headers = resp, resp.headers

        def read(self, n=-1):
            data = self.resp.read(n)
            if data == b"":
                stop.set()
            return data

        def __enter__(self):
            return self

        def __exit__(self, *a):
            self.resp.close()

    def getter(url, timeout=30):
        resp = urllib.request.urlopen(url, timeout=timeout)
        return EofCancel(resp) if url.endswith("/z") else resp

    codecs_tf._get = getter
    try:
        try:
            codecs_tf.update_ffmpeg(stop=stop)
            check(False, "отмена на конце загрузки должна сработать")
        except InterruptedError:
            check(True, "отмена на конце загрузки сработала")
        check(((store / "active.json").read_bytes(), digest(codecs_tf.active_ffmpeg())) == snap,
              "EOF: включён прежний")
        check(managed(store) == [Path(first).parent.name], f"EOF: ни загрузки, ни новой версии ({managed(store)})")
        stop.clear()
        codecs_tf._get = lambda url, timeout=30: urllib.request.urlopen(url, timeout=timeout)
        codecs_tf._smoke = lambda p: (REAL_SMOKE(p), stop.set())
        try:
            codecs_tf.update_ffmpeg(stop=stop)
            check(False, "отмена во время пробы должна сработать")
        except InterruptedError:
            check(True, "отмена во время пробы сработала")
        check(((store / "active.json").read_bytes(), digest(codecs_tf.active_ffmpeg())) == snap,
              "проба: включён прежний")
    finally:
        srv.close()


def a10_locked_back_is_retryable():
    import app as ui
    store = own_store("a10")
    exe = install(Path(BUNDLED), "9.9", "a10")
    with open(exe, "rb"):                              # без общего доступа на удаление
        state = codecs_tf.use_bundled()
        check(not (store / "active.json").exists() and core.find_ffmpeg() == BUNDLED,
              "запись убрана, работает встроенный")
        check(state == "pending", f"сообщено, что очистка не закончена ({state})")
        ui.save_settings({"lang": "ru"})
        root = ui.App()
        root.withdraw()
        root.open_codecs()
        win = root.codecs_win
        check(str(win.btn_back.cget("state")) == "normal", "кнопка «Вернуть встроенный» доступна для повтора")
    win.btn_back.invoke()
    check(win.lbl.cget("text") == T("Скачанный ffmpeg удалён, работает встроенный.")
          and managed(store) == [], f"повтор дочистил ({managed(store)})")
    exe = install(Path(BUNDLED), "9.9", "a10b")
    win.fill()                                         # окно узнаёт о новой установке
    with open(store / "active.json", "rb"):           # запись не удаляется
        win.btn_back.invoke()
        text = win.lbl.cget("text")
    check(text not in (T("Скачанный ffmpeg удалён, работает встроенный."),
                       T("Работает встроенный ffmpeg; часть скачанных файлов занята "
                         "и будет удалена при следующем нажатии.")) and codecs_tf.active_ffmpeg() == exe,
          f"при занятой записи не сказано, что работает встроенный ({text[:60]})")
    win.close()
    root._on_close()


def a11_version_before_staging():
    store = own_store("a11")
    first = install(Path(BUNDLED), "9.8", "a11_old")
    snap = ((store / "active.json").read_bytes(), digest(first))
    z, sha = make_zip(Path(BUNDLED), "a11")
    for bad in ("9.9-beta", "", "9..9"):
        smoked = []
        codecs_tf._smoke = lambda p: smoked.append(p)
        try:
            codecs_tf.install_ffmpeg(z, bad, sha)
            check(False, f"версия {bad!r} должна быть отвергнута")
        except RuntimeError as exc:
            check("непонятный ответ сервера" in str(exc), f"{bad!r}: понятный отказ")
        check(not smoked and managed(store) == [Path(first).parent.name], f"{bad!r}: ни пробы, ни папок")
        check(((store / "active.json").read_bytes(), digest(codecs_tf.active_ffmpeg())) == snap,
              f"{bad!r}: включён прежний")


def a12_network_buttons_in_each_intro():
    import app as ui
    for lang in ("ru", "en", "tr"):
        i18n.set_lang(lang)
        intro = " ".join(ui.help_text().split("\n\n\n")[0].split())
        check(T("Проверить обновление") in intro and T("Обновить ffmpeg") in intro,
              f"{lang}: обе кнопки названы во вступлении справки")
    i18n.set_lang("ru")
    readme = (ROOT / "README.txt").read_text(encoding="utf-8").split("Бесплатно.")[0]
    readme = " ".join(readme.split())
    check("«Проверить обновление»" in readme and "«Обновить ffmpeg»" in readme, "README: обе кнопки до «Бесплатно.»")


def a_extra_f12_same_size_mtime():
    store = own_store("a12m")
    exe = Path(install(Path(BUNDLED), "9.9", "a12m"))
    check(codecs_tf.active_ffmpeg() == str(exe), "до подмены включён скачанный")
    st = exe.stat()
    data = bytearray(exe.read_bytes())
    data[-1] ^= 0xFF
    exe.write_bytes(bytes(data))
    os.utime(exe, ns=(st.st_atime_ns, st.st_mtime_ns))
    check(exe.stat().st_size == st.st_size and exe.stat().st_mtime_ns == st.st_mtime_ns, "размер и время те же")
    check(codecs_tf.active_ffmpeg() is None and core.find_ffmpeg() == BUNDLED, "подменённый файл не принят")


def a_extra_f17_settings_write_fails():
    import app as ui
    ui.save_settings({"lang": "ru"})
    before = ui.SETTINGS_FILE.read_bytes()
    root = ui.App()
    root.withdraw()
    real_dump = json.dump

    def broken(obj, fp, **kw):
        fp.write("{\"lang\": ")
        raise OSError("tf: диск полон")

    with patch.object(ui.json, "dump", broken), patch.object(ui.messagebox, "showerror") as err:
        root.change_lang("en")
    check(ui.SETTINGS_FILE.read_bytes() == before, "прежние настройки целы")
    check(root.restart is False and i18n.LANG == "ru", "окно и язык прежние")
    check(root.var_lang.get() == i18n.LANGS["ru"], "переключатель вернулся на русский")
    check(err.call_count == 1 and T("Не удалось сохранить настройки.") in str(err.call_args),
          "показана понятная ошибка")
    check(json.dump is real_dump, "json.dump восстановлен")
    root._on_close()


def main() -> int:
    i18n.set_lang("ru")
    for title, fn in (("R2-1. XMP внутри EXIF (тег 700)", r2_xmp_in_exif),
                      ("R2-2. Отмена во время пробы", r2_cancel_during_smoke),
                      ("R2-3. Закрытие окна «Кодеки»", r2_codecs_window_close),
                      ("R2-4. build.cmd гоняет test_r1", r2_build_runs_r1),
                      ("A1. F20: отмена на последнем кадре", a1_f20_cancel_on_last_progress),
                      ("A2. F7: CMYK с профилем и уменьшение", a2_f7_profiled_cmyk_resize),
                      ("A3. XMP убран до кодировщика", a3_xmp_removed_before_encoding),
                      ("A5. key_of на любом языке", a5_key_of_across_languages),
                      ("A6. Переустановка: проба в стороне", a6_same_version_smoke_keeps_live),
                      ("A7. Порядок включения и очистка", a7_publish_order_and_prune),
                      ("A8. Сбой записи не теряет включённый", a8_manifest_failure_preserves_activation),
                      ("A9. Отмена на конце загрузки и в пробе", a9_cancel_at_eof_and_during_smoke),
                      ("A10. Занятый файл и повтор «Вернуть»", a10_locked_back_is_retryable),
                      ("A11. Версия до временной папки", a11_version_before_staging),
                      ("A12. Сетевые кнопки во вступлении", a12_network_buttons_in_each_intro),
                      ("AX1. F12: тот же размер и время", a_extra_f12_same_size_mtime),
                      ("AX2. F17: настройки не записались", a_extra_f17_settings_write_fails)):
        only = os.environ.get("TF_ONLY")              # для проверки откатом: только названные разделы
        if only and not any(title.startswith(p + ".") for p in only.split(",")):
            continue
        section(title, fn)
    shutil.rmtree(WORK, ignore_errors=True)
    print("\nИтог:", "ВСЁ ХОРОШО" if fails == 0 else f"ПРОВАЛОВ: {fails}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
