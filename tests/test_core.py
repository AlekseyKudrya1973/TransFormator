# -*- coding: utf-8 -*-
"""Проверка ядра на настоящих файлах: картинки, PDF, видео."""
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from PIL import Image  # noqa: E402
import core  # noqa: E402

BASE = Path(__file__).resolve().parent / "_test"


def make_sources() -> Path:
    shutil.rmtree(BASE, ignore_errors=True)
    src = BASE / "src" / "Снимки"
    src.mkdir(parents=True)
    Image.new("RGB", (640, 480), (200, 30, 30)).save(src / "красный.png")
    Image.new("RGB", (800, 600), (30, 200, 30)).save(src / "зелёный.bmp")
    Image.new("RGBA", (300, 300), (0, 0, 255, 120)).save(src / "прозрачный.png")
    Image.new("P", (200, 200)).save(src / "палитра.gif")
    Image.new("RGB", (1024, 768), (90, 90, 200)).save(src / "синий.webp")
    Image.new("RGB", (256, 256), (10, 10, 10)).save(src / "иконка.jpg")
    import pymupdf
    doc = pymupdf.open()
    for i in range(3):
        page = doc.new_page()
        page.insert_text((72, 72), f"Страница {i + 1}", fontsize=24)
    doc.save(str(src / "документ.pdf"))
    doc.close()
    return src


def make_sequence() -> Path:
    """Папка с 8 картинками-кадрами (для проверки видео)."""
    seq = BASE / "src" / "Кадры"
    if seq.exists():
        return seq
    seq.mkdir(parents=True)
    for i in range(8):
        Image.new("RGB", (400, 300), (i * 30, 100, 200 - i * 20)).save(seq / f"кадр_{i:02d}.png")
    return seq


def show_dir(p: Path) -> None:
    for f in sorted(p.iterdir()):
        print(f"    {f.name:32} {core.human_size(f.stat().st_size)}")


def probe(video: Path) -> str:
    ff = core.find_ffmpeg()
    out = subprocess.run([ff, "-hide_banner", "-i", str(video)],
                         capture_output=True, text=True, encoding="utf-8", errors="replace")
    text = out.stderr
    info = []
    for line in text.splitlines():
        line = line.strip()
        if "Duration" in line or "Stream #0" in line or "Video:" in line:
            info.append(line)
    return "\n      ".join(info)


def main() -> int:
    fails = 0

    def check(cond: bool, msg: str) -> None:
        nonlocal fails
        print(("  OK   " if cond else "  FAIL ") + msg)
        if not cond:
            fails += 1

    print("1. Исходные файлы")
    src = make_sources()
    files = core.list_sources(src)
    print("   найдено:", ", ".join(f.name for f in files))
    check(len(files) == 7, f"найдено 7 файлов (PDF тоже считается)")

    print("\n2. Конвертация в jpg")
    rep = core.convert_images(files, "jpg", quality=90)
    print("   папка:", rep.out_dir)
    show_dir(rep.out_dir)
    check(rep.out_dir.name == "jpg", "папка называется jpg")
    check(rep.out_dir.parent == src.parent, "папка-результат рядом с исходной (сестра)")
    names = [p.name for p in rep.out_dir.iterdir()]
    check(len(names) == 9, f"9 файлов = 6 картинок + 3 страницы PDF (получено {len(names)})")
    check(any("стр01" in n for n in names), "страницы PDF названы _стр01, _стр02...")
    with Image.open(rep.out_dir / "прозрачный.jpg") as im:
        check(im.format == "JPEG" and im.mode == "RGB", "прозрачный PNG → jpg без падения")
    check(not rep.errors, f"ошибок нет ({rep.errors})")

    print("\n3. Конвертация в png и webp")
    rep2 = core.convert_images(files, "png")
    check(rep2.out_dir.name == "png" and len(list(rep2.out_dir.iterdir())) == 9,
          "png: 9 файлов")
    rep3 = core.convert_images(files, "webp", quality=80)
    check(rep3.out_dir.name == "webp" and len(list(rep3.out_dir.iterdir())) == 9,
          "webp: 9 файлов")

    print("\n3б. Все заявленные форматы сохраняются (21 шт.)")
    one = src / "красный.png"
    signs = {"pbm": b"P4", "pgm": b"P5", "ppm": b"P6"}
    for fmt in core.TARGET_FORMATS:
        rep = core.convert_images([one], fmt, quality=80)
        out = rep.out_dir / f"красный.{fmt}"
        ok = out.exists() and out.stat().st_size > 20
        check(ok, f"{fmt}: файл создан ({core.human_size(out.stat().st_size) if out.exists() else 'нет'})")
        if ok and fmt in signs:
            head = out.read_bytes()[:2]
            check(head == signs[fmt], f"{fmt}: правильная сигнатура ({head!r})")
    print(f"      всего форматов: {len(core.TARGET_FORMATS)}")

    print("\n3в. HEIC (фото с iPhone)")
    if core.HEIF_OK:
        heic = src / "снимок.heic"
        Image.new("RGB", (240, 160), (90, 140, 200)).save(heic)
        check(heic in core.list_sources(src), "HEIC виден в списке файлов")
        rep = core.convert_images([heic], "jpg", quality=80)
        check((rep.out_dir / "снимок.jpg").exists(), "HEIC → jpg")
        rep = core.convert_images([heic], "heic", quality=80)
        with Image.open(rep.out_dir / "снимок.heic") as im:
            check(im.format == "HEIF", f"png → HEIC (формат {im.format})")
    else:
        check(False, "библиотека pillow-heif не установлена")

    print("\n4. Повторный запуск не затирает: папка jpg (1)")
    rep4 = core.convert_images(files, "jpg")
    check(rep4.out_dir.name.startswith("jpg ("),
          f"повторная папка получила суффикс (получено {rep4.out_dir.name})")

    print("\n4б. Перезапись в существующую папку")
    over = core.convert_images([one], "png", quality=80, overwrite=True)
    check(over.out_dir.name == "png", f"перезапись пишет в существующую ({over.out_dir.name})")
    over2 = core.convert_images([one], "png", quality=80, overwrite=True)
    check(over2.out_dir.name == "png", f"и повторно — туда же ({over2.out_dir.name})")

    print("\n4в. Перезапись с очисткой папки (удаляются только картинки)")
    (over2.out_dir / "чужой_файл.txt").write_text("мусор", encoding="utf-8")
    Image.new("RGB", (10, 10)).save(over2.out_dir / "старая.png")
    cleared = core.convert_images([one], "png", quality=80, overwrite=True,
                                  out_dir=over2.out_dir, clear=True)
    left = sorted(p.name for p in cleared.out_dir.iterdir())
    check("старая.png" not in left, f"старая картинка удалена (осталось: {left})")
    check("чужой_файл.txt" in left, "не-картинка не тронута (2.1)")
    check("красный.png" in left, "новый файл на месте")
    check(any("очищена" in e for e in cleared.extra), "в отчёте написано про очистку")

    print("\n4г. Мелочи из отчётов GLM/Gemma")
    check(core.human_size(1024) == "1 КБ", f"human_size без «.0» ({core.human_size(1024)})")
    check(core.human_size(1536) == "1.5 КБ", f"human_size с дробью ({core.human_size(1536)})")
    check(core.human_size(900) == "900 Б", f"байты ({core.human_size(900)})")

    wide = src / "широкая.png"
    Image.new("RGB", (1000, 500), (200, 120, 40)).save(wide)
    ico_rep = core.convert_images([wide], "ico")
    with Image.open(ico_rep.out_dir / "широкая.ico") as im_ico:
        rgba = im_ico.convert("RGBA")
        check(im_ico.size == (256, 256), f"ico — квадрат 256×256 ({im_ico.size})")
        check(rgba.getpixel((0, 0))[3] == 0, "ico: поля прозрачные")
        check(rgba.getpixel((128, 128))[:3] == (200, 120, 40), "ico: картинка не искажена")

    broken = src / "битый.png"
    broken.write_bytes(b"not an image at all")
    bad = core.convert_images([broken], "jpg")
    why = bad.errors[0][1] if bad.errors else ""
    check("распознать" in why and "cannot identify" not in why,
          f"ошибка чтения по-русски ({why})")

    print("\n4д. Автоконвертер: один файл рядом с исходным")
    solo = src / "один.png"
    Image.new("RGB", (120, 80), (30, 90, 160)).save(solo)
    made = core.convert_one(solo, "jpg")
    check(len(made) == 1 and made[0].name == "один.jpg", f"png → jpg рядом ({made[0].name})")
    check(made[0].parent == src, "результат в той же папке, что и исходник")
    again = core.convert_one(solo, "jpg")
    check(again[0].name == "один_2.jpg", f"имя занято → _2 ({again[0].name})")
    check(solo.exists(), "исходный файл не тронут")

    same = src / "сам.jpg"
    Image.new("RGB", (60, 40), (200, 60, 60)).save(same)
    kept = core.convert_one(same, "jpg", overwrite=True)
    check(kept[0].name == "сам_2.jpg", f"jpg → jpg не затирает исходник ({kept[0].name})")

    pages = core.convert_one(src / "документ.pdf", "jpg")
    check([p.name for p in pages] == ["документ_стр01.jpg", "документ_стр02.jpg",
                                      "документ_стр03.jpg"],
          f"PDF → страницы рядом ({[p.name for p in pages]})")
    check(all(p.parent == src for p in pages), "страницы PDF рядом с PDF")

    print("\n5. Видео из картинок: все форматы")
    seq = make_sequence()
    vfiles = core.list_sources(seq)
    check("gif" not in core.VIDEO_FORMATS, "GIF убран из форматов видео")
    for fmt in ("mp4", "mkv", "mov", "webm", "mpg", "avi"):
        rep = core.make_video(vfiles, fmt, size=(1280, 720), fps=25, bitrate=15000)
        out = rep.out_dir / f"{seq.name}.{fmt}"
        ok = out.exists() and out.stat().st_size > 1000
        check(ok, f"{fmt}: файл создан ({core.human_size(out.stat().st_size) if out.exists() else 'нет'})")
        check(rep.frames == 8, f"{fmt}: кадров 8 (получено {rep.frames})")
        if ok:
            print("      " + probe(out).replace("\n", "\n      "))

    print("\n6. Видео из PDF (3 страницы) и режим «заполнить»")
    pdf_only = [src / "документ.pdf"]
    rep = core.make_video(pdf_only, "mp4", size=(1920, 1080), fps=10, fit="cover")
    out = rep.out_dir / f"{src.name}.mp4"
    check(out.exists(), "PDF → mp4 создан")
    check(rep.frames == 3, f"кадров из PDF: 3 (получено {rep.frames})")
    if out.exists():
        print("      " + probe(out).replace("\n", "\n      "))

    print("\n7. «Как есть» — размер берётся с первой картинки")
    rep = core.make_video(vfiles, "mp4", size=None, fps=12)
    out = rep.out_dir / f"{seq.name}.mp4"
    check(out.exists(), "mp4 без указания размера создан")

    print("\n7б. Битрейт: авто и заданный — размеры файлов различаются")
    big = core.make_video(vfiles, "mp4", size=(1280, 720), fps=25, bitrate=15000)
    small = core.make_video(vfiles, "mp4", size=(1280, 720), fps=25, bitrate=200)
    f_big = big.out_dir / f"{seq.name}.mp4"
    f_small = small.out_dir / f"{seq.name}.mp4"
    if f_big.exists() and f_small.exists():
        check(f_small.stat().st_size < f_big.stat().st_size,
              f"битрейт 200 даёт файл меньше 15000 ({core.human_size(f_small.stat().st_size)} "
              f"против {core.human_size(f_big.stat().st_size)})")
    else:
        check(False, "файлы для сравнения битрейта не созданы")

    print("\n7в. «Киношные» к/с 23.97 и 29.97")
    for fps in (23.97, 29.97):
        rep = core.make_video(vfiles, "mp4", size=(640, 360), fps=fps)
        out = rep.out_dir / f"{seq.name}.mp4"
        check(out.exists(), f"mp4 при {fps} к/с создан")

    print("\n8. Отмена работы")
    import threading
    stop = threading.Event()
    stop.set()
    try:
        core.make_video(vfiles, "mp4", size=(640, 480), fps=10, stop=stop)
        check(False, "отмена должна выбросить Cancelled")
    except core.Cancelled:
        check(True, "Cancelled поймана — кнопка «Отмена» работает")

    fails += check_21()

    print("\nИтог:", "ВСЁ ХОРОШО" if fails == 0 else f"ПРОВАЛОВ: {fails}")
    return 1 if fails else 0


def check_21() -> int:
    """Исправления и новое в 2.1.0 (по аудиту 11.12.2026)."""
    import threading

    from PIL import ImageCms

    fails = 0

    def check(cond: bool, msg: str) -> None:
        nonlocal fails
        print(("  OK   " if cond else "  FAIL ") + msg)
        if not cond:
            fails += 1

    base = BASE / "v21"
    shutil.rmtree(base, ignore_errors=True)

    print("\n9. Исходная папка называется как формат — исходники не трогаются")
    src = base / "Фото" / "jpg"
    src.mkdir(parents=True)
    for i in range(3):
        Image.new("RGB", (64, 48), (i * 80, 10, 10)).save(src / f"k{i}.jpg")
    (src / "заметки.txt").write_text("важное", encoding="utf-8")
    files = core.list_sources(src)
    before = {p.name: p.read_bytes() for p in src.iterdir()}
    plan = core.plan_dir(src, "jpg")
    check(core.holds_sources(plan, files), "holds_sources видит, что папка результата = исходная")
    rep = core.convert_images(files, "jpg", out_dir=plan, overwrite=True, clear=True,
                              source_dir=src)
    after = {p.name: p.read_bytes() for p in src.iterdir()}
    check(after == before, f"исходная папка не изменилась ({sorted(after)})")
    check(rep.out_dir.name == "jpg (1)" and rep.done == 3,
          f"результат ушёл в новую папку ({rep.out_dir.name}, готово {rep.done})")
    rep2 = core.convert_images(files, "jpg", overwrite=True, source_dir=src)
    check(not core.holds_sources(rep2.out_dir, files),
          f"и без явной папки overwrite не пишет в исходную ({rep2.out_dir.name})")

    print("\n10. Автоконвертер: перезапись не затирает другой файл той же пачки")
    d2 = base / "drop"
    d2.mkdir()
    Image.new("RGB", (40, 40), (255, 0, 0)).save(d2 / "photo.png")
    Image.new("RGB", (40, 40), (0, 0, 255)).save(d2 / "photo.jpg", quality=95)
    orig = (d2 / "photo.jpg").read_bytes()
    batch = [d2 / "photo.png", d2 / "photo.jpg"]
    made = core.convert_one(batch[0], "jpg", overwrite=True, protect=batch)
    check((d2 / "photo.jpg").read_bytes() == orig, "photo.jpg из пачки остался целым")
    check(made[0].name == "photo_2.jpg", f"результат получил другое имя ({made[0].name})")
    (d2 / "чужой.png").write_bytes((d2 / "photo.png").read_bytes())
    Image.new("RGB", (8, 8)).save(d2 / "чужой.jpg")
    made = core.convert_one(d2 / "чужой.png", "jpg", overwrite=True, protect=batch)
    check(made[0].name == "чужой.jpg", "файл не из пачки с overwrite заменяется, как раньше")

    print("\n10а. Пакетная конвертация: одинаковые имена → (1)")
    d2b = base / "batchdup" / "src"
    d2b.mkdir(parents=True)
    Image.new("RGB", (40, 40), (255, 0, 0)).save(d2b / "photo.png")
    Image.new("RGB", (40, 40), (0, 0, 255)).save(d2b / "photo.jpg", quality=95)
    out_b = base / "batchdup" / "out"
    rep_b = core.convert_images([d2b / "photo.png", d2b / "photo.jpg"], "jpg",
                                out_dir=out_b)
    names_b = sorted(p.name for p in out_b.iterdir())
    check(names_b == ["photo (1).jpg", "photo.jpg"],
          f"в пакетной второй файл получил (1) ({names_b})")

    print("\n11. Поворот по EXIF — во всех вкладках")
    d3 = base / "exif" / "src"
    d3.mkdir(parents=True)
    exif = Image.Exif()
    exif[0x0112] = 6                                   # повернуть на 90° при показе
    exif[0x0132] = "2026:12:11 10:00:00"               # DateTime
    gps = exif.get_ifd(0x8825)
    gps[2] = (55.0, 45.0, 0.0)                         # широта — должна исчезнуть
    Image.new("RGB", (400, 200), (0, 128, 0)).save(d3 / "phone.jpg", exif=exif.tobytes())
    r = core.convert_images([d3 / "phone.jpg"], "png", source_dir=d3)
    check(Image.open(r.out_dir / "phone.png").size == (200, 400), "вкладка «Изображения»: повёрнуто")
    one = core.convert_one(d3 / "phone.jpg", "png")[0]
    check(Image.open(one).size == (200, 400), "автоконвертер: повёрнуто")
    frame = next(core._iter_source_images(d3 / "phone.jpg"))
    check(frame.size == (200, 400), "видео: кадр повёрнут")

    print("\n12. Данные съёмки: дата остаётся, GPS вырезан, поворот не задваивается")
    r = core.convert_images([d3 / "phone.jpg"], "jpg", source_dir=d3, keep_meta=True)
    with Image.open(r.out_dir / "phone.jpg") as im:
        ex = im.getexif()
        check(ex.get(0x0132) == "2026:12:11 10:00:00", f"дата съёмки перенесена ({ex.get(0x0132)})")
        check(not ex.get_ifd(0x8825), "GPS вырезан")
        check(ex.get(0x0112) in (None, 1), "метки поворота нет — картинка уже повёрнута")
        check(im.size == (200, 400), "размер повёрнутый")
    r = core.convert_images([d3 / "phone.jpg"], "jpg", source_dir=d3, keep_meta=False)
    with Image.open(r.out_dir / "phone.jpg") as im:
        check(im.getexif().get(0x0132) is None, "keep_meta=False — данных съёмки нет")
    for fmt in ("webp", "png", "heic", "avif"):
        r = core.convert_images([d3 / "phone.jpg"], fmt, source_dir=d3, keep_meta=True)
        with Image.open(r.out_dir / f"phone.{fmt}") as im:
            ex = im.getexif()
            check(ex.get(0x0132) == "2026:12:11 10:00:00" and not ex.get_ifd(0x8825),
                  f"{fmt}: дата есть, GPS нет")

    print("\n13. Цветовой профиль")
    d4 = base / "icc" / "src"
    d4.mkdir(parents=True)
    srgb = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
    Image.new("RGB", (32, 32), (200, 50, 50)).save(d4 / "p.png", icc_profile=srgb)
    for fmt in ("jpg", "png", "webp", "tiff", "heic"):
        r = core.convert_images([d4 / "p.png"], fmt, source_dir=d4)
        with Image.open(r.out_dir / f"p.{fmt}") as im:
            check(bool(im.info.get("icc_profile")), f"{fmt}: профиль вложен")
    # профиль другого пространства (LAB как «чужой» RGB не годится) — берём sRGB-картинку,
    # сохраняем в bmp: профиля в bmp нет, программа не падает
    r = core.convert_images([d4 / "p.png"], "bmp", source_dir=d4)
    check((r.out_dir / "p.bmp").exists(), "bmp: цвета переведены в sRGB, файл создан")
    cmyk = Image.new("CMYK", (16, 16), (0, 255, 255, 0))
    cmyk.save(d4 / "c.jpg")
    r = core.convert_images([d4 / "c.jpg"], "png", source_dir=d4)
    px = Image.open(r.out_dir / "c.png").convert("RGB").getpixel((8, 8))
    check(px[0] > 200 and px[1] < 60 and px[2] < 60, f"CMYK → png даёт красный ({px})")

    print("\n14. Защита от «бомб»")
    bomb = base / "bomb.png"
    big = Image.new("1", (30000, 30000))               # 900 Мп, файл маленький
    big.save(bomb)
    rb = core.convert_images([bomb], "jpg")
    why = rb.errors[0][1] if rb.errors else ""
    check("слишком большая" in why, f"огромная картинка отклонена по-русски ({why[:60]})")

    class _Page:                                       # страница A0×10 в пунктах
        class rect:
            width = 33.1 * 72 * 10
            height = 46.8 * 72 * 10
    dpi = core._pdf_dpi(_Page, 200)
    px_total = (33.1 * 10 * dpi) * (46.8 * 10 * dpi)
    check(dpi < 200 and px_total <= core.PDF_MAX_PIXELS * 1.01,
          f"огромная страница PDF растеризуется с меньшим dpi ({dpi:.1f})")

    print("\n15. Сортировка «по-человечески»")
    d5 = base / "sort"
    d5.mkdir()
    for n in (10, 2, 1, 21, 3):
        Image.new("RGB", (8, 8)).save(d5 / f"Кадр_{n}.png")
    names = [p.name for p in core.list_sources(d5)]
    check(names == ["Кадр_1.png", "Кадр_2.png", "Кадр_3.png", "Кадр_10.png", "Кадр_21.png"],
          f"порядок: {names}")
    (d5 / "b").mkdir()
    (d5 / "a").mkdir()
    Image.new("RGB", (8, 8)).save(d5 / "b" / "1.png")
    Image.new("RGB", (8, 8)).save(d5 / "a" / "2.png")
    rec = [p.relative_to(d5).as_posix() for p in core.list_sources(d5, recursive=True)]
    check(rec.index("a/2.png") < rec.index("b/1.png"), f"с подпапками — по папкам ({rec[-2:]})")

    print("\n16. Уменьшение размера")
    d6 = base / "size" / "src"
    d6.mkdir(parents=True)
    Image.new("RGB", (4000, 3000)).save(d6 / "big.png")
    Image.new("RGB", (300, 200)).save(d6 / "small.png")
    r = core.convert_images(core.list_sources(d6), "jpg", source_dir=d6, max_side=1920)
    check(Image.open(r.out_dir / "big.jpg").size == (1920, 1440), "4000×3000 → 1920×1440")
    check(Image.open(r.out_dir / "small.jpg").size == (300, 200), "маленькая не увеличена")
    one = core.convert_one(d6 / "big.png", "webp", max_side=800)[0]
    check(Image.open(one).size == (800, 600), "автоконвертер: 800×600")

    print("\n17. Все кадры GIF / TIFF")
    d7 = base / "frames" / "src"
    d7.mkdir(parents=True)
    fr = [Image.new("RGB", (20, 20), (c, 0, 0)) for c in (0, 120, 240)]
    fr[0].save(d7 / "anim.gif", save_all=True, append_images=fr[1:], duration=100)
    fr[0].save(d7 / "pages.tif", save_all=True, append_images=fr[1:])
    r = core.convert_images(core.list_sources(d7), "png", source_dir=d7)
    out = sorted(p.name for p in r.out_dir.iterdir())
    check(out == [f"anim_кадр0{i}.png" for i in (1, 2, 3)] + [f"pages_кадр0{i}.png" for i in (1, 2, 3)],
          f"по файлу на кадр ({out})")
    made = core.convert_one(d7 / "anim.gif", "jpg")
    check(len(made) == 3, f"автоконвертер: 3 кадра ({[p.name for p in made]})")
    jpg = d7 / "один.jpg"
    Image.new("RGB", (20, 20)).save(jpg)
    check(core._count_images(jpg) == 1, "обычный jpg — один кадр")

    if not core.find_ffmpeg():
        check(False, "ffmpeg не найден — проверки видео пропущены")
        return fails

    print("\n18. Видео: кадры GIF, слайд-шоу, точные к/с, без недописанных файлов")
    rv = core.make_video([d7 / "anim.gif"], "mp4", size=(320, 240), fps=25)
    check(rv.frames == 3, f"GIF из 3 кадров → 3 кадра видео ({rv.frames})")
    seq = make_sequence()
    vfiles = core.list_sources(seq)
    rv = core.make_video(vfiles, "mp4", size=(320, 240), fps=25, hold=2)
    check(rv.frames == 8 * 50, f"8 картинок × 2 с × 25 к/с = 400 кадров ({rv.frames})")
    rv = core.make_video(vfiles[:3], "mp4", size=(320, 240), fps=29.97, hold=1)
    check(rv.frames == 90, f"29.97 к/с × 1 с × 3 = 90 кадров без накопления ошибки ({rv.frames})")
    cmd = core._ffmpeg_cmd("ff", "mp4", (320, 240), 23.97, Path("o.mp4"))
    check(cmd[cmd.index("-r") + 1] == "24000/1001", "23.97 передаётся как 24000/1001")
    out_v = seq.parent / "mp4" / f"{seq.name}.mp4"
    out_v.parent.mkdir(exist_ok=True)
    out_v.write_bytes(b"old video")
    stop = threading.Event()
    calls = {"n": 0}

    def stop_soon(done, total, name):
        calls["n"] += 1
        stop.set()

    try:
        core.make_video(vfiles, "mp4", size=(320, 240), fps=25, out_path=out_v,
                        progress=stop_soon, stop=stop, overwrite=True)
        check(False, "отмена должна выбросить Cancelled")
    except core.Cancelled:
        pass
    left = sorted(p.name for p in out_v.parent.iterdir())
    check(out_v.exists() and out_v.read_bytes() == b"old video", "отмена: прежний файл цел")
    check(not any(".~part" in n for n in left), f"отмена: временного файла нет ({left})")
    return fails


if __name__ == "__main__":
    sys.exit(main())
