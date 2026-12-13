# -*- coding: utf-8 -*-
"""Кодеки: что есть, чего нет, обновление ffmpeg по кнопке, запасное открытие файлов.

* inventory()        — таблица для окна «Кодеки…»: Pillow, HEIC, PDF, ffmpeg и его кодировщики.
* video_encoder_ok() — есть ли в ffmpeg кодировщик для mp4 / webm / mpg / avi.
* update_ffmpeg()    — скачать свежий ffmpeg с gyan.dev ТОЛЬКО по кнопке, проверить
                       SHA-256, проверить пробной сборкой видео и включить. Встроенный
                       ffmpeg остаётся запасным: «Вернуть встроенный» отключает новый.
* open_fallback()    — открыть то, что Pillow не понимает: через ffmpeg (EXR, DPX, HDR,
                       JPEG-LS, PFM…), из RAW-снимка — встроенную JPEG-копию; иначе
                       понятное объяснение, что это за файл и чего не хватает.

В интернет программа ходит только из update_ffmpeg() / latest_version() — их зовёт
окно «Кодеки…» по нажатию кнопки.
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

from i18n import T

# ---------------------------------------------------------------- откуда качать ---
GYAN_BASE = "https://www.gyan.dev/ffmpeg/builds/"
VERSION_URL = GYAN_BASE + "release-version"
ZIP_URL = GYAN_BASE + "ffmpeg-release-essentials.zip"
SHA_URL = ZIP_URL + ".sha256"
MAX_DOWNLOAD = 400 * 1024 * 1024               # больше — точно что-то не то
USER_AGENT = "TransFormator/2.1 (+ffmpeg update)"

# видеоформат → кодировщик ffmpeg, которым его пишет core._ffmpeg_cmd
VIDEO_ENCODERS = {"mp4": "libx264", "mkv": "libx264", "mov": "libx264",
                  "webm": "libvpx-vp9", "avi": "mpeg4", "mpg": "mpeg2video"}

# что ffmpeg умеет открыть вместо Pillow (расширение → декодер ffmpeg)
FFMPEG_IMAGE_EXTS = {
    ".exr": "exr", ".dpx": "dpx", ".hdr": "hdr", ".pfm": "pfm", ".phm": "phm",
    ".jls": "jpegls", ".pgx": "pgx", ".xwd": "xwd", ".jxl": "jpegxl",
    ".ras": "sunrast", ".sun": "sunrast", ".vbn": "vbn", ".txd": "txd",
}
RAW_EXTS = {
    ".cr2": "Canon CR2", ".cr3": "Canon CR3", ".crw": "Canon CRW", ".nef": "Nikon NEF",
    ".nrw": "Nikon NRW", ".arw": "Sony ARW", ".srf": "Sony SRF", ".sr2": "Sony SR2",
    ".dng": "Adobe DNG", ".orf": "Olympus ORF", ".rw2": "Panasonic RW2", ".raf": "Fujifilm RAF",
    ".pef": "Pentax PEF", ".srw": "Samsung SRW", ".x3f": "Sigma X3F", ".3fr": "Hasselblad 3FR",
    ".erf": "Epson ERF", ".kdc": "Kodak KDC", ".mrw": "Minolta MRW", ".rwl": "Leica RWL",
    ".iiq": "Phase One IIQ",
}
EXTRA_SOURCE_EXTS = set(FFMPEG_IMAGE_EXTS) | set(RAW_EXTS)

_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0

# Обновление ffmpeg (гиан-сборки для Windows) работает только в Windows.
# В Linux сборка ffmpeg лежит внутри программы, а обновляют её средствами
# системы (или заново скачивают программу) — кнопки обновления там нет.
UPDATER_OK = os.name == "nt"


class UnknownFormat(Exception):
    """Файл не открывается ни Pillow, ни ffmpeg; текст — понятное объяснение."""


# ------------------------------------------------------------- где что лежит ---

def store_dir() -> Path:
    """%LOCALAPPDATA%\\TransFormator\\codecs — сюда кладётся скачанный ffmpeg."""
    for var in ("LOCALAPPDATA", "APPDATA"):
        val = os.getenv(var)
        if val:
            return Path(val) / "TransFormator" / "codecs"
    return Path(tempfile.gettempdir()) / "TransFormator" / "codecs"


def _active_file() -> Path:
    return store_dir() / "active.json"


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _installed_path(value: str) -> Path | None:
    exe = Path(value)
    root = store_dir().resolve()
    if (not exe.is_absolute() or exe.name.lower() != "ffmpeg.exe"
            or not re.fullmatch(r"ffmpeg-[0-9]+(?:\.[0-9]+){0,3}(?:-[0-9]+)?", exe.parent.name)
            or exe.parent.parent != store_dir() or exe.resolve() != root / exe.parent.name / exe.name):
        return None
    return exe


def active_ffmpeg() -> str | None:
    """Скачанный ffmpeg, если он включён и не подменён (сверка SHA-256).

    В Linux скачанных сборок нет — обновление ffmpeg там не поддерживается,
    поэтому сразу None: используется встроенный ffmpeg или системный.
    """
    if not UPDATER_OK:
        return None
    try:
        data = json.loads(_active_file().read_text(encoding="utf-8"))
        exe = _installed_path(data["path"])
        digest = data["sha256"]
        if exe and isinstance(digest, str) and re.fullmatch(r"[0-9a-f]{64}", digest):
            return str(exe) if _sha256(exe) == digest else None
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return None


# все операции с хранилищем по очереди: обновление, установка, «Вернуть встроенный»
_OP_LOCK = threading.RLock()


class Busy(RuntimeError):
    """С кодеками уже идёт другая операция."""


def _take_lock() -> None:
    if not _OP_LOCK.acquire(blocking=False):
        raise Busy(T("с кодеками уже идёт другая операция — дождитесь её конца"))


def use_bundled() -> str:
    """Выключить скачанный ffmpeg и удалить его — снова работает встроенный.

    "clean" — встроенный работает, скачанного не осталось; "pending" — встроенный
    работает, но часть файлов занята; "active" — запись о скачанном убрать не удалось.
    """
    _take_lock()
    try:
        try:
            _active_file().unlink(missing_ok=True)
        except OSError:
            return "active"
        _probe_cache.clear()
        return "clean" if _remove_versions(keep=None) else "pending"
    finally:
        _OP_LOCK.release()


def has_leftovers() -> bool:
    """Остались ли в хранилище скачанные файлы (включённые или нет)."""
    try:
        return any(d.name == "active.json" or _managed(d.name) for d in store_dir().iterdir())
    except FileNotFoundError:
        return False
    except OSError:
        return True


def _managed(name: str) -> bool:
    if name == "active.tmp":
        return True
    return bool(re.fullmatch(r"ffmpeg-[0-9]+(?:\.[0-9]+){0,3}(?:-[0-9]+)?|\.staging-.*|\.old-.*|\.download-.*", name))


def _remove_versions(keep: Path | None) -> bool:
    """Удалить скачанные версии ffmpeg (кроме keep) и остатки установок.

    Ссылки и точки соединения не открываются. True — ничего лишнего не осталось.
    """
    clean = True
    try:
        entries = list(store_dir().iterdir())
    except FileNotFoundError:
        return True
    except OSError:
        return False
    for d in entries:
        if keep is not None and d.name == keep.name:
            continue
        if not _managed(d.name):
            continue
        if d.is_symlink() or getattr(d, "is_junction", lambda: False)():
            continue
        if d.name == "active.tmp" or (d.is_file() and d.name.startswith(".download-")):
            try:
                d.unlink()
            except OSError:
                clean = False
            continue
        if not d.is_dir():
            continue
        shutil.rmtree(d, ignore_errors=True)
        clean = clean and not d.exists()
    return clean


# ------------------------------------------------------------- что умеет ffmpeg ---

_probe_cache: dict[tuple, dict] = {}


def _run(args: list[str], timeout: float = 20) -> str:
    out = subprocess.run(args, capture_output=True, timeout=timeout, creationflags=_NO_WINDOW)
    return (out.stdout + out.stderr).decode("utf-8", "replace")


def probe(ff: str | None) -> dict:
    """Версия ffmpeg, его кодировщики и декодеры (кэш на время работы программы)."""
    if not ff:
        return {"version": "", "encoders": set(), "decoders": set()}
    try:
        st = Path(ff).stat()
        key = (ff, st.st_size, st.st_mtime_ns)
    except OSError:
        key = (ff, 0, 0)
    if key in _probe_cache:
        return _probe_cache[key]
    info = {"version": "", "encoders": set(), "decoders": set()}
    try:
        m = re.search(r"ffmpeg version (\S+)", _run([ff, "-hide_banner", "-version"]))
        info["version"] = m.group(1) if m else ""
        for kind in ("encoders", "decoders"):
            text = _run([ff, "-hide_banner", f"-{kind}"])
            info[kind] = set(re.findall(r"^\s*[VAS][\w.]{5}\s+(\S+)", text, re.M))
    except (OSError, subprocess.SubprocessError):
        pass
    _probe_cache[key] = info
    return info


def short_version(full: str) -> str:
    """«9.0.2-essentials_build-www.gyan.dev» → «9.0.2»."""
    m = re.match(r"n?(\d+(?:\.\d+)*)", full or "")
    return m.group(1) if m else (full or "")


def _vtuple(v: str) -> tuple:
    return tuple(int(x) for x in re.findall(r"\d+", v)[:4])


def video_encoder_ok(fmt: str, ff: str | None = None) -> tuple[bool, str]:
    """(есть ли кодировщик для видеоформата, его имя)."""
    import core
    enc = VIDEO_ENCODERS.get(fmt, "")
    info = probe(ff or core.find_ffmpeg())
    if not info["encoders"]:                   # список не получили — пусть решит сам ffmpeg
        return True, enc
    return enc in info["encoders"], enc


def inventory() -> list[tuple[str, bool, str, str]]:
    """Строки окна «Кодеки…»: (компонент, есть ли, версия/подробности, для чего)."""
    import PIL
    from PIL import features
    import core

    rows: list[tuple[str, bool, str, str]] = []
    rows.append(("Pillow", True, PIL.__version__, T("основа: почти все форматы картинок")))
    for feat, label, why in (("webp", "WebP", "webp"), ("avif", "AVIF", "avif"),
                             ("jpg_2000", "JPEG 2000 (OpenJPEG)", "jp2"),
                             ("libtiff", "libtiff", T("tiff со сжатием")),
                             ("littlecms2", "LittleCMS", T("цветовые профили (iPhone, CMYK)"))):
        try:
            ok = bool(features.check(feat))
            ver = features.version(feat) or ""
        except Exception:                              # noqa: BLE001
            ok, ver = False, ""
        rows.append((label, ok, ver or "", why))
    try:
        import pillow_heif
        heif_ver = pillow_heif.__version__
    except Exception:                                  # noqa: BLE001
        heif_ver = ""
    rows.append(("HEIC / HEIF (pillow-heif)", core.HEIF_OK, heif_ver, T("фото с iPhone")))
    try:
        import pymupdf
        pdf_ver = getattr(pymupdf, "__version__", "") or getattr(pymupdf, "VersionBind", "")
        pdf_ok = True
    except Exception:                                  # noqa: BLE001
        pdf_ver, pdf_ok = "", False
    rows.append(("PDF (PyMuPDF)", pdf_ok, str(pdf_ver), T("страницы PDF как картинки")))

    ff = core.find_ffmpeg()
    info = probe(ff)
    source = T("скачанный") if ff and ff == active_ffmpeg() else T("встроенный")
    rows.append(("ffmpeg", bool(info["version"]),
                 f"{short_version(info['version'])} · {source}" if info["version"] else T("не найден"),
                 T("видео и редкие форматы картинок")))
    for enc, fmts in (("libx264", "mp4, mkv, mov"), ("libvpx-vp9", "webm"),
                      ("mpeg2video", "mpg"), ("mpeg4", "avi")):
        rows.append((f"  {enc}", enc in info["encoders"], "", T("видео: {fmts}", fmts=fmts)))
    for dec, label in (("exr", "OpenEXR"), ("dpx", "DPX"), ("hdr", "Radiance HDR"),
                       ("jpegls", "JPEG-LS"), ("libjxl", "JPEG XL")):
        ok = dec in info["decoders"] or (dec == "libjxl" and "jpegxl" in info["decoders"])
        rows.append((f"  {dec}", ok, "", T("чтение: {what}", what=label)))
    return rows


# ------------------------------------------------------------- запасное открытие ---

MAX_RAW_BYTES = 400 * 1024 * 1024
MAX_PREVIEW_CANDIDATES = 40


def raw_preview(path: Path):
    """Самая крупная JPEG-копия, встроенная в RAW-снимок, или None.

    RAW (CR2, NEF, ARW, DNG…) почти всегда хранят внутри готовый JPEG того же
    снимка. Ищем начала JPEG (FF D8 FF): декодер Pillow сам остановится на его
    конце, хвост файла не мешает. Битые и обрезанные кандидаты пропускаем.
    """
    from PIL import Image
    try:
        if Path(path).stat().st_size > MAX_RAW_BYTES:
            return None
        data = Path(path).read_bytes()
    except OSError:
        return None
    sizes = []
    start = 0
    while len(sizes) < MAX_PREVIEW_CANDIDATES:
        i = data.find(b"\xff\xd8\xff", start)
        if i < 0:
            break
        start = i + 3
        try:
            with Image.open(io.BytesIO(data[i:])) as im:
                if im.format == "JPEG":
                    sizes.append((im.width * im.height, i))
        except Exception:                              # noqa: BLE001
            continue
    for _px, i in sorted(sizes, reverse=True):         # от крупной к мелкой
        try:
            with Image.open(io.BytesIO(data[i:])) as im:
                im.load()
                return im.copy()
        except Exception:                              # noqa: BLE001
            continue
    return None


def ffmpeg_decode(path: Path, ff: str | None = None):
    """Открыть картинку через ffmpeg (первый кадр → PNG в памяти) или None."""
    from PIL import Image
    import core
    ff = ff or core.find_ffmpeg()
    if not ff:
        return None
    formats = {"image2", "image2pipe", "txd", "jpeg_pipe", "png_pipe", "tiff_pipe",
               "bmp_pipe", "webp_pipe", "j2k_pipe", "pcx_pipe", "pgm_pipe", "ppm_pipe",
               "pbm_pipe", "dds_pipe", "gif"}
    formats.update(dec + "_pipe" for dec in FFMPEG_IMAGE_EXTS.values())
    try:
        with tempfile.TemporaryFile() as output:
            cmd = [ff, "-nostdin", "-hide_banner", "-loglevel", "error",
                   "-protocol_whitelist", "file", "-format_whitelist", ",".join(sorted(formats)),
                   "-max_pixels", "500000000", "-i", str(path), "-frames:v", "1",
                   "-f", "image2pipe", "-c:v", "png", "-pix_fmt", "rgba", "-"]
            proc = subprocess.run(cmd, stdout=output, stderr=subprocess.DEVNULL,
                                  timeout=120, creationflags=_NO_WINDOW)
            if proc.returncode:
                return None
            output.seek(0)
            img = Image.open(output, formats=["PNG"])
            img.load()
            return img
    except (OSError, ValueError, Image.DecompressionBombError, subprocess.SubprocessError):
        return None


def describe(path: Path) -> str:
    """Что это за файл — по расширению и первым байтам (для понятной ошибки)."""
    ext = Path(path).suffix.lower()
    if ext in RAW_EXTS:
        return T("RAW-снимок {kind}", kind=RAW_EXTS[ext])
    try:
        head = Path(path).open("rb").read(64)
    except OSError:
        head = b""
    if head.startswith(b"\xff\x0a") or head[4:12] == b"JXL \r\n\x87\n":
        return "JPEG XL"
    if head.startswith(b"\x76\x2f\x31\x01"):
        return "OpenEXR"
    if b"<svg" in head.lower() or ext == ".svg":
        return T("векторный рисунок SVG")
    if head[4:8] == b"ftyp":
        return T("файл HEIF/AVIF/видео ({brand})", brand=head[8:12].decode("ascii", "replace"))
    return ext.lstrip(".").upper() or T("файл без расширения")


def open_fallback(path: Path):
    """Картинка из файла, который не открыл Pillow; иначе UnknownFormat с пояснением.

    Возвращает (картинка, пометка для журнала).
    """
    path = Path(path)
    ext = path.suffix.lower()
    if ext in RAW_EXTS:
        img = raw_preview(path)
        if img is not None:
            return img, T("из RAW взята встроенная JPEG-копия {w}×{h} (не «сырые» данные)",
                          w=img.width, h=img.height)
        raise UnknownFormat(T("{kind}: внутри нет JPEG-копии, а «сырые» данные программа не "
                              "читает — сохраните снимок в JPEG или TIFF в программе камеры",
                              kind=describe(path)))
    kind = describe(path)
    if ext == ".svg" or kind == T("векторный рисунок SVG"):
        raise UnknownFormat(T("{kind}: программа работает только с растровыми картинками",
                              kind=kind))
    img = ffmpeg_decode(path)
    if img is not None:
        return img, T("открыто через ffmpeg")
    import core
    if ext in core.IMAGE_EXTS:                 # формат знакомый — значит, файл битый
        raise UnknownFormat(T("не удаётся распознать файл как картинку"))
    raise UnknownFormat(T("{kind}: нет кодека для этого формата. Откройте «Кодеки…» — "
                          "там видно, чего не хватает, и можно обновить ffmpeg", kind=kind))


# ----------------------------------------------------------------- обновление ---

def _gyan_url(url: str) -> bool:
    parts = urllib.parse.urlsplit(url)
    return parts.scheme == "https" and parts.netloc.lower() in ("www.gyan.dev", "gyan.dev")


class _GyanRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not _gyan_url(newurl):
            raise RuntimeError(T("сервер перенаправил на небезопасный адрес"))
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _get(url: str, timeout: float = 30):
    if not _gyan_url(url):
        raise ValueError("expected https://www.gyan.dev")
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    return urllib.request.build_opener(_GyanRedirect()).open(req, timeout=timeout)


def latest_version(timeout: float = 20) -> str:
    """Номер последнего выпуска ffmpeg на gyan.dev (например, «9.1»)."""
    with _get(VERSION_URL, timeout) as resp:
        text = resp.read(64).decode("ascii", "replace").strip()
    if not re.fullmatch(r"\d+(\.\d+){0,3}", text):
        raise RuntimeError(T("непонятный ответ сервера: {text}", text=text[:40]))
    return text


def is_newer(remote: str, local_full: str) -> bool:
    return _vtuple(remote) > _vtuple(short_version(local_full))


def _smoke(ff: str) -> None:
    """Новый ffmpeg должен собрать маленькое видео всеми нашими кодировщиками."""
    info = probe(ff)
    missing = sorted({e for e in VIDEO_ENCODERS.values() if e not in info["encoders"]})
    if not info["version"] or missing:
        raise RuntimeError(T("новый ffmpeg не прошёл проверку (нет: {what})",
                             what=", ".join(missing) or "version"))
    import core
    with tempfile.TemporaryDirectory(prefix="tf_ff_") as tmp:
        for fmt in ("mp4", "webm", "mpg", "avi"):
            out = Path(tmp) / f"t.{fmt}"
            cmd = core._ffmpeg_cmd(ff, fmt, (64, 48), 25, out)
            proc = subprocess.run(cmd, input=b"\x80" * (64 * 48 * 3 * 5), capture_output=True,
                                  timeout=60, creationflags=_NO_WINDOW)
            if proc.returncode != 0 or not out.exists() or out.stat().st_size < 200:
                raise RuntimeError(T("новый ffmpeg не прошёл проверку (нет: {what})", what=fmt))


def install_ffmpeg(zip_path: Path, version: str, expected_sha: str, stop=None) -> str:
    """Проверить архив по SHA-256, достать bin/ffmpeg.exe, проверить и включить."""
    _take_lock()
    try:
        return _install(zip_path, version, expected_sha, stop)
    finally:
        _OP_LOCK.release()


def _install(zip_path: Path, version: str, expected_sha: str, stop) -> str:
    expected_sha = expected_sha.strip().lower()
    if not re.fullmatch(r"[0-9a-f]{64}", expected_sha):
        raise RuntimeError(T("контрольная сумма с сервера не похожа на SHA-256"))
    if _sha256(zip_path) != expected_sha:
        raise RuntimeError(T("архив не совпал с контрольной суммой — он повреждён или подменён; "
                             "ничего не установлено"))
    with zipfile.ZipFile(zip_path) as zf:
        names = []
        for info in zf.infolist():
            parts = info.filename.replace("\\", "/").lower().split("/")
            if parts[-2:] == ["bin", "ffmpeg.exe"]:
                if (len(parts) not in (2, 3) or any(p in ("", ".", "..") or ":" in p for p in parts)
                        or not 0 < info.file_size <= MAX_DOWNLOAD):
                    raise RuntimeError(T("в архиве не найден bin/ffmpeg.exe"))
                names.append(info)
        if len(names) != 1:
            raise RuntimeError(T("в архиве не найден bin/ffmpeg.exe"))
        if not re.fullmatch(r"[0-9]+(\.[0-9]+){0,3}", version):
            raise RuntimeError(T("непонятный ответ сервера: {text}", text=version[:40]))
        store_dir().mkdir(parents=True, exist_ok=True)
        # всё готовится в своей временной папке; включённый ffmpeg не трогается,
        # пока новый не прошёл проверку
        staging = Path(tempfile.mkdtemp(prefix=".staging-", dir=store_dir()))
        try:
            with zf.open(names[0]) as src, open(staging / "ffmpeg.exe", "wb") as dst:
                shutil.copyfileobj(src, dst, 1 << 20)
            _smoke(str(staging / "ffmpeg.exe"))
            if stop is not None and stop.is_set():
                raise InterruptedError(T("загрузка отменена"))
        except BaseException:
            shutil.rmtree(staging, ignore_errors=True)
            raise
    # включённая версия не трогается: новая ложится в свою папку, а переключает
    # их одна замена active.json; до неё сбой оставляет всё как было
    folder = store_dir() / f"ffmpeg-{version}"
    n = 1
    while folder.exists():                             # та же версия ещё раз
        n += 1
        folder = store_dir() / f"ffmpeg-{version}-{n}"
    try:
        os.replace(staging, folder)
    except BaseException:
        shutil.rmtree(staging, ignore_errors=True)
        raise
    exe = folder / "ffmpeg.exe"
    tmp = _active_file().with_suffix(".tmp")
    try:
        data = {"path": str(exe), "version": probe(str(exe))["version"], "sha256": _sha256(exe),
                "installed": time.strftime("%Y-%m-%d %H:%M"), "source": ZIP_URL}
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        if stop is not None and stop.is_set():
            raise InterruptedError(T("загрузка отменена"))
        os.replace(tmp, _active_file())
    except BaseException:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        shutil.rmtree(folder, ignore_errors=True)
        raise
    _probe_cache.clear()
    _remove_versions(keep=folder)                      # прошлые версии больше не нужны
    return str(exe)


def update_ffmpeg(progress=None, stop=None) -> str:
    """Скачать последний ffmpeg (essentials) с gyan.dev, проверить и включить.

    progress(получено_байт, всего_байт). stop — threading.Event для отмены.
    Возвращает путь к новому ffmpeg.exe. Ошибка — исключение, старый ffmpeg не тронут.
    """
    _take_lock()
    try:
        return _update(progress, stop)
    finally:
        _OP_LOCK.release()


def _update(progress, stop) -> str:
    version = latest_version()
    with _get(SHA_URL) as resp:
        fields = resp.read(200).decode("ascii", "replace").split()
        expected = fields[0] if fields else ""
        if not re.fullmatch(r"[0-9a-fA-F]{64}", expected):
            raise RuntimeError(T("контрольная сумма с сервера не похожа на SHA-256"))
    store_dir().mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=".download-", suffix=".zip.part", dir=store_dir())
    os.close(fd)
    zip_path = Path(name)
    try:
        with _get(ZIP_URL, timeout=60) as resp, open(zip_path, "wb") as out:
            total = int(resp.headers.get("Content-Length") or 0)
            if total > MAX_DOWNLOAD:
                raise RuntimeError(T("архив подозрительно большой — загрузка остановлена"))
            got = 0
            while True:
                if stop is not None and stop.is_set():
                    raise InterruptedError(T("загрузка отменена"))
                chunk = resp.read(1 << 16)
                if not chunk:
                    break
                got += len(chunk)
                if got > MAX_DOWNLOAD:
                    raise RuntimeError(T("архив подозрительно большой — загрузка остановлена"))
                out.write(chunk)
                if progress:
                    progress(got, total)
        if stop is not None and stop.is_set():
            raise InterruptedError(T("загрузка отменена"))
        return install_ffmpeg(zip_path, version, expected, stop=stop)
    finally:
        try:
            zip_path.unlink(missing_ok=True)
        except OSError:
            pass
