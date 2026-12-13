# -*- coding: utf-8 -*-
"""Логотип TransFormator.

Значок — монограмма «TF» на синей шестерёнке.
Анимация (окно «Справка») — три символа по кругу:
    картинка (графический файл) -> шестерёнка (конвертация) -> кинолента (видео)

Windows не умеет анимировать значки на рабочем столе, поэтому «живой» морф
показывается внутри программы, а значок — его итоговый узнаваемый вид.
"""
from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ACCENT = (232, 128, 42)          # оранжевый, как всё оформление
ACCENT_DARK = (201, 106, 26)
WHITE = (255, 255, 255)
FILM = (201, 106, 26)            # лента чуть темнее, чтобы отличалась в морфе


def _font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    # Windows: Segoe UI / Arial; Linux: DejaVu Sans (есть в любом Ubuntu).
    names = ("segoeuib.ttf", "arialbd.ttf", "segoeui.ttf",
             "DejaVuSans-Bold.ttf", "DejaVuSans.ttf")
    for name in names:
        for folder in (Path("C:/Windows/Fonts"), None):
            try:
                path = name if folder is None else folder / name
                return ImageFont.truetype(str(path), size)
            except OSError:
                continue
    return ImageFont.load_default()


# ------------------------------------------------------------- геометрия ---

def gear_polygon(cx: float, cy: float, r: float, teeth: int = 10,
                 phase: float = 0.0) -> list[tuple[float, float]]:
    """Точки контура шестерёнки (зубцы + впадины)."""
    tooth_h = r * 0.20
    step = 2 * math.pi / teeth
    pts: list[tuple[float, float]] = []
    for i in range(teeth):
        a = phase + i * step
        # зуб: две точки на внешнем радиусе
        pts.append((cx + (r + tooth_h) * math.cos(a - step * 0.22),
                    cy + (r + tooth_h) * math.sin(a - step * 0.22)))
        pts.append((cx + (r + tooth_h) * math.cos(a + step * 0.22),
                    cy + (r + tooth_h) * math.sin(a + step * 0.22)))
        # впадина: две точки на теле
        pts.append((cx + r * 0.93 * math.cos(a + step * 0.36),
                    cy + r * 0.93 * math.sin(a + step * 0.36)))
        pts.append((cx + r * 0.93 * math.cos(a + step * 0.64),
                    cy + r * 0.93 * math.sin(a + step * 0.64)))
    return pts


def draw_gear(d: ImageDraw.ImageDraw, cx: float, cy: float, r: float,
              teeth: int = 10, color=WHITE, width: int = 0,
              hole: float = 0.0, phase: float = 0.0) -> None:
    """Шестерёнка заливкой (width=0) или контуром."""
    pts = gear_polygon(cx, cy, r, teeth, phase)
    if width:
        d.polygon(pts, outline=color, width=width)
    else:
        d.polygon(pts, fill=color)
    if hole:
        h = r * hole
        if width:
            d.ellipse([cx - h, cy - h, cx + h, cy + h], outline=color, width=width)
        else:
            d.ellipse([cx - h, cy - h, cx + h, cy + h], fill=(0, 0, 0, 0))


def draw_picture(d: ImageDraw.ImageDraw, box, color=ACCENT, width: int = 0,
                 alpha: int = 255) -> None:
    """Символ графического файла: рамка, солнце и две горы."""
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    r = min(w, h) * 0.14
    col = tuple(color) + (alpha,) if len(color) == 3 else color
    d.rounded_rectangle([x0, y0, x1, y1], radius=r,
                        outline=col, width=max(2, int(w * 0.07)))
    sun_r = min(w, h) * 0.11
    d.ellipse([x0 + w * 0.20 - sun_r, y0 + h * 0.24 - sun_r,
               x0 + w * 0.20 + sun_r, y0 + h * 0.24 + sun_r], fill=col)
    d.polygon([(x0 + w * 0.10, y1 - h * 0.14),
               (x0 + w * 0.40, y1 - h * 0.52),
               (x0 + w * 0.62, y1 - h * 0.14)], fill=col)
    d.polygon([(x0 + w * 0.52, y1 - h * 0.14),
               (x0 + w * 0.74, y1 - h * 0.42),
               (x0 + w * 0.90, y1 - h * 0.14)], fill=col)


def draw_film(d: ImageDraw.ImageDraw, box, color=FILM, holes=4,
              hole_color=WHITE, radius_ratio: float = 0.10,
              hole_ratio: float = 0.10, frame_line: bool = True) -> None:
    """Кинолента: прямоугольник с дырками по краям и рамкой кадра."""
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    r = min(w, h) * radius_ratio
    d.rounded_rectangle([x0, y0, x1, y1], radius=r, fill=color)
    hw = max(1, int(w * hole_ratio))
    hh = hw * 1.25
    gap = (h - holes * hh) / (holes + 1)
    for i in range(holes):
        cy = y0 + gap * (i + 1) + hh * i + hh / 2
        for cx in (x0 + hw * 1.1, x1 - hw * 2.1):
            d.rounded_rectangle([cx, cy - hh / 2, cx + hw, cy + hh / 2],
                                radius=hw * 0.35, fill=hole_color)
    if frame_line:
        inset_x = hw * 4.0
        d.rounded_rectangle([x0 + inset_x, y0 + h * 0.12, x1 - inset_x, y1 - h * 0.12],
                            radius=r * 0.7, outline=hole_color,
                            width=max(1, int(w * 0.02)))


# --------------------------------------------------------------- значок ---

def _gradient(size: int) -> Image.Image:
    """Синяя плашка с мягким градиентом (сверху светлее)."""
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    for y in range(size):
        k = y / max(1, size - 1)
        col = tuple(int(ACCENT[i] * (1 - k * 0.40) + ACCENT_DARK[i] * k * 0.40)
                    for i in range(3))
        d.line([(0, y), (size, y)], fill=col + (255,))
    return img


def make_icon(size: int) -> Image.Image:
    """Значок «TF» на оранжевой плашке (шестерёнке) с белой полоской киноленты.

    Рисуется в 4 раза крупнее и уменьшается — так края получаются гладкими.
    Разные рисунки под размеры, иначе в мелком размере получается «каша»:
        ≤20 px — скруглённый квадрат с «TF» (шестерёнка там не читается);
        24–39  — шестерёнка покрупнее, «TF» без полоски;
        ≥40    — шестерёнка, «TF» и белая полоска киноленты с дырками.
    """
    S = 4
    n = size * S
    teeth = 6 if size <= 24 else (8 if size <= 64 else 10)
    square = size <= 20                                  # самый мелкий размер
    body = 0.36 if size >= 40 else 0.44
    img = _gradient(n)

    mask = Image.new("L", (n, n), 0)
    md = ImageDraw.Draw(mask)
    if square:
        md.rounded_rectangle([n * 0.04, n * 0.04, n * 0.96, n * 0.96],
                             radius=n * 0.22, fill=255)
    else:
        md.polygon(gear_polygon(n / 2, n / 2, n * body, teeth,
                                phase=math.pi / teeth), fill=255)
    img.putalpha(mask)

    d = ImageDraw.Draw(img)
    tf_size = 0.52 if size <= 32 else 0.40
    f = _font(int(n * tf_size))
    box = d.textbbox((0, 0), "TF", font=f)
    tw, th = box[2] - box[0], box[3] - box[1]
    shift = 0.0 if square else (0.02 if size < 40 else 0.075)
    d.text(((n - tw) / 2 - box[0], (n - th) / 2 - box[1] - n * shift),
           "TF", font=f, fill=WHITE)

    # белая полоска-кинолента снизу — только там, где её видно
    if size >= 40:
        h = n * 0.080
        top = n * 0.705
        x0, x1 = n * 0.300, n * 0.700
        d.rounded_rectangle([x0, top, x1, top + h], radius=h * 0.5, fill=WHITE)
        hole_w = (x1 - x0) * 0.10
        for k in (0.22, 0.5, 0.78):
            cxh = x0 + (x1 - x0) * k
            d.rounded_rectangle([cxh - hole_w / 2, top + h * 0.24,
                                 cxh + hole_w / 2, top + h * 0.76],
                                radius=hole_w * 0.35, fill=ACCENT)

    img.putalpha(mask)
    return img.resize((size, size), Image.LANCZOS)


# ---------------------------------------------------------------- морф ---

def _shape(kind: str, size: int, k: float) -> Image.Image:
    """Один символ логотипа. k — насколько он «проявлен» (0..1)."""
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    alpha = int(255 * max(0.0, min(1.0, k)))
    if alpha <= 0:
        return img
    scale = 0.82 + 0.18 * min(1.0, k)                  # входящий чуть подрастает
    cx = cy = size / 2
    if kind == "picture":
        side = size * 0.62 * scale
        draw_picture(d, [cx - side / 2, cy - side / 2 * 0.92,
                         cx + side / 2, cy + side / 2 * 0.92],
                     color=ACCENT, alpha=alpha)
    elif kind == "gear":
        r = size * 0.30 * scale
        draw_gear(d, cx, cy, r, teeth=10, color=ACCENT + (alpha,),
                  hole=0.42, phase=(1 - k) * math.pi / 8)
    else:                                              # film
        w = size * 0.78 * scale
        h = size * 0.46 * scale
        draw_film(d, [cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2],
                  color=FILM + (alpha,), holes=4,
                  hole_color=(255, 255, 255, alpha), hole_ratio=0.085,
                  radius_ratio=0.16)
    return img


SHAPES = ["picture", "gear", "film"]


def morph_frame(t: float, size: int) -> Image.Image:
    """Кадр анимации. t в [0,3): 0-1 картинка→шестерёнка, 1-2 →лента, 2-3 →картинка."""
    t = t % 3.0
    stage = int(t)
    k = t - stage
    a, b = SHAPES[stage], SHAPES[(stage + 1) % 3]
    img = _shape(a, size, 1 - k)
    img.alpha_composite(_shape(b, size, k))
    return img


def morph_frames(n: int = 30, size: int = 160) -> list[Image.Image]:
    """Все кадры по кругу (безшовно): картинка → шестерёнка → кинолента → …"""
    return [morph_frame(i * 3.0 / n, size) for i in range(n)]


def contact_sheet(n: int = 9, size: int = 120) -> Image.Image:
    """Полотно для проверки глазами: n кадров подряд."""
    frames = [morph_frames(n, size)[i] for i in range(n)]
    sheet = Image.new("RGB", (size * n, size), (245, 246, 248))
    for i, f in enumerate(frames):
        sheet.paste(f, (i * size, 0), f)
    return sheet


if __name__ == "__main__":
    here = Path(__file__).resolve().parent
    sizes = [16, 24, 32, 48, 64, 128, 256]
    imgs = [make_icon(s) for s in sizes]
    imgs[-1].save(here / "icon.ico", format="ICO", sizes=[(s, s) for s in sizes])
    imgs[-1].save(here / "icon.png")
    contact_sheet(9, 120).save(here / "_shots_morph.png")
    print("готово")
