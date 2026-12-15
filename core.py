# -*- coding: utf-8 -*-
"""
Ядро конвертера «Converter Pro».

Умеет:
  1) картинки (png, jpg, webp, bmp, tiff, gif, ico, tga, ppm...) -> любой другой формат;
  2) PDF -> картинки (каждая страница отдельным файлом);
  3) картинки (и PDF) -> видео: mp4, mkv, avi, gif; 1 картинка = 1 кадр.

Интерфейса здесь нет: только функции, чтобы их можно было проверить отдельно.
"""
from __future__ import annotations

import io
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import warnings
from pathlib import Path

from PIL import Image, ImageOps

import codecs_tf
from i18n import T

# Защита от «бомб»: файл, который заявляет гигантский размер, съедает всю память.
# Предупреждение Pillow — выше 250 Мп (молчим), отказ — выше 500 Мп (≈1.5 ГБ в памяти).
Image.MAX_IMAGE_PIXELS = 250_000_000
warnings.simplefilter("ignore", Image.DecompressionBombWarning)
PDF_MAX_PIXELS = 100_000_000           # страница PDF не больше 100 Мп после растеризации

# HEIC/HEIF с iPhone: без библиотеки pillow-heif Pillow их не открывает
try:
    import pillow_heif                                   # noqa: WPS433

    pillow_heif.register_heif_opener()
    HEIF_OK = True
except Exception:                                        # noqa: BLE001
    HEIF_OK = False

# ---------------------------------------------------------------- форматы ---

IMAGE_EXTS = {
    ".jpg", ".jpeg", ".jfif", ".png", ".bmp", ".tif", ".tiff", ".webp",
    ".gif", ".apng", ".ico", ".tga", ".ppm", ".pgm", ".pbm", ".pnm", ".pcx", ".dds",
}
if HEIF_OK:                                        # фото с iPhone
    IMAGE_EXTS |= {".heic", ".heif", ".hif"}
PDF_EXTS = {".pdf"}
# RAW, EXR, JPEG XL, SVG… — Pillow их не читает; открываются через codecs_tf
# (ffmpeg или встроенная JPEG-копия RAW), иначе — понятное объяснение в журнале
EXTRA_EXTS = codecs_tf.EXTRA_SOURCE_EXTS | {".svg"}
SOURCE_EXTS = IMAGE_EXTS | PDF_EXTS | EXTRA_EXTS

TARGET_FORMATS = [
    "jpg", "png", "webp", "avif", "heic", "jp2", "tiff", "bmp", "gif", "ico",
    "pdf", "tga", "qoi", "pcx", "ppm", "pgm", "pbm", "xbm", "icns", "dds",
    "eps", "sgi",
]
VIDEO_FORMATS = ["mp4", "mkv", "mov", "webm", "mpg", "avi"]

# фиксированные частоты кадров (23.97 и 29.97 — «киношные»)
FPS_CHOICES = [10, 15, 20, 23.97, 24, 25, 29.97, 30, 60]
DEFAULT_FPS = 25

# битрейт видео, кбит/с; «Авто» — постоянное качество (crf)
BITRATES = ["Авто", 200, 512, 768, 1024, 1576, 1800, 2048, 3000,
            4000, 5000, 7000, 8000, 10000, 15000]
DEFAULT_BITRATE = 15000

_PIL_FORMAT = {
    "jpg": "JPEG", "jpeg": "JPEG", "png": "PNG", "webp": "WEBP",
    "bmp": "BMP", "tiff": "TIFF", "tif": "TIFF", "gif": "GIF",
    "ico": "ICO", "pdf": "PDF", "tga": "TGA", "ppm": "PPM",
    # добавлено в 1.5.0 — всё, что реально пишет Pillow
    "avif": "AVIF", "jp2": "JPEG2000", "j2k": "JPEG2000", "qoi": "QOI",
    "pcx": "PCX", "pgm": "PPM", "pbm": "PPM", "pnm": "PPM",
    "xbm": "XBM", "icns": "ICNS", "dds": "DDS", "eps": "EPS", "sgi": "SGI",
    "heic": "HEIF", "heif": "HEIF",       # фото с iPhone, с 1.9.0
}

# форматы, которые не умеют прозрачность -> подложка
_NO_ALPHA = {"jpg", "jpeg", "bmp", "pdf", "pcx", "eps", "pgm", "pbm", "xbm"}
QUALITY_FORMATS = {"jpg", "jpeg", "webp", "avif", "heic", "jp2", "j2k", "tiff"}
_QUALITY_FORMATS = QUALITY_FORMATS      # старое имя, чтобы ничего не отвалилось

# режим, в который надо перевести картинку перед сохранением
_MODES = {
    "pgm": "L",        # PGM — это оттенки серого (P5)
    "pbm": "1",        # PBM — только чёрное/белое (P4)
    "xbm": "1",        # XBM — монохромная маска
    "pcx": "P",        # PCX в Pillow пишется только палитровым
    "eps": "RGB",      # EPS в Pillow только RGB
}

RESOLUTIONS = {
    "720p (1280×720)": (1280, 720),
    "FullHD (1920×1080)": (1920, 1080),
    "2K (2560×1440)": (2560, 1440),
    "4K (3840×2160)": (3840, 2160),
    "Как есть (по первой картинке)": None,
}

FIT_MODES = {
    "Вписать целиком (с полями)": "contain",
    "Заполнить с обрезкой краёв": "cover",
    "Растянуть по размеру": "stretch",
}

# уменьшение картинок: длинная сторона не больше N пикселей (увеличения нет)
SIZE_CHOICES = {
    "как есть": None,
    "3840 px (4K)": 3840,
    "2560 px": 2560,
    "1920 px (FullHD)": 1920,
    "1600 px": 1600,
    "1280 px": 1280,
    "1024 px": 1024,
    "800 px": 800,
    "640 px": 640,
}

# сколько держится одна картинка в видео; 0 — один кадр (как раньше)
HOLD_CHOICES = {
    "1 кадр": 0,
    "0.5 с": 0.5,
    "1 с": 1,
    "2 с": 2,
    "3 с": 3,
    "5 с": 5,
    "10 с": 10,
}

# «киношные» частоты — точными дробями, как у NTSC
_EXACT_RATES = {23.97: "24000/1001", 29.97: "30000/1001"}

# многокадровые форматы: каждый кадр — отдельный файл / кадр видео.
# JPEG тут нарочно нет: Pillow открывает некоторые фото с телефонов как MPO
# с двумя кадрами (снимок + карта глубины), и это не «кадры» для человека.
MULTI_FRAME_FORMATS = {"GIF", "TIFF", "WEBP", "PNG"}

# куда можно вложить цветовой профиль и данные съёмки (по формату Pillow)
_ICC_FORMATS = {"JPEG", "PNG", "WEBP", "TIFF", "AVIF", "HEIF"}
_EXIF_FORMATS = {"JPEG", "PNG", "WEBP", "AVIF", "HEIF"}
_EXIF_ORIENTATION = 0x0112
_EXIF_GPS_IFD = 0x8825

# что считается «картинкой» при очистке папки результата
_CLEARABLE_EXTS = ({"." + f for f in TARGET_FORMATS} | IMAGE_EXTS | {".jpeg", ".tif"}) - PDF_EXTS


# --------------------------------------------------------------- служебное ---

class Cancelled(Exception):
    """Пользователь нажал «Отмена»."""


class Report:
    """Что получилось: сколько сделано, что пропущено и почему."""

    def __init__(self, out_dir: Path):
        self.out_dir = out_dir
        self.done = 0
        self.frames = 0
        self.skipped: list[tuple[str, str]] = []
        self.errors: list[tuple[str, str]] = []
        self.started = time.time()
        self.extra: list[str] = []

    @property
    def elapsed(self) -> float:
        return time.time() - self.started

    def skip(self, name: str, why: str) -> None:
        self.skipped.append((name, why))

    def error(self, name: str, why: str) -> None:
        self.errors.append((name, why))

    def summary(self) -> str:
        parts = [T("готово файлов: {n}", n=self.done)]
        if self.frames:
            parts.append(T("кадров: {n}", n=self.frames))
        if self.skipped:
            parts.append(T("пропущено: {n}", n=len(self.skipped)))
        if self.errors:
            parts.append(T("ошибок: {n}", n=len(self.errors)))
        parts.append(T("за {sec} с", sec=f"{self.elapsed:.1f}"))
        return ", ".join(parts)


def human_size(num: int) -> str:
    """«1 КБ», «1.5 КБ», «2.3 МБ» — без хвостового «.0»."""
    num = float(num)
    for unit in ("Б", "КБ", "МБ", "ГБ"):
        if num < 1024 or unit == "ГБ":
            if unit == "Б" or abs(num - round(num)) < 0.05:
                return f"{num:.0f} {T(unit)}"
            return f"{num:.1f} {T(unit)}"
        num /= 1024.0
    return f"{num:.1f} {T('ГБ')}"


def natural_key(text: str) -> list:
    """Ключ «по-человечески»: кадр_2 раньше кадр_10, регистр не важен."""
    return [int(part) if part.isdecimal() else part.casefold()
            for part in re.split(r"(\d+)", text)]


def list_sources(folder: str | Path, recursive: bool = False) -> list[Path]:
    """Все файлы в папке, которые программа умеет читать.

    Порядок «по-человечески» (кадр_2 раньше кадр_10); с подпапками — сначала
    по пути подпапки, потом по имени, чтобы кадры разных папок не перемешивались.
    """
    folder = Path(folder)
    if not folder.is_dir():
        return []
    it = folder.rglob("*") if recursive else folder.glob("*")
    files = [p for p in it if p.is_file() and p.suffix.lower() in SOURCE_EXTS]
    return sorted(files, key=lambda p: natural_key(p.relative_to(folder).as_posix()))


def _same_dir(a: Path, b: Path) -> bool:
    try:
        return Path(a).resolve() == Path(b).resolve()
    except OSError:
        return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


def holds_sources(folder: Path, files: list[Path]) -> bool:
    """True, если в папке лежит хоть один из исходных файлов.

    Так бывает, когда исходная папка сама называется как формат
    (C:\\Фото\\jpg → jpg): писать «рядом» значит писать в неё же.
    """
    return any(_same_dir(Path(f).parent, folder) for f in files)


def kind_of(path: Path) -> str:
    ext = path.suffix.lower()
    if ext in PDF_EXTS:
        return "PDF"
    return ext.lstrip(".").upper() or "?"


def plan_dir(source_dir: Path, name: str) -> Path:
    """Куда попадёт папка результата, если писать в существующую."""
    return Path(source_dir).parent / name


def unique_dir(parent: Path, name: str) -> Path:
    """Создать папку parent/name; если занята — name (1), name (2)..."""
    parent = Path(parent)
    parent.mkdir(parents=True, exist_ok=True)
    candidate = parent / name
    n = 1
    while candidate.exists():
        candidate = parent / f"{name} ({n})"
        n += 1
    candidate.mkdir(parents=True)
    return candidate


def _safe_stem(stem: str) -> str:
    stem = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", stem).strip(" .")
    return stem or "file"


# --------------------------------------------------------------- картинки ---

def _flatten(img: Image.Image, background=(255, 255, 255)) -> Image.Image:
    """Убрать прозрачность, положив картинку на белый фон."""
    if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
        base = Image.new("RGB", img.size, background)
        rgba = img.convert("RGBA")
        base.paste(rgba, mask=rgba.split()[-1])
        return base
    if img.mode not in ("RGB", "L"):
        return img.convert("RGB")
    return img


def _fit_mode(img: Image.Image, target: str) -> Image.Image:
    """Привести картинку к режиму, который понимает формат."""
    if target in _NO_ALPHA:
        img = _flatten(img)
    if img.mode in ("P", "CMYK", "I;16", "I", "F"):
        img = img.convert("RGB" if img.mode != "P" else "RGBA")
    want = _MODES.get(target)
    if want and img.mode != want:
        img = img.convert(want)
    return img


def _icc_space(icc: bytes | None) -> str:
    """Цветовое пространство профиля: 'RGB', 'CMYK', 'GRAY' или ''."""
    if not icc:
        return ""
    try:
        from PIL import ImageCms
        prof = ImageCms.ImageCmsProfile(io.BytesIO(icc))
        return prof.profile.xcolor_space.strip().upper()
    except Exception:                                  # noqa: BLE001
        return ""


def _to_srgb(img: Image.Image) -> Image.Image:
    """Перевести цвета в обычный sRGB по встроенному профилю (Display P3, CMYK…).

    Нужно там, где профиль нельзя вложить в результат (bmp, gif, видео):
    иначе цвета iPhone-снимков бледнеют, а CMYK-сканы уезжают в «кислоту».
    """
    icc = img.info.get("icc_profile")
    space = _icc_space(icc)
    if space not in ("RGB", "CMYK"):
        return img
    try:
        from PIL import ImageCms
        src = ImageCms.ImageCmsProfile(io.BytesIO(icc))
        dst = ImageCms.createProfile("sRGB")
        alpha = img.getchannel("A") if img.mode in ("RGBA", "LA") else None
        base = img.convert("CMYK" if space == "CMYK" else "RGB")
        out = ImageCms.profileToProfile(base, src, dst, outputMode="RGB")
        if out is None:
            return img
        if alpha is not None:
            out.putalpha(alpha)
        out.info = {k: v for k, v in img.info.items() if k != "icc_profile"}
        return out
    except Exception:                                  # noqa: BLE001
        return img


def _shrink(img: Image.Image, max_side: int | None) -> Image.Image:
    """Уменьшить так, чтобы длинная сторона была не больше max_side (не увеличивает)."""
    if not max_side or max(img.size) <= max_side:
        return img
    k = max_side / max(img.size)
    new = (max(1, round(img.width * k)), max(1, round(img.height * k)))
    info = dict(img.info)
    if img.mode not in ("RGB", "RGBA", "L", "LA"):
        img = img.convert("RGBA" if "transparency" in img.info or img.mode == "PA" else "RGB")
    out = img.resize(new, Image.LANCZOS)
    out.info.update({k: v for k, v in info.items() if k in ("icc_profile", "exif")})
    return out


def _exif_bytes(img: Image.Image) -> bytes | None:
    """Данные съёмки без поворота (картинка уже повёрнута) и без GPS."""
    try:
        exif = img.getexif()
    except Exception:                                  # noqa: BLE001
        return None
    if not exif:
        return None
    exif.pop(_EXIF_ORIENTATION, None)
    exif.pop(_EXIF_GPS_IFD, None)
    exif.pop(700, None)                               # XMP в каталоге EXIF
    try:
        return exif.tobytes()
    except Exception:                                  # noqa: BLE001
        return None


def _square_icon(img: Image.Image, limit: int = 256) -> Image.Image:
    """Вписать картинку в квадрат с прозрачными полями, не искажая пропорции."""
    w, h = img.size
    if not w or not h:
        return img
    side = max(1, min(limit, max(w, h)))
    scale = side / max(w, h)
    new = (max(1, round(w * scale)), max(1, round(h * scale)))
    small = img.convert("RGBA").resize(new, Image.LANCZOS)
    canvas = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    canvas.paste(small, ((side - new[0]) // 2, (side - new[1]) // 2), small)
    return canvas


def save_image(img: Image.Image, path: Path, target: str, quality: int = 90,
               keep_meta: bool = False, max_side: int | None = None, *, publish=None) -> None:
    """Сохранить картинку в нужном формате с разумными параметрами.

    Цветовой профиль переносится, если формат его держит; иначе цвета
    переводятся в sRGB. keep_meta=True — переносить данные съёмки (дата,
    камера), GPS вырезается всегда. max_side — уменьшить длинную сторону.
    Пишется во временный файл и подменяется в конце: при ошибке на диске
    не остаётся недописанного файла, а старый файл с тем же именем цел.
    """
    target = target.lower()
    fmt = _PIL_FORMAT.get(target, target.upper())
    exif = _exif_bytes(img) if keep_meta and fmt in _EXIF_FORMATS else None
    img.info.pop("xmp", None)                     # XMP может нести место съёмки — не переносим
    icc = img.info.get("icc_profile")
    space = _icc_space(icc)
    keep_icc = (fmt in _ICC_FORMATS and space == "RGB"
                and target not in _MODES and img.mode in ("RGB", "RGBA", "P"))
    if icc and not keep_icc:
        img = _to_srgb(img)
        icc = None
    img = _shrink(img, max_side)                   # после перевода цвета: CMYK не портится
    img = _fit_mode(img, target)
    kw: dict = {}
    if keep_icc and icc and img.mode in ("RGB", "RGBA"):
        kw["icc_profile"] = icc
    if exif:
        kw["exif"] = exif

    if fmt == "JPEG":
        kw.update(quality=quality, optimize=True, progressive=True, subsampling=0)
    elif fmt == "WEBP":
        kw.update(quality=quality, method=4)
    elif fmt == "AVIF":
        kw.update(quality=quality, speed=6)
    elif fmt == "HEIF":
        kw.update(quality=quality, exif=exif, xmp=None, metadata=[])  # HEIC/HEIF с iPhone
    elif fmt == "JPEG2000":
        # у JP2 «качество» — это степень сжатия (rate); меньше — лучше
        kw.update(quality_mode="rates", quality_layers=[max(1, (100 - quality) // 3 + 1)],
                  irreversible=True)
    elif fmt == "PNG":
        kw.update(optimize=True)
    elif fmt == "TIFF":
        if quality < 100:
            kw.update(compression="jpeg", quality=quality)
        else:
            kw.update(compression="tiff_lzw")
    elif fmt == "GIF":
        img = img.convert("P", palette=Image.ADAPTIVE, colors=256)
    elif fmt == "ICO":
        img = _square_icon(img)                        # квадрат с полями, без искажений
    elif fmt == "PDF":
        img = _flatten(img)
        kw.update(resolution=150.0)

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".~part-", suffix=path.suffix,
                                     delete=False) as part:
        tmp = Path(part.name)
    try:
        img.save(tmp, format=fmt, **kw)
        (publish or os.replace)(tmp, path)
    except BaseException:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def _pdf_dpi(page, dpi: int) -> float:
    """dpi для страницы, чтобы она не вышла больше PDF_MAX_PIXELS."""
    w_in, h_in = page.rect.width / 72.0, page.rect.height / 72.0
    if w_in <= 0 or h_in <= 0:
        return dpi
    if (w_in * dpi) * (h_in * dpi) <= PDF_MAX_PIXELS:
        return dpi
    return math.sqrt(PDF_MAX_PIXELS / (w_in * h_in))


def _pdf_pages(path: Path, dpi: int = 200):
    """Отдать страницы PDF как картинки PIL (огромные страницы — с меньшим dpi)."""
    import pymupdf  # noqa: WPS433  (PyMuPDF)
    with pymupdf.open(str(path)) as doc:
        for page in doc:
            scale = _pdf_dpi(page, dpi) / 72.0
            matrix = pymupdf.Matrix(scale, scale)
            bounds = (page.rect * matrix).irect
            while bounds.width * bounds.height > PDF_MAX_PIXELS:
                scale *= min(0.999, math.sqrt(PDF_MAX_PIXELS / (bounds.width * bounds.height)))
                matrix = pymupdf.Matrix(scale, scale)
                bounds = (page.rect * matrix).irect
            pix = page.get_pixmap(matrix=matrix)
            yield Image.frombytes("RGB", (pix.width, pix.height), pix.samples)


def _open_frames(src: Path):
    """Картинки из файла: кадры GIF/TIFF/WEBP/APNG по очереди, повёрнутые по EXIF.

    Для обычной картинки — один кадр. Возвращает (кадр, всего_кадров).
    Файл, который Pillow не понимает (RAW, EXR, JPEG XL…), открывается через
    codecs_tf; пометка об этом — в frame.info["tf_note"].
    """
    img = None
    if Path(src).suffix.lower() not in codecs_tf.RAW_EXTS:   # RAW Pillow откроет как
        try:                                                 # TIFF-миниатюру — не надо
            img = Image.open(src)
        except Image.UnidentifiedImageError:
            img = None
    if img is None:
        frame, note = codecs_tf.open_fallback(Path(src))
        try:
            frame = ImageOps.exif_transpose(frame) or frame
        except Exception:                          # noqa: BLE001
            pass
        frame.info["tf_note"] = note
        yield frame, 1
        return
    with img:
        n = getattr(img, "n_frames", 1) if img.format in MULTI_FRAME_FORMATS else 1
        for i in range(max(1, n)):
            if n > 1:
                img.seek(i)
            img.load()
            frame = img.copy()
            if i == 0:
                frame.info.setdefault("icc_profile", img.info.get("icc_profile"))
            try:
                frame = ImageOps.exif_transpose(frame) or frame
            except Exception:                          # noqa: BLE001
                pass
            if frame.info.get("icc_profile") is None:
                frame.info.pop("icc_profile", None)
            yield frame, n


def _pdf_page_count(path: Path) -> int:
    import pymupdf
    with pymupdf.open(str(path)) as doc:
        return doc.page_count


def convert_images(
    files: list[Path],
    target: str,
    quality: int = 90,
    dpi: int = 200,
    progress=None,
    stop=None,
    out_dir: Path | None = None,
    source_dir: Path | None = None,
    overwrite: bool = False,
    clear: bool = False,
    keep_meta: bool = False,
    max_side: int | None = None,
) -> Report:
    """Конвертировать список файлов в формат target.

    overwrite=True — писать в существующую папку формата (файлы с теми же
    именами заменяются). clear=True — перед записью удалить из неё старые
    картинки, чтобы результат содержал только новое. Иначе создаётся папка
    jpg (1), jpg (2)…

    Папка результата — РЯДОМ с исходной (сестра), называется как формат:
    C:\\Фото\\Снимки  ->  C:\\Фото\\jpg

    Защита: в папку, где лежат сами исходники, программа не пишет никогда
    (это случается, когда исходная папка уже называется «jpg») — вместо неё
    берётся новая jpg (1), и ничего не очищается.
    """
    target = target.lower()
    if not files:
        raise ValueError(T("Не выбран ни один файл"))
    files = [Path(f) for f in files]
    first = files[0]
    src_dir = Path(source_dir) if source_dir else first.parent
    report = Report(out_dir or Path("."))
    if out_dir is None and overwrite:
        out_dir = plan_dir(src_dir, target)
    elif out_dir is not None:
        out_dir = Path(out_dir)
    if out_dir is not None and (holds_sources(out_dir, files) or _same_dir(out_dir, src_dir)):
        report.extra.append(T("папка «{name}» — это исходная папка; чтобы не затереть исходники, результат пишется в новую", name=out_dir.name))
        out_dir = None
        overwrite = clear = False
    if out_dir is None:
        out_dir = unique_dir(src_dir.parent, target)
    else:
        out_dir.mkdir(parents=True, exist_ok=True)
    report.out_dir = out_dir

    if clear:
        removed = kept = 0
        for old in out_dir.iterdir():
            if not old.is_file():
                continue
            if old.suffix.lower() not in _CLEARABLE_EXTS:
                kept += 1                          # не картинка — не наша, не трогаем
                continue
            try:
                with Image.open(old) as image:
                    image.verify()
            except Exception:                      # noqa: BLE001
                kept += 1
                continue
            try:
                old.unlink()
                removed += 1
            except OSError:
                pass
        msg = T("папка очищена, удалено картинок: {n}", n=removed)
        if kept:
            msg += T("; других файлов не тронуто: {n}", n=kept)
        report.extra.append(msg)

    total = len(files)
    used_names: set[str] = set()

    def check_stop() -> None:
        if stop is not None and stop.is_set():
            raise Cancelled()

    for idx, src in enumerate(files, 1):
        check_stop()
        try:
            if src.suffix.lower() in PDF_EXTS:
                n_pages = _pdf_page_count(src)
                for page_no, page_img in enumerate(_pdf_pages(src, dpi=dpi), 1):
                    check_stop()
                    stem = _safe_stem(src.stem)
                    name = f"{stem}{T('_стр')}{page_no:02d}.{target}"
                    name = _dedupe(name, used_names)
                    save_image(page_img, out_dir / name, target, quality,
                               max_side=max_side)
                    used_names.add(name)
                    report.done += 1
                    report.frames += 1
                report.extra.append(T("{name}: {n} стр.", name=src.name, n=n_pages))
            else:
                n_frames = 1
                for k, (frame, n_frames) in enumerate(_open_frames(src), 1):
                    check_stop()
                    stem = _safe_stem(src.stem)
                    if n_frames > 1:
                        stem = f"{stem}{T('_кадр')}{k:0{max(2, len(str(n_frames)))}d}"
                    name = _dedupe(f"{stem}.{target}", used_names)
                    save_image(frame, out_dir / name, target, quality,
                               keep_meta=keep_meta, max_side=max_side)
                    used_names.add(name)
                    report.done += 1
                    if frame.info.get("tf_note"):
                        report.extra.append(f"{src.name}: {frame.info['tf_note']}")
                if n_frames > 1:
                    report.extra.append(T("{name}: кадров {n}, каждый — отдельным файлом",
                                          name=src.name, n=n_frames))
        except Cancelled:
            raise
        except Exception as exc:                      # noqa: BLE001
            report.error(src.name, _short_error(exc))
        if progress:
            progress(idx, total, src.name)
    return report


def _dedupe(name: str, used: set[str]) -> str:
    if name.lower() not in {u.lower() for u in used}:
        return name
    p = Path(name)
    n = 1
    while True:
        cand = f"{p.stem} ({n}){p.suffix}"
        if cand.lower() not in {u.lower() for u in used}:
            return cand
        n += 1


# частые ошибки Pillow/системы — по-русски, чтобы журнал был понятен
_ERROR_RU = (
    ("decompression bomb", "картинка слишком большая (больше 500 мегапикселей) — "
                           "пропущена, чтобы программа не зависла"),
    ("cannot identify image file", "не удаётся распознать файл как картинку"),
    ("image file is truncated", "файл картинки обрезан (недокачан)"),
    ("truncated file read", "файл картинки обрезан (недокачан)"),
    ("cannot write mode", "этот формат не поддерживает такой режим цвета"),
    ("unsupported", "формат не поддерживается"),
    ("no such file or directory", "файл не найден"),
    ("permission denied", "нет прав на файл"),
    ("cannot open", "не удаётся открыть файл"),
    ("decoder", "ошибка декодера картинки"),
    ("not enough memory", "не хватило памяти на такую картинку"),
    ("no space left", "на диске нет места"),
)


def _short_error(exc: BaseException) -> str:
    """Короткое объяснение ошибки: по-русски для частых случаев Pillow."""
    if isinstance(exc, codecs_tf.UnknownFormat):
        return str(exc)
    text = str(exc).strip() or exc.__class__.__name__
    first = text.splitlines()[0][:200]
    low = first.lower()
    for needle, ru in _ERROR_RU:
        if needle in low:
            return T(ru)
    return first


# ------------------------------------------------------------------ видео ---

# В Windows файл называется ffmpeg.exe, в Linux — ffmpeg. Имя нужно и при сборке
# (что класть внутрь), и при поиске, и тестам.
FFMPEG_NAME = "ffmpeg.exe" if os.name == "nt" else "ffmpeg"


def find_ffmpeg() -> str | None:
    """Найти ffmpeg: скачанный в «Кодеки…», внутри сборки, рядом, в пакете, в PATH."""
    fresh = codecs_tf.active_ffmpeg()                  # прошёл проверку при установке
    if fresh:
        return fresh
    return bundled_ffmpeg()


def bundled_ffmpeg() -> str | None:
    """ffmpeg, который идёт с программой (запасной для скачанного)."""
    cands: list[Path] = []
    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            exe = Path(meipass) / FFMPEG_NAME
            return str(exe) if exe.is_file() else None
        return None
    here = Path(__file__).resolve().parent
    cands += [here / FFMPEG_NAME, here / "bin" / FFMPEG_NAME]
    for c in cands:
        if c.is_file():
            return str(c)
    try:
        import imageio_ffmpeg
        exe = imageio_ffmpeg.get_ffmpeg_exe()
        if exe and Path(exe).is_file():
            return str(exe)
    except Exception:                                  # noqa: BLE001
        pass
    return shutil.which("ffmpeg")


def _prepare_frame(img: Image.Image, size: tuple[int, int], fit: str) -> Image.Image:
    """Кадр ровно size, с полями / обрезкой / растяжением."""
    W, H = size
    img = img.convert("RGB")
    if img.size == (W, H):
        return img
    if fit == "stretch":
        return img.resize((W, H), Image.LANCZOS)
    sw, sh = img.size
    if sw <= 0 or sh <= 0:
        return Image.new("RGB", (W, H), (0, 0, 0))
    if fit == "cover":
        k = max(W / sw, H / sh)
    else:
        k = min(W / sw, H / sh)
    nw, nh = max(1, round(sw * k)), max(1, round(sh * k))
    im2 = img.resize((nw, nh), Image.LANCZOS)
    if fit == "cover":
        left, top = max(0, (nw - W) // 2), max(0, (nh - H) // 2)
        return im2.crop((left, top, left + W, top + H))
    canvas = Image.new("RGB", (W, H), (0, 0, 0))
    canvas.paste(im2, ((W - nw) // 2, (H - nh) // 2))
    return canvas


def _iter_source_images(path: Path, dpi: int = 150):
    """Картинки из файла: все кадры (GIF/TIFF…) или все страницы PDF.

    Фото повёрнуты по EXIF, цвета переведены в sRGB — для видео.
    """
    if path.suffix.lower() in PDF_EXTS:
        for page_img in _pdf_pages(path, dpi=dpi):
            yield page_img
    else:
        for frame, _n in _open_frames(path):
            yield _to_srgb(frame)


def _count_images(path: Path) -> int:
    """Сколько картинок даст файл: страницы PDF или кадры GIF/TIFF."""
    if path.suffix.lower() in PDF_EXTS:
        return _pdf_page_count(path)
    if path.suffix.lower() in EXTRA_EXTS:
        return 1
    try:
        img = Image.open(path)
    except Image.UnidentifiedImageError:
        return 1                                   # откроется запасным путём
    with img:
        if img.format in MULTI_FRAME_FORMATS:
            return max(1, getattr(img, "n_frames", 1))
    return 1


def unique_path(folder: Path, stem: str, ext: str) -> Path:
    """Свободное имя в папке: снимок.png, снимок_2.png, снимок_3.png…"""
    folder = Path(folder)
    candidate = folder / f"{stem}.{ext}"
    n = 1
    while candidate.exists():
        n += 1
        candidate = folder / f"{stem}_{n}.{ext}"
    return candidate


def _key(path: Path) -> str:
    try:
        return os.path.normcase(str(Path(path).resolve()))
    except OSError:
        return os.path.normcase(os.path.abspath(path))


class _LiveGuard:
    """Файлы, которые нельзя затирать: пачка плюс всё, что бросили позже."""

    def __init__(self, paths=()) -> None:
        self.keys = {_key(p) for p in paths}
        self.lock = threading.Lock()


def convert_one(src: str | Path, target: str, quality: int = 90, dpi: int = 200,
                overwrite: bool = False, keep_meta: bool = False,
                max_side: int | None = None, protect=(),
                brackets: bool = False,
                forbid_source_overwrite: bool = False) -> list[Path]:
    """Сконвертировать ОДИН файл и положить результат рядом с ним.

    photo.heic -> photo.jpg в той же папке.
    PDF -> photo_стр01.jpg, photo_стр02.jpg… рядом с PDF.
    Анимированный GIF / многостраничный TIFF -> photo_кадр01.jpg, …

    Имя занято — добавляем _2 (кроме overwrite=True). Исходный файл не
    затирается никогда: при jpg -> jpg даже с overwrite создаётся photo_2.jpg.
    protect — другие файлы этой же пачки: их тоже не затираем даже с overwrite
    (бросили photo.png и photo.jpg — оригинал photo.jpg останется целым).
    brackets=True — при занятом имени добавлять (1), (2)… вместо _2, _3…
    forbid_source_overwrite=True — попытка заменить исходный файл (или файл
    этой же пачки) с включённым overwrite даёт сообщение и отказ.
    """
    target = target.lower()
    if target not in TARGET_FORMATS:
        raise ValueError(T("Неизвестный формат: {fmt}", fmt=target))
    src = Path(src)
    if not src.is_file():
        raise FileNotFoundError(T("файл не найден: {name}", name=src.name))

    folder = src.parent
    guard = protect if isinstance(protect, _LiveGuard) else _LiveGuard(protect)
    with guard.lock:
        guard.keys.add(_key(src))
    guarded = guard.keys

    def dest_for(stem: str) -> Path:
        safe = _safe_stem(stem)
        path = folder / f"{safe}.{target}"
        if overwrite and _key(path) not in guarded:
            return path
        if overwrite and forbid_source_overwrite and _key(path) in guarded:
            raise ValueError(T("Вы пытаетесь перезаписать исходный файл — выберите другой формат"))
        if _key(path) in guarded or path.exists():
            n = 1
            while True:
                name = f"{safe} ({n})" if brackets else f"{safe}_{n + 1}"
                cand = folder / f"{name}.{target}"
                if not cand.exists() and _key(cand) not in guarded:
                    return cand
                n += 1
        return path

    made: list[Path] = []

    def publish(tmp: Path, path: Path) -> None:
        with guard.lock:
            dest = dest_for(path.stem)
            os.replace(tmp, dest)
            made.append(dest)

    if src.suffix.lower() in PDF_EXTS:
        for page_no, page_img in enumerate(_pdf_pages(src, dpi=dpi), 1):
            path = folder / f"{src.stem}{T('_стр')}{page_no:02d}.{target}"
            save_image(page_img, path, target, quality, max_side=max_side, publish=publish)
        return made

    for k, (frame, n_frames) in enumerate(_open_frames(src), 1):
        stem = src.stem
        if n_frames > 1:
            stem = f"{stem}{T('_кадр')}{k:0{max(2, len(str(n_frames)))}d}"
        path = folder / f"{stem}.{target}"
        save_image(frame, path, target, quality, keep_meta=keep_meta, max_side=max_side,
                   publish=publish)
    return made


def _first_size(files: list[Path], fit_size, dpi: int = 150) -> tuple[int, int]:
    if fit_size:
        return _even(fit_size)
    for src in files:
        for img in _iter_source_images(src, dpi=dpi):
            return _even(img.size)
    return (1920, 1080)


def _even(size: tuple[int, int]) -> tuple[int, int]:
    """ffmpeg с H.264 требует чётные стороны."""
    return (max(2, size[0] // 2 * 2), max(2, size[1] // 2 * 2))


def _ffmpeg_cmd(ff: str, fmt: str, size: tuple[int, int], fps: float,
                out: Path, bitrate: int | None = None) -> list[str]:
    """Команда ffmpeg: кадры идут с stdin, видео пишется в out.

    bitrate=None — постоянное качество (crf), иначе заданный битрейт в кбит/с.
    """
    W, H = size
    rate = _EXACT_RATES.get(round(float(fps), 2), f"{fps:g}")
    cmd = [ff, "-y", "-hide_banner", "-loglevel", "error",
           "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{W}x{H}", "-r", rate, "-i", "-"]
    br = f"{int(bitrate)}k" if bitrate else None
    cap = f"{int(bitrate) * 2}k" if bitrate else None

    if fmt == "avi":                                   # понимают старые плееры
        codec = ["-c:v", "mpeg4"] + (["-b:v", br] if br else ["-q:v", "3"])
        return cmd + ["-an", *codec, str(out)]

    if fmt == "mpg":                                   # MPEG-2, как в DVD
        codec = (["-c:v", "mpeg2video", "-b:v", br, "-maxrate", br, "-bufsize", cap]
                 if br else ["-c:v", "mpeg2video", "-q:v", "3"])
        return cmd + ["-an", *codec, "-pix_fmt", "yuv420p", str(out)]

    if fmt == "webm":                                  # VP9 — открытый, для браузера
        codec = (["-c:v", "libvpx-vp9", "-b:v", br, "-row-mt", "1"]
                 if br else ["-c:v", "libvpx-vp9", "-crf", "32", "-b:v", "0",
                             "-row-mt", "1"])
        return cmd + ["-an", *codec, "-pix_fmt", "yuv420p", str(out)]

    # mp4, mkv, mov — H.264
    codec = (["-c:v", "libx264", "-preset", "medium", "-b:v", br,
              "-maxrate", br, "-bufsize", cap]
             if br else ["-c:v", "libx264", "-preset", "medium", "-crf", "20"])
    extra = ["-movflags", "+faststart"] if fmt in ("mp4", "mov") else []
    return cmd + ["-an", *codec, "-pix_fmt", "yuv420p", *extra, str(out)]


def _run_ffmpeg(cmd: list[str], frames_iter, stop=None) -> None:
    """Отдать кадры в ffmpeg через stdin и дождаться результата."""
    err_file = tempfile.TemporaryFile()
    flags = 0
    if os.name == "nt":
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                            stderr=err_file, creationflags=flags)
    try:
        for frame in frames_iter:
            if stop is not None and stop.is_set():
                proc.kill()
                raise Cancelled()
            try:
                proc.stdin.write(frame)
            except (BrokenPipeError, OSError):
                break
    finally:
        try:
            proc.stdin.close()
        except Exception:                              # noqa: BLE001
            pass
        rc = proc.wait()
    if rc != 0:
        err_file.seek(0)
        msg = err_file.read().decode("utf-8", "replace").strip().splitlines()
        err_file.close()
        raise RuntimeError("ffmpeg: " + " | ".join(msg[-3:]) if msg else T("ffmpeg: код {rc}", rc=rc))
    err_file.close()


def make_video(
    files: list[Path],
    fmt: str,
    size: tuple[int, int] | None = None,
    fps: float = DEFAULT_FPS,
    fit: str = "contain",
    bitrate: int | None = None,
    dpi: int = 150,
    progress=None,
    stop=None,
    out_path: Path | None = None,
    source_dir: Path | None = None,
    overwrite: bool = False,
    hold: float = 0,
) -> Report:
    """Собрать видео из картинок: 1 картинка = 1 кадр (hold=0)
    или каждая картинка держится hold секунд (слайд-шоу).

    Папка результата — рядом с исходной: C:\\Фото\\Снимки -> C:\\Фото\\mp4\\Снимки.mp4
    Видео пишется во временный файл и получает настоящее имя только после
    успеха: при отмене или ошибке недописанный файл удаляется, а прежний
    файл с тем же именем остаётся целым.
    """
    fmt = fmt.lower()
    if fmt not in VIDEO_FORMATS:
        raise ValueError(T("Неизвестный формат видео: {fmt}", fmt=fmt))
    if not files:
        raise ValueError(T("Не выбран ни один файл"))
    ff = find_ffmpeg()
    if not ff:
        raise RuntimeError(T("не найден ffmpeg"))
    ok, enc = codecs_tf.video_encoder_ok(fmt, ff)
    if not ok:
        raise RuntimeError(T("в ffmpeg нет кодировщика {enc} для {fmt} — откройте «Кодеки…»",
                             enc=enc, fmt=fmt))

    first = Path(files[0])
    src_dir = Path(source_dir) if source_dir else first.parent
    report = Report(Path("."))
    if out_path is None and overwrite:
        out_dir = plan_dir(src_dir, fmt)
        out_dir.mkdir(parents=True, exist_ok=True)
        out_path = out_dir / f"{_safe_stem(src_dir.name) or 'video'}.{fmt}"
    elif out_path is None:
        out_dir = unique_dir(src_dir.parent, fmt)
        out_path = out_dir / f"{_safe_stem(src_dir.name) or 'video'}.{fmt}"
    else:
        out_path = Path(out_path)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_dir = out_path.parent
    report.out_dir = out_dir

    size = _first_size(files, size, dpi=dpi)
    hold = max(0.0, float(hold or 0))
    report.extra.append(
        T("размер кадра: {w}×{h}, к/с: {fps}, битрейт: {br}", w=size[0], h=size[1],
          fps=f"{fps:g}", br=T("{br} кбит/с", br=bitrate) if bitrate else T("авто"))
        + (T(", картинка держится {hold} с", hold=f"{hold:g}") if hold else ""))

    # сколько картинок всего (для прогресса): страницы PDF и кадры GIF тоже
    total_images = 0
    for src in files:
        try:
            total_images += _count_images(src)
        except Exception:                              # noqa: BLE001
            total_images += 1

    state = {"n": 0, "img": 0}
    broken: list[tuple[str, str]] = []

    def repeats(k: int) -> int:
        """Сколько кадров видео занимает k-я картинка (без накопления ошибки)."""
        if not hold:
            return 1
        return max(1, round((k + 1) * hold * fps) - round(k * hold * fps))

    def frames():
        for src in files:
            if stop is not None and stop.is_set():
                raise Cancelled()
            try:
                for img in _iter_source_images(src, dpi=dpi):
                    data = _prepare_frame(img, size, fit).tobytes()
                    for _ in range(repeats(state["img"])):
                        state["n"] += 1
                        yield data
                        if stop is not None and stop.is_set():
                            raise Cancelled()
                    state["img"] += 1
                    if progress and (state["img"] % 5 == 0 or state["img"] == total_images
                                     or hold):
                        progress(state["img"], total_images, src.name)
            except Cancelled:
                raise
            except Exception as exc:                   # noqa: BLE001
                broken.append((src.name, _short_error(exc)))

    with tempfile.NamedTemporaryFile(dir=out_dir, prefix=".~part-", suffix=out_path.suffix,
                                     delete=False) as part:
        tmp = Path(part.name)
    try:
        _run_ffmpeg(_ffmpeg_cmd(ff, fmt, size, fps, tmp, bitrate), frames(), stop)
        if stop is not None and stop.is_set():   # «Отмена» в последний момент
            raise Cancelled()
        if state["n"] == 0:
            raise RuntimeError(T("ни одна картинка не прочиталась — видео не создано"))
        os.replace(tmp, out_path)
    except BaseException:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        raise

    report.frames = state["n"]
    report.done = 1
    for name, why in broken:
        report.error(name, why)
    if progress:
        progress(total_images, total_images, out_path.name)
    return report


def video_info(path: Path) -> str:
    """Короткая справка о готовом файле: размер, разрешение, к/с."""
    try:
        size = human_size(Path(path).stat().st_size)
    except OSError:
        size = "?"
    return f"{Path(path).name} — {size}"
