# -*- coding: utf-8 -*-
"""Проверка окна: список файлов, галочки, реальная конвертация через интерфейс."""
import shutil
import sys
import time
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent          # папка, где лежит этот тест
ROOT = HERE.parent if (HERE.parent / "app.py").exists() else HERE   # папка программы
sys.path.insert(0, str(ROOT))
# настройки программы — во временной папке: тест их стирает, настоящие не трогаем
import os  # noqa: E402
import tempfile  # noqa: E402
os.environ["LOCALAPPDATA"] = tempfile.mkdtemp(prefix="tf_ui_settings_")

import app as ui  # noqa: E402

fails = 0


def check(cond: bool, msg: str) -> None:
    global fails
    print(("  OK   " if cond else "  FAIL ") + msg)
    if not cond:
        fails += 1


def pump(root, seconds: float, cond=None) -> bool:
    end = time.time() + seconds
    while time.time() < end:
        root.update()
        if cond is not None and cond():
            return True
        time.sleep(0.02)
    return True if cond is None else bool(cond())


def main() -> int:
    src = HERE / "_test" / "src"
    # тест не должен зависеть от настроек и файлов прошлого запуска
    ui.SETTINGS_FILE.unlink(missing_ok=True)
    ui.save_settings({"lang": "ru"})                # проверки ниже — по русским надписям
    shutil.rmtree(HERE / "_test", ignore_errors=True)

    import test_core  # noqa: E402
    test_core.make_sources()
    test_core.make_sequence()

    root = ui.App()
    root.withdraw()
    warnings: list[str] = []
    old_warn = ui.messagebox.showwarning
    ui.messagebox.showwarning = lambda *args, **kwargs: warnings.append(
        args[1] if len(args) > 1 else "")
    # папки задаём сами, чтобы тест не зависел от сохранённых настроек
    root.tab_img.files.set_folder(str(src / "Снимки"))
    root.tab_vid.files.set_folder(str(src / "Кадры"))

    print("1. Окно создано")
    check(root.nb.index(root.nb.select()) == 0,
          "по умолчанию открыта вкладка «Автоконвертер»")
    check(root.title() == ui.APP_TITLE, "заголовок окна правильный")

    print("\n2. Список файлов загрузился")
    ok = pump(root, 15, lambda: len(root.tab_img.files.items) > 0 and
              len(root.tab_vid.files.items) > 0)
    n_img = len(root.tab_img.files.items)
    n_vid = len(root.tab_vid.files.items)
    check(ok and n_img == 7, f"вкладка «Изображения»: 7 файлов (получено {n_img})")
    check(n_vid == 8, f"вкладка «Видео»: 8 файлов (получено {n_vid})")
    check(len(root.tab_img.files.selected()) == 7, "по умолчанию все файлы отмечены")
    check("выбрано 7 из 7" in root.tab_img.files.lbl_count.cget("text"),
          "надпись «выбрано 7 из 7»")
    pump(root, 1.0)          # даём циклу обновления поработать: кнопка не должна гаснуть
    check(str(root.tab_img.btn_go["state"]) == "normal",
          "кнопка «Конвертировать» активна, пока файлы отмечены")

    print("\n2а. Панель просмотра")
    check(list(root.tab_img.files.tree["columns"]) == ["chk", "name", "kind", "size"],
          "колонки списка: ✓ → имя → тип → размер")
    check(root.tab_img.files.tree.heading("chk", "text") == "✓",
          "галочка выбора — первая колонка")
    check(root.tab_img.files.preview_name.cget("text") == "",
          "до выбора строки панель просмотра пуста")

    png_iid = next(iid for iid, item in root.tab_img.files.items.items()
                   if item["path"].name == "красный.png")
    root.tab_img.files.tree.selection_set(png_iid)
    root.tab_img.files.tree.focus(png_iid)
    root.tab_img.files.tree.event_generate("<<TreeviewSelect>>")
    img_ok = pump(root, 10, lambda: root.tab_img.files._preview_photo is not None
                  and "PNG" in root.tab_img.files.preview_meta.cget("text"))
    check(img_ok, "миниатюра PNG загрузилась")
    check(root.tab_img.files.preview_name.cget("text") == "красный.png",
          "в просмотре имя выбранного файла")
    check("640×480" in root.tab_img.files.preview_meta.cget("text"),
          "в просмотре размеры картинки")

    pdf_iid = next(iid for iid, item in root.tab_img.files.items.items()
                   if item["path"].name == "документ.pdf")
    root.tab_img.files.tree.selection_set(pdf_iid)
    root.tab_img.files.tree.focus(pdf_iid)
    root.tab_img.files.tree.event_generate("<<TreeviewSelect>>")
    pdf_ok = pump(root, 10, lambda: "PDF" in root.tab_img.files.preview_meta.cget("text"))
    check(pdf_ok, "PDF показывает первую страницу")
    check("страница 1 из 3" in root.tab_img.files.preview_meta.cget("text"),
          "в просмотре PDF указан номер страницы и количество")

    vid_iid = next(iter(root.tab_vid.files.items))
    vid_name = root.tab_vid.files.items[vid_iid]["path"].name
    root.tab_vid.files.tree.selection_set(vid_iid)
    root.tab_vid.files.tree.focus(vid_iid)
    root.tab_vid.files.tree.event_generate("<<TreeviewSelect>>")
    vid_ok = pump(root, 10, lambda: root.tab_vid.files._preview_photo is not None
                  and root.tab_vid.files.preview_name.cget("text") == vid_name)
    check(vid_ok, "во вкладке «Видео» просмотр тоже работает")

    print("\n3. Галочки снимаются и ставятся")
    first = next(iter(root.tab_img.files.items))
    root.tab_img.files._toggle(first)
    check(len(root.tab_img.files.selected()) == 6, "снял одну — выбрано 6")
    check(root.tab_img.files.tree.set(first, "chk") == "☐", "квадратик стал пустым")
    root.tab_img.files.select_none()
    check(len(root.tab_img.files.selected()) == 0, "«Снять все» — выбрано 0")
    check(str(root.tab_img.btn_go["state"]) == "disabled", "кнопка блокируется без файлов")
    root.tab_img.files.select_all()
    check(str(root.tab_img.btn_go["state"]) == "normal", "кнопка разблокирована")

    print("\n4. Конвертация в jpg через интерфейс")
    root.tab_img.var_fmt.set("jpg")
    root.tab_img.start()
    done = pump(root, 60, lambda: not root.tab_img._busy() and
                "Готово" in root.tab_img.log.get("1.0", "end"))
    out = src / "jpg"
    files = list(out.iterdir()) if out.exists() else []
    check(done, "работа закончилась сообщением «Готово»")
    check(len(files) == 9, f"в папке jpg 9 файлов (получено {len(files)})")
    check(root.tab_img.progress["value"] == root.tab_img.progress["maximum"],
          "полоска прогресса дошла до конца")
    check(str(root.tab_img.btn_open["state"]) == "normal", "кнопка «Открыть папку» доступна")
    log = root.tab_img.log.get("1.0", "end")
    check("Папка результата" in log, "в журнале написан путь результата")

    print("\n5. Переключение вкладок")
    root.nb.select(2)
    pump(root, 0.3)
    check(root.nb.index(root.nb.select()) == 2, "вкладка «Конвертация Картинки в Видео» открывается")

    print("\n6. Видео 720p, 25 к/с — через интерфейс")
    root.tab_vid.var_fmt.set("mp4")
    root.tab_vid.var_res.set("720p (1280×720)")
    root.tab_vid.var_fps.set(25)
    root.tab_vid.start()
    done = pump(root, 90, lambda: not root.tab_vid._busy() and
                "Готово" in root.tab_vid.log.get("1.0", "end"))
    vid = src / "mp4" / "Кадры.mp4"
    check(done, "сборка видео закончилась")
    check(vid.exists() and vid.stat().st_size > 2000,
          f"файл Кадры.mp4 создан ({ui.human_size(vid.stat().st_size) if vid.exists() else 'нет'})")
    log = root.tab_vid.log.get("1.0", "end")
    check("кадров: 8" in log or "кадров: 8" in log.replace("\n", " "), "в журнале 8 кадров")
    root.tab_vid.var_over.set(False)
    vopts = root.tab_vid.collect_options()
    vopts["fmt"] = "mp4"
    root.tab_vid.prepare([], vopts)
    check(Path(vopts["out_path"]).name == "Кадры (1).mp4"
          and vopts.get("overwrite") is False,
          "выключенный переключатель видео создал имя (1)")
    root.tab_vid.var_over.set(True)
    vopts = root.tab_vid.collect_options()
    vopts["fmt"] = "mp4"
    root.tab_vid.prepare([], vopts)
    check(Path(vopts["out_path"]).name == "Кадры.mp4"
          and vopts.get("overwrite") is True,
          "включённый переключатель видео перезаписывает")
    root.tab_vid.var_over.set(False)

    print("\n6б. Настройки видео: форматы, к/с, битрейт, вкладки")
    fmts = list(root.tab_vid.cmb_fmt["values"])
    check("gif" not in fmts, "GIF убран из форматов видео")
    check({"mp4", "mkv", "mov", "webm", "mpg", "avi"} <= set(fmts),
          f"форматы видео: {', '.join(fmts)}")
    fps_vals = list(root.tab_vid.cmb_fps["values"])
    check(fps_vals == [f"{f:g}" for f in ui.core.FPS_CHOICES],
          f"к/с только из списка: {', '.join(fps_vals)}")
    check(root.tab_vid.var_fps.get() == "25", "по умолчанию 25 к/с")
    br_vals = list(root.tab_vid.cmb_bitrate["values"])
    check(br_vals[0] == "Авто" and br_vals[-1] == "15000",
          f"битрейт от «Авто» до 15000 (всего {len(br_vals)})")
    check(root.tab_vid.var_bitrate.get() == "15000", "по умолчанию 15000")
    tag = root.lbl_tag.cget("text")
    check("почти любого" in tag and "видео" in tag, "подзаголовок про почти любой формат")
    try:
        bg_sel = str(root.tk.call("ttk::style", "lookup", "TNotebook.Tab",
                                  "-background", "selected"))
        fg_sel = str(root.tk.call("ttk::style", "lookup", "TNotebook.Tab",
                                  "-foreground", "selected"))
        font_sel = str(root.tk.call("ttk::style", "lookup", "TNotebook.Tab",
                                    "-font", "selected"))
        check(bg_sel.lower() == ui.TAB_ON_BG.lower(), f"активная вкладка оранжевая ({bg_sel})")
        check(fg_sel.lower() == "#ffffff", f"текст активной вкладки белый ({fg_sel})")
        check("11" in font_sel, f"шрифт активной вкладки крупнее ({font_sel})")
    except Exception as exc:                       # noqa: BLE001
        check(False, f"проверка цвета вкладок не удалась: {exc}")

    print("\n6в. Форматы изображений: полный список")
    img_fmts = list(root.tab_img.cmb_fmt["values"])
    check(img_fmts == ui.core.TARGET_FORMATS,
          f"в списке {len(img_fmts)} форматов: {', '.join(img_fmts)}")
    check({"avif", "jp2", "qoi", "pcx", "pgm", "pbm", "xbm", "icns", "dds",
           "eps", "sgi", "tga"} <= set(img_fmts), "добавлены новые форматы")
    check("heic" in img_fmts and ui.core.HEIF_OK, "HEIC доступен (библиотека pillow-heif)")
    root.tab_img.var_fmt.set("heic")
    root.tab_img._sync_quality()
    check(str(root.tab_img.scale_q["state"]) == "normal", "качество активно для heic")
    root.tab_img.var_fmt.set("avif")
    root.tab_img._sync_quality()
    check(str(root.tab_img.scale_q["state"]) == "normal", "качество активно для avif")
    root.tab_img.var_fmt.set("pgm")
    root.tab_img._sync_quality()
    check(str(root.tab_img.scale_q["state"]) == "disabled", "качество выключено для pgm")
    root.tab_img.var_fmt.set("jpg")
    root.tab_img._sync_quality()

    print("\n6г. Переключатель перезаписи в пакетной конвертации")
    root.tab_img.var_fmt.set("jpg")
    root.tab_img.var_over.set(True)
    root.tab_img.start()
    ok1 = pump(root, 60, lambda: not root.tab_img._busy() and
               "готово" in root.tab_img.log.get("1.0", "end").lower())
    check(ok1 and (src / "jpg").is_dir() and not (src / "jpg (1)").exists(),
          "перезапись пишет в существующую jpg, новую не создаёт")
    root.tab_img.var_over.set(False)
    root.tab_img.start()
    ok2 = pump(root, 60, lambda: (src / "jpg (1)").is_dir() and not root.tab_img._busy())
    check(ok2, "выключенный создал новую папку jpg (1)")
    root.tab_img.var_fmt.set("png")
    root.tab_img._sync_quality()

    print("\n6д. Вкладка «Автоконвертер»")
    tabs = [root.nb.tab(i, "text").strip() for i in root.nb.tabs()]
    check(len(tabs) == 3 and tabs[0] == "Автоконвертер", f"три вкладки: {tabs}")
    check(tabs == ["Автоконвертер", "Пакетная конвертация",
                   "Конвертация Картинки в Видео"], f"порядок вкладок: {tabs}")
    check(list(root.auto_tab.cmb_fmt["values"]) == ui.core.TARGET_FORMATS,
          f"форматы автоконвертера ({len(ui.core.TARGET_FORMATS)} шт.)")
    check(ui.DND_OK, "перетаскивание доступно (tkinterdnd2)")
    check(isinstance(ui.clipboard_files(), list), "чтение файлов из буфера не падает")
    check(ui.another_copy_running() is False, "первая копия: мьютекс свободен")
    check(ui.another_copy_running() is True, "вторая копия: мьютекс занят")

    auto_dir = src / "Авто"
    auto_dir.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (80, 60), (10, 120, 200)).save(auto_dir / "быстрый.png")
    check([p.name for p in ui.auto_files_from_args(
        ["app.py", "--auto", str(auto_dir / "быстрый.png"), "--video"])] == ["быстрый.png"],
        "файлы из командной строки распознаны")
    root.auto_tab.var_fmt.set("jpg")
    root.auto_tab.add_paths([auto_dir / "быстрый.png"])
    ok_auto = pump(root, 30, lambda: (auto_dir / "быстрый.jpg").exists()
                   and "Готово" in root.auto_tab.log.get("1.0", "end"))
    check(ok_auto, "файл сконвертирован рядом с исходным")
    check("Готово" in root.auto_tab.log.get("1.0", "end"),
          "в журнале автоконвертера есть «Готово»")

    root.auto_tab.var_fmt.set("webp")
    root.auto_tab.var_q.set(77)
    root.auto_tab.var_over.set(True)
    root.auto_tab.tgl_over.refresh()
    root.auto_tab.var_top.set(True)
    root.auto_tab._on_top()
    if os.name == "nt":
        check(str(root.attributes("-topmost")) in ("1", "True", "true"),
              "окно стало «поверх остальных»")
    else:
        check(not root.auto_tab.tgl_top.winfo_ismapped(),
              "в Linux переключатель «поверх остальных» скрыт (Tk этого не умеет)")
    root.autosave()
    pump(root, 1.2)
    saved = ui.load_settings()
    check(saved.get("auto_fmt") == "webp" and int(saved.get("auto_quality", 0)) == 77
          and saved.get("auto_over") is True and saved.get("topmost") is True,
          "настройки автоконвертера сохранены")

    print("\n6е. Всплывающие подсказки")
    check(len(root.tips) >= 30, f"подсказок создано: {len(root.tips)}")
    texts = [t.text for t in root.tips]
    check(any("Начать конвертацию" in t for t in texts), "подсказка у «Конвертировать»")
    check(any("Перетащите картинки" in t for t in texts), "подсказка у зоны перетаскивания")
    check(any("поверх остальных" in t for t in texts), "подсказка у «окно поверх»")
    sample = root.tips[0]
    sample._show()
    root.update()
    shown = sample.tip is not None and sample.tip.winfo_exists()
    label_text = ""
    if shown:
        for child in sample.tip.winfo_children():
            label_text += child.cget("text")
    check(shown and label_text == sample.text, "подсказка показывается с нужным текстом")
    sample.hide()
    root.update()
    check(sample.tip is None, "подсказка скрывается")

    print("\n6ж. Защита исходной папки в пакетной (сообщение)")
    same = src / "Фото" / "jpg"
    same.mkdir(parents=True)
    for i in range(2):
        Image.new("RGB", (60, 40), (i * 90, 30, 30)).save(same / f"снимок_{i}.jpg")
    (same / "заметки.txt").write_text("важное", encoding="utf-8")
    before = {p.name: p.read_bytes() for p in same.iterdir()}
    root.tab_img.files.set_folder(str(same))
    pump(root, 10, lambda: len(root.tab_img.files.items) == 2)
    root.tab_img.var_fmt.set("jpg")
    root.tab_img.start()
    pump(root, 1.0)
    after = {p.name: p.read_bytes() for p in same.iterdir()}
    check(after == before, "исходная папка «jpg» не изменилась")
    check(not (src / "Фото" / "jpg (1)").exists(), "новая папка не создана")
    check(any("Вы пытаетесь перезаписать исходный файл" in w for w in warnings),
          "показано сообщение про перезапись исходника")

    check(list(root.tab_img.cmb_size["values"]) == list(ui.core.SIZE_CHOICES),
          "«Размер» на вкладке «Изображения»")
    check(root.tab_img.var_meta.get() is True, "«данные съёмки» по умолчанию включены")
    check(list(root.tab_vid.cmb_hold["values"]) == list(ui.core.HOLD_CHOICES),
          "«Картинка держится» на вкладке «Видео»")
    check(root.tab_vid.collect_options()["hold"] == 0, "по умолчанию — 1 кадр (как раньше)")
    root.tab_vid.var_hold.set("2 с")
    check(root.tab_vid.collect_options()["hold"] == 2, "2 с → hold=2")
    root.tab_img.var_size.set("1280 px")
    check(root.tab_img.collect_options()["max_side"] == 1280, "1280 px → max_side=1280")

    pair = src / "Пара"
    pair.mkdir()
    Image.new("RGB", (30, 30), (255, 0, 0)).save(pair / "фото.png")
    Image.new("RGB", (30, 30), (0, 0, 255)).save(pair / "фото.jpg", quality=95)
    orig = (pair / "фото.jpg").read_bytes()
    root.auto_tab.var_fmt.set("jpg")
    root.auto_tab.var_over.set(True)
    warn_before = len(warnings)
    root.auto_tab.add_paths([pair / "фото.png", pair / "фото.jpg"])
    pump(root, 30, lambda: "Вы пытаетесь перезаписать исходный файл"
         in root.auto_tab.log.get("1.0", "end")
         and not root.auto_tab.busy and not root.auto_tab.pending)
    check((pair / "фото.jpg").read_bytes() == orig,
          "автоконвертер: исходный файл не переписан")
    check(not (pair / "фото (1).jpg").exists(),
          "при попытке перезаписать исходник (1) не создаётся")
    check("Вы пытаетесь перезаписать исходный файл"
          in root.auto_tab.log.get("1.0", "end"),
          "выдано сообщение про перезапись исходного файла")
    pump(root, 2, lambda: any("Вы пытаетесь перезаписать исходный файл" in w
                              for w in warnings[warn_before:]))
    check(any("Вы пытаетесь перезаписать исходный файл" in w for w in warnings[warn_before:]),
          "сообщение показано всплывающим окном")
    repl_src = pair / "замена.png"
    repl_dst = pair / "замена.jpg"
    Image.new("RGB", (30, 30), (255, 0, 0)).save(repl_src)
    Image.new("RGB", (10, 10), (0, 0, 0)).save(repl_dst)
    repl_before = repl_dst.read_bytes()
    root.auto_tab.var_over.set(True)
    root.auto_tab.add_paths([repl_src])
    repl_ok = pump(root, 30, lambda: repl_dst.read_bytes() != repl_before
                   and not root.auto_tab.busy and not root.auto_tab.pending)
    check(repl_ok, "«Переписывать файл?» включён — готовый файл заменён")
    keep_src = pair / "без.png"
    keep_dst = pair / "без.jpg"
    Image.new("RGB", (30, 30), (0, 255, 0)).save(keep_src)
    Image.new("RGB", (10, 10), (0, 0, 0)).save(keep_dst)
    keep_before = keep_dst.read_bytes()
    root.auto_tab.var_over.set(False)
    root.auto_tab.add_paths([keep_src])
    keep_ok = pump(root, 30, lambda: (pair / "без (1).jpg").exists()
                   and not root.auto_tab.busy and not root.auto_tab.pending)
    check(keep_ok, "«Переписывать файл?» выключен — создан «без (1).jpg»")
    check(keep_dst.read_bytes() == keep_before,
          "выключенный переключатель не затирает готовый файл")
    root.auto_tab.var_over.set(True)
    root.auto_tab.var_size.set("800 px")
    root.auto_tab.var_meta.set(False)
    root.autosave()
    pump(root, 1.2)
    saved = ui.load_settings()
    check(saved.get("hold") == "2 с" and saved.get("size_img") == "1280 px"
          and saved.get("auto_size") == "800 px" and saved.get("auto_meta") is False,
          "новые настройки сохраняются")
    root.tab_img.files.set_folder(str(src / "Снимки"))
    pump(root, 10, lambda: len(root.tab_img.files.items) == 7)
    root.tab_vid.var_hold.set("1 кадр")
    root.tab_img.var_size.set("как есть")

    print("\n7. Темы")
    root.set_theme("dark")
    pump(root, 0.4)
    check(root.pal["bg"] == ui.THEMES["dark"]["bg"], "тёмная тема включается")
    check(root.tab_img.log["bg"] == ui.THEMES["dark"]["log_bg"], "журнал перекрашивается")
    check(root.tab_img.files.preview_canvas.cget("bg") == ui.THEMES["dark"]["card2"],
          "панель просмотра перекрашивается (тёмная)")
    check(root.tab_img.files.split.cget("bg") == ui.THEMES["dark"]["border"],
          "граница просмотра перекрашивается (тёмная)")
    check(root.tab_img.btn_go["bg"] in (ui.THEMES["dark"]["accent"],
                                        ui.THEMES["dark"]["go_off"]), "кнопка в цветах темы")
    check(str(root.tab_img.log.tag_cget("ok", "foreground")).lower()
          == ui.THEMES["dark"]["accent"].lower(), "«Готово» в цвете акцента (тёмная)")
    root.set_theme("light")
    pump(root, 0.3)
    check(root.pal["bg"] == ui.THEMES["light"]["bg"], "светлая тема возвращается")
    check(root.tab_img.files.preview_canvas.cget("bg") == ui.THEMES["light"]["card2"],
          "панель просмотра перекрашивается (светлая)")
    check(root.tab_img.files.split.cget("bg") == ui.THEMES["light"]["border"],
          "граница просмотра перекрашивается (светлая)")
    check(str(root.tab_img.log.tag_cget("ok", "foreground")).lower() == "#e8802a",
          "«Готово» оранжевое в светлой теме")

    print("\n8. Справка")
    root.open_help()
    pump(root, 1.5)
    hw = root.help_win
    check(hw is not None and hw.winfo_exists(), "окно справки открывается")
    txt = hw.text.get("1.0", "end") if hw else ""
    check("ПАКЕТНАЯ КОНВЕРТАЦИЯ" in txt and "ВИДЕО" in txt, "описаны обе вкладки")
    check("АВТОР" in txt and "Алекс" in txt, "есть раздел об авторе")
    check("БЛАГОДАРНОСТЬ" not in txt and "Boosty" not in txt and "Сбер" not in txt,
          "пункта про донаты в тексте справки нет")
    labels = [lbl.cget("text") for lbl in getattr(hw, "_qr_labels", [])]
    check(len(getattr(hw, "_qr_images", [])) == 2 and labels == ["Boosty", "Сбер"],
          f"QR Boosty и Сбер в шапке, подписи над ними: {labels}")
    check(len(getattr(hw, "_photos_list", [])) > 10,
          f"кадры морфа логотипа готовы ({len(getattr(hw, '_photos_list', []))})")
    if hw:
        hw.close()
    pump(root, 0.4)
    check(root.help_win is None, "справка закрывается")

    print("\n9. Настройки пишутся сами, без закрытия программы")
    check(root.pal["accent"].lower() == "#e8802a", f"акцент оранжевый ({root.pal['accent']})")
    root.tab_img.files.var_rec.set(True)
    root.tab_img.files.tgl_rec.refresh()
    root.tab_img.var_fmt.set("png")
    root.tab_img.var_over.set(True)
    root.tab_vid.var_over.set(True)
    root.autosave()
    pump(root, 1.2)
    data = ui.load_settings()
    check(ui.SETTINGS_FILE.exists(), f"файл настроек есть ({ui.SETTINGS_FILE.name})")
    check(str(data.get("folder_img", "")).endswith("Снимки"), "папка запомнена")
    check(Path(data.get("last_out_img", "")).name.startswith("jpg"),
          f"папка результата запомнена ({Path(data.get('last_out_img', '')).name})")
    check(data.get("rec_img") is True, "переключатель «вложенные папки» запомнен")
    check(data.get("fmt_img") == "png", "выбранный формат запомнен сразу")
    check(data.get("img_over") is True and data.get("vid_over") is True,
          "переключатели перезаписи запомнены")
    rec = data.get("recent_img") or []
    check(any(str(p).endswith("Снимки") for p in rec), f"папка попала в «Недавние» ({len(rec)})")
    check(str(data.get("last_dir_img", "")).endswith("Снимки"),
          "«Обзор» запомнил последнюю папку")

    print("\n10. После перезапуска всё на месте")
    root._on_close()
    root2 = ui.App()
    root2.withdraw()
    pump(root2, 12, lambda: len(root2.tab_img.files.items) > 0)
    check(str(root2.tab_img.files.folder).endswith("Снимки"), "папка восстановлена")
    check(root2.tab_img.var_fmt.get() == "png", "формат восстановлен")
    check(root2.tab_img.var_over.get() is True and root2.tab_vid.var_over.get() is True,
          "переключатели перезаписи восстановлены")
    check(root2.tab_img.files.var_rec.get() is True, "«вложенные папки» восстановлены")
    check(str(root2.tab_img.btn_open["state"]) == "normal",
          "кнопка «Открыть папку» активна сразу после запуска")
    vals = list(root2.tab_img.files.cmb_recent["values"])
    check(any(str(v).endswith("Снимки") for v in vals),
          f"«Недавние» заполнены после запуска ({len(vals)})")
    check(str(root2.last_dir_of("img")).endswith("Снимки"),
          "«Обзор» откроется в последней папке")
    last_txt = root2.tab_img.lbl_last.cget("text")
    check("прошлый результат" in last_txt and "jpg" in last_txt,
          f"подпись прошлого результата видна ({last_txt[-40:]})")

    print("\n11. Окно просмотра вровень со списком")
    root2.deiconify()
    root2.nb.select(1)
    root2.geometry("1060x830+100+40")
    pump(root2, 1.0)
    f2 = root2.tab_img.files
    check(abs(f2.preview_frame.winfo_height() - f2.tree.winfo_height()) <= 2,
          "панель просмотра по высоте равна списку")
    check(f2.preview_canvas.winfo_height() >= f2.tree.winfo_height() - 4,
          "окно просмотра растянуто на всю высоту")
    check(380 <= f2.preview_frame.winfo_width() <= 420,
          f"панель просмотра шириной около 400 px ({f2.preview_frame.winfo_width()})")
    old_width = f2.preview_frame.winfo_width()
    f2._on_split_press()
    f2.split.sash_place(0, 100, 0)
    pump(root2, 0.4)
    dragged_width = f2.preview_frame.winfo_width()
    check(dragged_width > old_width + 50,
          "границу можно перетащить")
    f2._on_split_release()
    pump(root2, 1.0)
    check(f2.preview_width == dragged_width, "новая ширина запомнена")
    root2.withdraw()

    root2._on_close()
    data = ui.load_settings()
    check(data.get("theme") == "light", "тема запомнена")
    check(data.get("preview_img") == dragged_width, "ширина просмотра в настройках")
    check(data.get("preview_vid") == 400, "у второй вкладки своя ширина")
    root3 = ui.App()
    root3.withdraw()
    check(root3.tab_img.files.preview_width == dragged_width,
          "ширина просмотра восстанавливается")
    check(root3.tab_vid.files.preview_width == 400,
          "вторая вкладка восстанавливает свою ширину")
    root3._on_close()
    ui.messagebox.showwarning = old_warn

    print("\nИтог:", "ВСЁ ХОРОШО" if fails == 0 else f"ПРОВАЛОВ: {fails}")
    return 1 if fails else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        import traceback
        traceback.print_exc()
        sys.exit(2)
