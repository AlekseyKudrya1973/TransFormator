# -*- coding: utf-8 -*-
"""Языки интерфейса: русский (исходный), английский, турецкий.

Как устроено: в коде пишется русский текст, обёрнутый в T("…"). Здесь — его
перевод. Нет перевода — показывается русский (программа не падает), а тест
tests/test_i18n.py найдёт пропуск.

Подстановки — в фигурных скобках: T("выбрано {chosen} из {total}", chosen=3, total=7).

Добавить язык: код в LANGS, по строке перевода в каждую запись _TR
(порядок: en, tr, новый…), справку в HELP и заголовки справки в HELP_HEADERS.
"""
from __future__ import annotations

import locale
import os

LANGS = {"ru": "Русский", "en": "English", "tr": "Türkçe"}
_ORDER = ("en", "tr")                  # порядок переводов в _TR

LANG = "ru"


def set_lang(code: str) -> str:
    """Включить язык; неизвестный код — русский. Возвращает включённый."""
    global LANG
    LANG = code if code in LANGS else "ru"
    return LANG


def system_lang() -> str:
    """Язык Windows: ru/uk/be → русский, tr → турецкий, остальное → английский."""
    code = ""
    if os.name == "nt":
        try:
            import ctypes
            lcid = ctypes.windll.kernel32.GetUserDefaultUILanguage()
            code = (locale.windows_locale.get(lcid) or "")[:2]
        except Exception:                              # noqa: BLE001
            code = ""
    if not code:
        try:
            code = (locale.getlocale()[0] or "")[:2]
        except Exception:                              # noqa: BLE001
            code = ""
    code = code.lower()
    if code in ("ru", "uk", "be", "kk"):
        return "ru"
    if code == "tr":
        return "tr"
    return "en"


def T(text: str, /, **kw) -> str:
    """Перевести русский текст на текущий язык и подставить значения."""
    if LANG != "ru":
        row = _TR.get(text)
        if row:
            text = row[_ORDER.index(LANG)]
    return text.format(**kw) if kw else text


def key_of(display: str, keys) -> str:
    """Обратно: показанный в списке текст → исходный (русский) ключ."""
    for k in keys:                       # на любом языке: окно могло смениться
        if display == k or display in _TR.get(k, ()):
            return k
    return display


# ------------------------------------------------------------------ переводы ---
# русский: (английский, турецкий)

_TR: dict[str, tuple[str, str]] = {
    # --- шапка, вкладки, общее
    "TransFormator — картинки и видео": ("TransFormator — images and video",
                                         "TransFormator — resim ve video"),
    "конвертация картинок из почти любого графического формата в другой графический формат или видео":
        ("convert images from almost any graphics format to another format or to video",
         "resimleri neredeyse her grafik biçiminden başka bir biçime ya da videoya dönüştürür"),
    "Справка": ("Help", "Yardım"),
    "Тёмная тема": ("Dark theme", "Koyu tema"),
    "Язык:": ("Language:", "Dil:"),
    "Не удалось сохранить настройки.": ("Could not save the settings.", "Ayarlar kaydedilemedi."),
    "Язык сменится после окончания работы.": ("The language can be changed when the current job is finished.",
                                              "Dil, süren iş bittikten sonra değiştirilebilir."),
    "Изображения": ("Images", "Resimler"),
    "Видео": ("Video", "Video"),
    "Автоконвертер": ("Auto converter", "Otomatik dönüştürücü"),
    "Пакетная конвертация": ("Batch conversion", "Toplu dönüştürme"),
    "Конвертация Картинки в Видео": ("Image to video", "Resimden videoya"),
    "Результат кладётся в папку с названием формата рядом с исходной":
        ("The result goes to a folder named after the format, next to the source folder",
         "Sonuç, kaynak klasörün yanında biçimin adını taşıyan bir klasöre yazılır"),

    # --- список файлов
    "включая вложенные папки": ("include subfolders", "alt klasörler dahil"),
    "Папка с исходными файлами:": ("Source folder:", "Kaynak klasör:"),
    "Обзор…": ("Browse…", "Gözat…"),
    "Обновить": ("Refresh", "Yenile"),
    "Недавние:": ("Recent:", "Son kullanılanlar:"),
    "Имя файла": ("File name", "Dosya adı"),
    "Тип": ("Type", "Tür"),
    "Размер": ("Size", "Boyut"),
    "Выбрать все": ("Select all", "Tümünü seç"),
    "Снять все": ("Select none", "Hiçbirini seçme"),
    "файлов не найдено": ("no files found", "dosya bulunamadı"),
    "читаю папку…": ("reading folder…", "klasör okunuyor…"),
    "выбрано {chosen} из {total}": ("{chosen} of {total} selected", "{total} dosyadan {chosen} seçili"),
    "Выберите папку с файлами": ("Choose a folder with files", "Dosyaların bulunduğu klasörü seçin"),
    "Просмотр": ("Preview", "Önizleme"),
    "Выберите файл для просмотра": ("Select a file to preview", "Önizlenecek dosyayı seçin"),
    "Загрузка…": ("Loading…", "Yükleniyor…"),
    "Просмотр недоступен": ("Preview unavailable", "Önizleme kullanılamıyor"),
    "PDF · страница 1 из {pages} · {size}":
        ("PDF · page 1 of {pages} · {size}", "PDF · sayfa 1 / {pages} · {size}"),

    # --- общее для вкладок
    "Конвертировать": ("Convert", "Dönüştür"),
    "Отмена": ("Cancel", "İptal"),
    "Открыть папку": ("Open folder", "Klasörü aç"),
    "Журнал": ("Log", "Günlük"),
    "Журнал пуст. Выберите папку и нажмите «Конвертировать».":
        ("The log is empty. Choose a folder and press “Convert”.",
         "Günlük boş. Bir klasör seçip “Dönüştür”e basın."),
    "Не выбран ни один файл.": ("No files selected.", "Hiç dosya seçilmedi."),
    "работаю…": ("working…", "çalışıyor…"),
    "{desc} · файлов: {n}": ("{desc} · files: {n}", "{desc} · dosya: {n}"),
    "пишу поверх существующих файлов": ("overwriting existing files", "mevcut dosyaların üzerine yazılıyor"),
    "отменено пользователем": ("cancelled by user", "kullanıcı iptal etti"),
    "Остановлено пользователем. Часть файлов могла не успеть.":
        ("Stopped by user. Some files may not have been processed.",
         "Kullanıcı durdurdu. Bazı dosyalar işlenmemiş olabilir."),
    "ошибка": ("error", "hata"),
    "ОШИБКА: {msg}": ("ERROR: {msg}", "HATA: {msg}"),
    "пропущен {name}: {why}": ("skipped {name}: {why}", "atlandı {name}: {why}"),
    "ОШИБКА {name}: {why}": ("ERROR {name}: {why}", "HATA {name}: {why}"),
    "Папка результата: {path}": ("Output folder: {path}", "Sonuç klasörü: {path}"),
    "прошлый результат: {path}": ("last result: {path}", "son sonuç: {path}"),
    "останавливаю…": ("stopping…", "durduruluyor…"),

    # --- «Изображения»
    "картинки и PDF → другой формат": ("images and PDF → another format", "resim ve PDF → başka biçim"),
    "Сохранить в формате:": ("Save as:", "Kayıt biçimi:"),
    "Качество:": ("Quality:", "Kalite:"),
    "   PDF: каждая страница отдельным файлом": ("   PDF: every page as a separate file",
                                                 "   PDF: her sayfa ayrı dosya"),
    "Размер:": ("Size:", "Boyut:"),
    "сохранять данные съёмки (дата, камера; без GPS)":
        ("keep photo data (date, camera; no GPS)", "çekim bilgilerini koru (tarih, kamera; GPS yok)"),
    "Конвертация в {fmt}": ("Converting to {fmt}", "{fmt} biçimine dönüştürme"),
    "Исходная папка уже называется «{name}» — чтобы не затереть исходники, результат пишется в «{new}».":
        ("The source folder is already named “{name}” — to protect the originals, "
         "the result goes to “{new}”.",
         "Kaynak klasörün adı zaten “{name}” — orijinalleri korumak için sonuç "
         "“{new}” klasörüne yazılıyor."),
    "Папка уже существует": ("Folder already exists", "Klasör zaten var"),
    "Папка «{name}» уже есть (файлов: {count}).": ("The folder “{name}” already exists (files: {count}).",
                                                  "“{name}” klasörü zaten var (dosya: {count})."),
    "Новая папка «{name}»": ("New folder “{name}”", "Yeni klasör “{name}”"),

    # --- «Видео»
    "картинки → видео, одна картинка = один кадр": ("images → video, one image = one frame",
                                                   "resimler → video, bir resim = bir kare"),
    "Формат:": ("Format:", "Biçim:"),
    "Разрешение:": ("Resolution:", "Çözünürlük:"),
    "Кадров в секунду:": ("Frames per second:", "Saniyedeki kare:"),
    "Битрейт (кбит/с):": ("Bitrate (kbit/s):", "Bit hızı (kbit/sn):"),
    "Кадр:": ("Frame:", "Kare:"),
    "Картинка держится:": ("Each image lasts:", "Her resim süresi:"),
    "Видео {fmt} · {res} · {fps} к/с · {br}": ("Video {fmt} · {res} · {fps} fps · {br}",
                                              "Video {fmt} · {res} · {fps} kare/sn · {br}"),
    " · по {hold} на картинку": (" · {hold} per image", " · resim başına {hold}"),
    "Видео уже существует": ("Video already exists", "Video zaten var"),
    "Файл «{name}» уже есть.": ("The file “{name}” already exists.", "“{name}” dosyası zaten var."),
    "Новое имя «{name}»": ("New name “{name}”", "Yeni ad “{name}”"),

    # --- значения списков (ключи — как в core)
    "Как есть (по первой картинке)": ("As is (from the first image)", "Olduğu gibi (ilk resme göre)"),
    "Вписать целиком (с полями)": ("Fit whole (with borders)", "Tamamını sığdır (kenar boşluklu)"),
    "Заполнить с обрезкой краёв": ("Fill, crop the edges", "Doldur, kenarları kırp"),
    "Растянуть по размеру": ("Stretch to size", "Boyuta uzat"),
    "как есть": ("as is", "olduğu gibi"),
    "1 кадр": ("1 frame", "1 kare"),
    "0.5 с": ("0.5 s", "0,5 sn"),
    "1 с": ("1 s", "1 sn"),
    "2 с": ("2 s", "2 sn"),
    "3 с": ("3 s", "3 sn"),
    "5 с": ("5 s", "5 sn"),
    "10 с": ("10 s", "10 sn"),
    "Авто": ("Auto", "Otomatik"),

    # --- справка
    "Справка — {app}": ("Help — {app}", "Yardım — {app}"),
    "картинка → шестерёнка → кинолента: конвертация и видео":
        ("image → gear → film strip: conversion and video", "resim → dişli → film şeridi: dönüştürme ve video"),
    "Открыть README.txt": ("Open README.txt", "README.txt dosyasını aç"),
    "Закрыть": ("Close", "Kapat"),
    "Сбер": ("Sber", "Sber"),
    "Файл README.txt не найден рядом с программой.": ("README.txt was not found next to the program.",
                                                      "README.txt programın yanında bulunamadı."),

    # --- «Автоконвертер»
    "Перетащите сюда файлы\n\nкартинки любых форматов и PDF (страницы сохранятся рядом)\nможно несколько сразу":
        ("Drop files here\n\nimages of any format and PDF (pages are saved next to it)\nseveral at once is fine",
         "Dosyaları buraya bırakın\n\nher biçimde resim ve PDF (sayfalar yanına kaydedilir)\naynı anda birden fazla olabilir"),
    "\n\n(перетаскивание недоступно — кнопки ниже)": ("\n\n(drag and drop unavailable — use the buttons below)",
                                                      "\n\n(sürükle-bırak kullanılamıyor — aşağıdaki düğmeler)"),
    "\n\n(кнопки ниже)": ("\n\n(buttons below)", "\n\n(aşağıdaki düğmeler)"),
    "Сохранять в формате:": ("Save as:", "Kayıt biçimi:"),
    "Переписывать файл?": ("Rewrite the file?", "Dosyanın üzerine yaz?"),
    "окно поверх остальных": ("window always on top", "pencere her zaman üstte"),
    "ярлык на рабочем столе и в «Отправить»": ("desktop shortcut and “Send to” item",
                                                "masaüstü kısayolu ve “Gönder” öğesi"),
    "Включить — создать ярлык и пункт «Отправить», выключить — убрать":
        ("Turn on to create the shortcut and “Send to” item; turn off to remove them",
         "Açmak kısayolu ve “Gönder” öğesini oluşturur; kapatmak kaldırır"),
    "Ярлыки можно создать только из собранной программы.":
        ("Shortcuts can only be created from the built program.",
         "Kısayollar yalnızca derlenmiş programdan oluşturulabilir."),
    "Не удалось изменить ярлыки.": ("Could not change the shortcuts.",
                                     "Kısayollar değiştirilemedi."),
    "Вы пытаетесь перезаписать исходный файл — выберите другой формат":
        ("You are trying to overwrite a source file — choose another format",
         "Kaynak dosyanın üzerine yazmaya çalışıyorsunuz — başka bir biçim seçin"),
    "Выбрать файлы…": ("Choose files…", "Dosya seç…"),
    "Из буфера (Ctrl+V)": ("From clipboard (Ctrl+V)", "Panodan (Ctrl+V)"),
    "Журнал пуст. Перетащите файлы в зону выше или нажмите «Выбрать файлы…».":
        ("The log is empty. Drop files into the area above or press “Choose files…”.",
         "Günlük boş. Dosyaları yukarıdaki alana bırakın ya da “Dosya seç…”e basın."),
    "Папку не бросаем — для папок вкладка «Пакетная конвертация»: {names}":
        ("Folders are not accepted here — use the “Batch conversion” tab for folders: {names}",
         "Klasör bırakılmaz — klasörler için “Toplu dönüştürme” sekmesi: {names}"),
    "принято файлов: {n}\nконвертирую…": ("files received: {n}\nconverting…", "alınan dosya: {n}\ndönüştürülüyor…"),
    "Выберите файлы для конвертации": ("Choose files to convert", "Dönüştürülecek dosyaları seçin"),
    "Картинки и PDF": ("Images and PDF", "Resimler ve PDF"),
    "Все файлы": ("All files", "Tüm dosyalar"),
    "В буфере нет файлов. Скопируйте их в Проводнике (Ctrl+C).":
        ("There are no files on the clipboard. Copy them in Explorer (Ctrl+C).",
         "Panoda dosya yok. Dosyaları Gezgin'de kopyalayın (Ctrl+C)."),
    "не удалось открыть папку: {exc}": ("could not open the folder: {exc}", "klasör açılamadı: {exc}"),
    "Обновление ffmpeg — только в Windows. В Linux используется "
    "встроенный ffmpeg или ffmpeg из системы (его ставят пакетным "
    "менеджером). Остальные кодеки — внутри программы.":
        ("ffmpeg updates are available in Windows only. On Linux the built-in ffmpeg "
         "or the system ffmpeg is used (installed by the package manager). "
         "All other codecs are inside the program.",
         "ffmpeg güncellemesi yalnızca Windows'ta. Linux'ta yerleşik ffmpeg veya "
         "sistemdeki ffmpeg kullanılır (paket yöneticisiyle kurulur). "
         "Diğer kodekler programın içindedir."),
    "Готово: {src} → {names} ({size})": ("Done: {src} → {names} ({size})", "Tamam: {src} → {names} ({size})"),

    # --- вопрос о существующих файлах
    "Перезаписать": ("Overwrite", "Üzerine yaz"),
    "очистить папку перед записью (старые картинки удалятся, другие файлы останутся)":
        ("clear the folder first (old images are deleted, other files stay)",
         "önce klasörü temizle (eski resimler silinir, diğer dosyalar kalır)"),
    "запомнить выбор и больше не спрашивать": ("remember my choice and don't ask again",
                                               "seçimimi hatırla ve bir daha sorma"),

    # --- подсказки
    "Светлая или тёмная тема. Выбор запоминается": ("Light or dark theme. The choice is remembered",
                                                   "Açık veya koyu tema. Seçim hatırlanır"),
    "Язык интерфейса. Окно перестроится сразу, выбор запоминается":
        ("Interface language. The window is rebuilt at once, the choice is remembered",
         "Arayüz dili. Pencere hemen yenilenir, seçim hatırlanır"),
    "Подробная справка: что делает каждая вкладка, ограничения и что делать при ошибках":
        ("Detailed help: what each tab does, limitations and what to do about errors",
         "Ayrıntılı yardım: her sekme ne yapar, sınırlamalar ve hatalarda ne yapılır"),
    "Путь к папке с исходными файлами. Можно вписать вручную и нажать «Обновить»":
        ("Path to the source folder. You can type it and press “Refresh”",
         "Kaynak klasörün yolu. Elle yazıp “Yenile”ye basabilirsiniz"),
    "Выбрать папку. Откроется там, где выбирали в прошлый раз":
        ("Choose a folder. Opens where you chose last time", "Klasör seçin. En son seçtiğiniz yerde açılır"),
    "Перечитать папку заново": ("Read the folder again", "Klasörü yeniden oku"),
    "Последние 12 папок — выберите, чтобы сразу переключиться":
        ("The last 12 folders — pick one to switch to it", "Son 12 klasör — geçmek için birini seçin"),
    "Добавить файлы из подпапок": ("Add files from subfolders", "Alt klasörlerdeki dosyaları ekle"),
    "Список файлов. Клик по ☑ слева включает или исключает файл":
        ("File list. Click ☑ on the left to include or exclude a file",
         "Dosya listesi. Soldaki ☑ dosyayı dahil eder ya da çıkarır"),
    "Отметить все найденные файлы": ("Tick all found files", "Bulunan tüm dosyaları işaretle"),
    "Снять все галочки": ("Untick everything", "Tüm işaretleri kaldır"),
    "Сколько файлов найдено и сколько выбрано": ("How many files were found and selected",
                                                 "Kaç dosya bulundu ve kaçı seçildi"),
    "Начать конвертацию выбранных файлов": ("Start converting the selected files",
                                            "Seçili dosyaları dönüştürmeye başla"),
    "Остановить работу. Уже сделанные файлы останутся": ("Stop. Files already done are kept",
                                                       "Durdur. Bitmiş dosyalar kalır"),
    "Открыть папку с результатом в Проводнике": ("Open the result folder in Explorer",
                                                 "Sonuç klasörünü Gezgin'de aç"),
    "Куда сохраняли в прошлый раз. Нажмите, чтобы открыть папку":
        ("Where the last result went. Click to open the folder",
         "Son sonucun kaydedildiği yer. Klasörü açmak için tıklayın"),
    "Сколько файлов уже готово": ("How many files are done", "Kaç dosya hazır"),
    "Журнал: что сделано, что пропущено и почему": ("Log: what was done, what was skipped and why",
                                                   "Günlük: ne yapıldı, ne atlandı ve neden"),
    "Формат сохранения — 22 варианта, от jpg до heic и eps":
        ("Output format — 22 options, from jpg to heic and eps",
         "Kayıt biçimi — jpg'den heic ve eps'e kadar 22 seçenek"),
    "Качество: 100 — лучше и больше файл, 50 — мельче. Влияет не на все форматы":
        ("Quality: 100 — better and bigger, 50 — smaller. Not every format uses it",
         "Kalite: 100 — daha iyi ve büyük, 50 — daha küçük. Her biçimi etkilemez"),
    "Уменьшить картинки: длинная сторона не больше выбранного. Маленькие картинки не увеличиваются":
        ("Shrink images: the long side is no bigger than the choice. Small images are not enlarged",
         "Resimleri küçült: uzun kenar seçilenden büyük olmaz. Küçük resimler büyütülmez"),
    "Перенести дату съёмки, камеру и прочие данные снимка. Координаты GPS вырезаются всегда. Поворот и цвета сохраняются в любом случае":
        ("Copy the shooting date, camera and other photo data. GPS coordinates are always removed. "
         "Rotation and colours are kept in any case",
         "Çekim tarihi, kamera ve diğer fotoğraf bilgilerini aktar. GPS koordinatları her zaman "
         "silinir. Döndürme ve renkler her durumda korunur"),
    "Формат видео: mp4 играет везде, mkv — то же в другом контейнере, webm — для браузера, mpg — для старых плееров":
        ("Video format: mp4 plays everywhere, mkv is the same in another container, "
         "webm is for browsers, mpg is for old players",
         "Video biçimi: mp4 her yerde oynar, mkv başka bir kapta aynısı, webm tarayıcı için, "
         "mpg eski oynatıcılar için"),
    "Размер кадра. «Как есть» — по первой картинке": ("Frame size. “As is” — from the first image",
                                                     "Kare boyutu. “Olduğu gibi” — ilk resme göre"),
    "Сколько картинок в секунду: 25 — обычное видео, 60 — плавно, 10 — медленно":
        ("Images per second: 25 — normal video, 60 — smooth, 10 — slow",
         "Saniyedeki resim: 25 — normal video, 60 — akıcı, 10 — yavaş"),
    "Качество и размер файла. «Авто» — программа подбирает сама":
        ("Quality and file size. “Auto” — the program decides", "Kalite ve dosya boyutu. “Otomatik” — program seçer"),
    "Как картинка встаёт в кадр: с полями, с обрезкой краёв или растянуть":
        ("How an image fits the frame: with borders, cropped or stretched",
         "Resim kareye nasıl yerleşir: kenar boşluklu, kırpılarak ya da uzatılarak"),
    "Сколько держится каждая картинка: «1 кадр» — как раньше (покадровая анимация), 2 с — слайд-шоу":
        ("How long each image lasts: “1 frame” — frame-by-frame animation, 2 s — slide show",
         "Her resmin süresi: “1 kare” — kare kare animasyon, 2 sn — slayt gösterisi"),
    "В какой формат конвертировать брошенные файлы": ("Which format dropped files are converted to",
                                                      "Bırakılan dosyalar hangi biçime dönüştürülür"),
    "Качество для форматов со сжатием: jpg, webp, avif, heic, jp2, tiff":
        ("Quality for compressed formats: jpg, webp, avif, heic, jp2, tiff",
         "Sıkıştırmalı biçimler için kalite: jpg, webp, avif, heic, jp2, tiff"),
    "Включить — заменять существующий файл; выключить — рядом появится «(1)», «(2)»…":
        ("Turn on to replace an existing file; turn off to get “(1)”, “(2)”… next to it",
         "Açmak mevcut dosyayı değiştirir; kapatmak yanına “(1)”, “(2)”… ekler"),
    "Включить — заменять существующие файлы; выключить — рядом появится «(1)», «(2)»…":
        ("Turn on to replace existing files; turn off to get “(1)”, “(2)”… next to them",
         "Açmak mevcut dosyaları değiştirir; kapatmak yanlarına “(1)”, “(2)”… ekler"),
    "Держать окно поверх остальных — удобно, когда таскаете файлы из Проводника":
        ("Keep the window on top — handy when dragging files from Explorer",
         "Pencereyi üstte tut — Gezgin'den dosya sürüklerken kullanışlı"),
    "Перетащите картинки или PDF. Результат появится рядом с исходным файлом":
        ("Drop images or PDF. The result appears next to the source file",
         "Resim ya da PDF bırakın. Sonuç kaynak dosyanın yanında oluşur"),
    "Выбрать файлы в диалоге — если перетаскивать неудобно":
        ("Choose files in a dialog — if dragging is inconvenient",
         "Dosyaları pencereden seçin — sürüklemek zahmetliyse"),
    "Вставить файлы, скопированные в Проводнике (Ctrl+C, затем Ctrl+V)":
        ("Paste files copied in Explorer (Ctrl+C, then Ctrl+V)",
         "Gezgin'de kopyalanan dosyaları yapıştır (Ctrl+C, sonra Ctrl+V)"),
    "Открыть папку с последним результатом": ("Open the folder with the last result",
                                              "Son sonucun klasörünü aç"),
    "История: что сконвертировано и что не получилось": ("History: what was converted and what failed",
                                                        "Geçmiş: ne dönüştürüldü, ne başarısız oldu"),

    # --- ядро (core.py)
    "Б": ("B", "B"),
    "КБ": ("KB", "KB"),
    "МБ": ("MB", "MB"),
    "ГБ": ("GB", "GB"),
    "готово файлов: {n}": ("files done: {n}", "tamamlanan dosya: {n}"),
    "кадров: {n}": ("frames: {n}", "kare: {n}"),
    "пропущено: {n}": ("skipped: {n}", "atlanan: {n}"),
    "ошибок: {n}": ("errors: {n}", "hata: {n}"),
    "за {sec} с": ("in {sec} s", "{sec} sn'de"),
    "_стр": ("_page", "_sayfa"),
    "_кадр": ("_frame", "_kare"),
    "Не выбран ни один файл": ("No files selected", "Hiç dosya seçilmedi"),
    "Неизвестный формат: {fmt}": ("Unknown format: {fmt}", "Bilinmeyen biçim: {fmt}"),
    "Неизвестный формат видео: {fmt}": ("Unknown video format: {fmt}", "Bilinmeyen video biçimi: {fmt}"),
    "файл не найден: {name}": ("file not found: {name}", "dosya bulunamadı: {name}"),
    "не найден ffmpeg": ("ffmpeg not found", "ffmpeg bulunamadı"),
    "папка «{name}» — это исходная папка; чтобы не затереть исходники, результат пишется в новую":
        ("the folder “{name}” is the source folder; to protect the originals the result goes to a new one",
         "“{name}” klasörü kaynak klasör; orijinalleri korumak için sonuç yeni klasöre yazılıyor"),
    "папка очищена, удалено картинок: {n}": ("folder cleared, images deleted: {n}",
                                             "klasör temizlendi, silinen resim: {n}"),
    "; других файлов не тронуто: {n}": ("; other files left untouched: {n}", "; dokunulmayan diğer dosya: {n}"),
    "{name}: {n} стр.": ("{name}: {n} pages", "{name}: {n} sayfa"),
    "{name}: кадров {n}, каждый — отдельным файлом": ("{name}: {n} frames, each as a separate file",
                                                      "{name}: {n} kare, her biri ayrı dosya"),
    "размер кадра: {w}×{h}, к/с: {fps}, битрейт: {br}": ("frame size: {w}×{h}, fps: {fps}, bitrate: {br}",
                                                        "kare boyutu: {w}×{h}, kare/sn: {fps}, bit hızı: {br}"),
    "{br} кбит/с": ("{br} kbit/s", "{br} kbit/sn"),
    "авто": ("auto", "otomatik"),
    ", картинка держится {hold} с": (", each image lasts {hold} s", ", her resim {hold} sn"),
    "ни одна картинка не прочиталась — видео не создано": ("no image could be read — the video was not created",
                                                          "hiçbir resim okunamadı — video oluşturulmadı"),
    "ffmpeg: код {rc}": ("ffmpeg: code {rc}", "ffmpeg: kod {rc}"),
    "картинка слишком большая (больше 500 мегапикселей) — пропущена, чтобы программа не зависла":
        ("the image is too large (over 500 megapixels) — skipped so the program does not hang",
         "resim çok büyük (500 megapikselden fazla) — programın donmaması için atlandı"),
    "не удаётся распознать файл как картинку": ("the file is not recognised as an image",
                                               "dosya resim olarak tanınmıyor"),
    "файл картинки обрезан (недокачан)": ("the image file is truncated (incomplete download)",
                                          "resim dosyası kesik (eksik indirilmiş)"),
    "этот формат не поддерживает такой режим цвета": ("this format does not support this colour mode",
                                                     "bu biçim bu renk modunu desteklemiyor"),
    "формат не поддерживается": ("format not supported", "biçim desteklenmiyor"),
    "файл не найден": ("file not found", "dosya bulunamadı"),
    "нет прав на файл": ("no permission for the file", "dosya için izin yok"),
    "не удаётся открыть файл": ("cannot open the file", "dosya açılamıyor"),
    "ошибка декодера картинки": ("image decoder error", "resim çözücü hatası"),
    "не хватило памяти на такую картинку": ("not enough memory for this image", "bu resim için bellek yetmedi"),
    "на диске нет места": ("the disk is full", "diskte yer yok"),
    # --- кодеки
    "Кодеки…": ("Codecs…", "Kodekler…"),
    "Кодеки — {app}": ("Codecs — {app}", "Kodekler — {app}"),
    "Какие форматы и кодеки есть; обновить ffmpeg с официального сайта (только по кнопке)":
        ("Which formats and codecs are available; update ffmpeg from the official site (only on request)",
         "Hangi biçim ve kodekler var; ffmpeg'i resmi siteden güncelle (yalnızca düğmeyle)"),
    "Что умеет эта копия программы": ("What this copy of the program can do", "Programın bu kopyası neler yapabilir"),
    "В интернет программа выходит только по кнопкам ниже: сайт gyan.dev, проверка SHA-256. Встроенный ffmpeg остаётся запасным.":
        ("The program goes online only when you press the buttons below: gyan.dev, SHA-256 check. "
         "The built-in ffmpeg stays as a fallback.",
         "Program internete yalnızca aşağıdaki düğmelerle çıkar: gyan.dev, SHA-256 denetimi. "
         "Yerleşik ffmpeg yedek olarak kalır."),
    "Компонент": ("Component", "Bileşen"),
    "Есть": ("OK", "Var"),
    "Версия": ("Version", "Sürüm"),
    "Для чего": ("Used for", "Ne için"),
    "Проверить обновление": ("Check for update", "Güncellemeyi denetle"),
    "Обновить ffmpeg": ("Update ffmpeg", "ffmpeg'i güncelle"),
    "Вернуть встроенный": ("Back to built-in", "Yerleşiğe dön"),
    "Есть новее: ffmpeg {remote} (сейчас {local}). Нажмите «Обновить ffmpeg».":
        ("A newer one is available: ffmpeg {remote} (now {local}). Press “Update ffmpeg”.",
         "Daha yenisi var: ffmpeg {remote} (şu an {local}). «ffmpeg'i güncelle» düğmesine basın."),
    "Обновлять не нужно: ffmpeg {local} — последний выпуск ({remote}).":
        ("No update needed: ffmpeg {local} is the latest release ({remote}).",
         "Güncelleme gerekmiyor: ffmpeg {local} son sürüm ({remote})."),
    "Спрашиваю gyan.dev, какой выпуск последний…": ("Asking gyan.dev for the latest release…",
                                                   "gyan.dev'e son sürüm soruluyor…"),
    "Готово: включён ffmpeg {ver}. Встроенный остаётся запасным.":
        ("Done: ffmpeg {ver} is now in use. The built-in one stays as a fallback.",
         "Tamam: ffmpeg {ver} kullanımda. Yerleşik olan yedek olarak kalır."),
    "Скачиваю ffmpeg с gyan.dev (около 100 МБ)…": ("Downloading ffmpeg from gyan.dev (about 100 MB)…",
                                                  "ffmpeg gyan.dev'den indiriliyor (yaklaşık 100 MB)…"),
    "Работает встроенный ffmpeg; часть скачанных файлов занята и будет удалена при следующем нажатии.":
        ("The built-in ffmpeg is in use; some downloaded files are locked and will be removed next time.",
         "Yerleşik ffmpeg kullanılıyor; indirilen bazı dosyalar kullanımda, bir sonraki basışta silinecek."),
    "с кодеками уже идёт другая операция — дождитесь её конца":
        ("another codec operation is already running — wait for it to finish",
         "kodeklerle ilgili başka bir işlem sürüyor — bitmesini bekleyin"),
    "Не удалось удалить active.json. Работает встроенный ffmpeg.":
        ("Could not remove active.json. The built-in ffmpeg is in use.",
         "active.json silinemedi. Yerleşik ffmpeg kullanılıyor."),
    "Скачанный ffmpeg занят и остаётся включённым. Закройте программы, которые его используют, и нажмите ещё раз.":
        ("The downloaded ffmpeg is in use and stays enabled. Close the programs using it and press again.",
         "İndirilen ffmpeg kullanımda ve etkin kalıyor. Onu kullanan programları kapatıp tekrar basın."),
    "Сейчас идёт другая работа — бросьте файлы после её окончания.":
        ("Another job is running — drop the files after it finishes.",
         "Başka bir iş sürüyor — dosyaları o bittikten sonra bırakın."),
    "Сначала дождитесь окончания другой работы — программа делает одну за раз.":
        ("Wait until the other job finishes first — the program does one at a time.",
         "Önce diğer işin bitmesini bekleyin — program işleri tek tek yapar."),
    "Скачанный ffmpeg удалён, работает встроенный.": ("The downloaded ffmpeg was removed; the built-in one is used.",
                                                      "İndirilen ffmpeg silindi; yerleşik olan kullanılıyor."),
    "Скачано {got} из {total}": ("Downloaded {got} of {total}", "İndirilen: {got} / {total}"),
    "Не получилось: {why}": ("Failed: {why}", "Olmadı: {why}"),
    "в ffmpeg нет кодировщика {enc} для {fmt} — откройте «Кодеки…»":
        ("ffmpeg has no {enc} encoder for {fmt} — open “Codecs…”",
         "ffmpeg'de {fmt} için {enc} kodlayıcısı yok — «Kodekler…» penceresini açın"),
    "скачанный": ("downloaded", "indirilen"),
    "встроенный": ("built-in", "yerleşik"),
    "не найден": ("not found", "bulunamadı"),
    "основа: почти все форматы картинок": ("core: almost all image formats", "temel: neredeyse tüm resim biçimleri"),
    "tiff со сжатием": ("compressed tiff", "sıkıştırılmış tiff"),
    "цветовые профили (iPhone, CMYK)": ("colour profiles (iPhone, CMYK)", "renk profilleri (iPhone, CMYK)"),
    "фото с iPhone": ("iPhone photos", "iPhone fotoğrafları"),
    "страницы PDF как картинки": ("PDF pages as images", "PDF sayfaları resim olarak"),
    "видео и редкие форматы картинок": ("video and rare image formats", "video ve nadir resim biçimleri"),
    "видео: {fmts}": ("video: {fmts}", "video: {fmts}"),
    "чтение: {what}": ("reading: {what}", "okuma: {what}"),
    "RAW-снимок {kind}": ("RAW photo {kind}", "RAW fotoğraf {kind}"),
    "векторный рисунок SVG": ("SVG vector drawing", "SVG vektör çizimi"),
    "файл HEIF/AVIF/видео ({brand})": ("HEIF/AVIF/video file ({brand})", "HEIF/AVIF/video dosyası ({brand})"),
    "файл без расширения": ("file without extension", "uzantısız dosya"),
    "открыто через ffmpeg": ("opened via ffmpeg", "ffmpeg ile açıldı"),
    "из RAW взята встроенная JPEG-копия {w}×{h} (не «сырые» данные)":
        ("the JPEG copy embedded in the RAW was used, {w}×{h} (not the raw sensor data)",
         "RAW içindeki gömülü JPEG kopyası kullanıldı, {w}×{h} (ham sensör verisi değil)"),
    "{kind}: внутри нет JPEG-копии, а «сырые» данные программа не читает — сохраните снимок в JPEG или TIFF в программе камеры":
        ("{kind}: there is no JPEG copy inside, and the program does not read raw sensor data — "
         "export the photo to JPEG or TIFF in the camera software",
         "{kind}: içinde JPEG kopyası yok ve program ham sensör verisini okumuyor — "
         "fotoğrafı kamera yazılımında JPEG veya TIFF olarak kaydedin"),
    "{kind}: программа работает только с растровыми картинками":
        ("{kind}: the program works with raster images only", "{kind}: program yalnızca piksel tabanlı resimlerle çalışır"),
    "{kind}: нет кодека для этого формата. Откройте «Кодеки…» — там видно, чего не хватает, и можно обновить ffmpeg":
        ("{kind}: no codec for this format. Open “Codecs…” to see what is missing and to update ffmpeg",
         "{kind}: bu biçim için kodek yok. Eksikleri görmek ve ffmpeg'i güncellemek için «Kodekler…» penceresini açın"),
    "сервер перенаправил на небезопасный адрес": ("the server redirected to an insecure address",
                                                 "sunucu güvensiz bir adrese yönlendirdi"),
    "непонятный ответ сервера: {text}": ("unexpected server reply: {text}", "beklenmeyen sunucu yanıtı: {text}"),
    "новый ffmpeg не прошёл проверку (нет: {what})": ("the new ffmpeg failed the check (missing: {what})",
                                                     "yeni ffmpeg denetimden geçemedi (eksik: {what})"),
    "контрольная сумма с сервера не похожа на SHA-256": ("the checksum from the server is not a SHA-256",
                                                        "sunucudaki sağlama toplamı SHA-256 değil"),
    "архив не совпал с контрольной суммой — он повреждён или подменён; ничего не установлено":
        ("the archive does not match the checksum — it is damaged or tampered with; nothing was installed",
         "arşiv sağlama toplamıyla uyuşmuyor — bozuk veya değiştirilmiş; hiçbir şey kurulmadı"),
    "в архиве не найден bin/ffmpeg.exe": ("bin/ffmpeg.exe not found in the archive", "arşivde bin/ffmpeg.exe bulunamadı"),
    "архив подозрительно большой — загрузка остановлена": ("the archive is suspiciously large — download stopped",
                                                          "arşiv şüpheli derecede büyük — indirme durduruldu"),
    "загрузка отменена": ("download cancelled", "indirme iptal edildi"),
}


HELP_HEADERS = {
    "ru": ("ЧТО ЭТО", "ВКЛАДКА «ПАКЕТНАЯ КОНВЕРТАЦИЯ»", "ВКЛАДКА «КОНВЕРТАЦИЯ КАРТИНКИ В ВИДЕО»", "ОДНА КАРТИНКА = ОДИН КАДР",
           "АВТОКОНВЕРТЕР — один или несколько файлов", "ОБЩЕЕ ДЛЯ ВСЕХ ВКЛАДОК",
           "ЕСЛИ ЧТО-ТО НЕ ТАК", "ЧТО НОВОГО В 2.3.2", "ЧТО НОВОГО В 2.3.1",
           "ЧТО НОВОГО В 2.2",
           "ЧТО НОВОГО В 2.1", "АВТОРЫ"),
    "en": ("WHAT IT IS", "THE “BATCH CONVERSION” TAB", "THE “IMAGE TO VIDEO” TAB", "ONE IMAGE = ONE FRAME",
           "AUTO CONVERTER — one or several files", "COMMON TO ALL TABS",
           "IF SOMETHING GOES WRONG", "WHAT'S NEW IN 2.3.2", "WHAT'S NEW IN 2.3.1",
           "WHAT'S NEW IN 2.2",
           "WHAT'S NEW IN 2.1", "AUTHORS"),
    "tr": ("BU NEDİR", "“TOPLU DÖNÜŞTÜRME” SEKMESİ", "“RESİMDEN VİDEOYA” SEKMESİ", "BİR RESİM = BİR KARE",
           "OTOMATİK DÖNÜŞTÜRÜCÜ — bir ya da birkaç dosya", "TÜM SEKMELER İÇİN ORTAK",
           "BİR SORUN OLURSA", "2.3.2 SÜRÜMÜNDEKİ YENİLİKLER", "2.3.1 SÜRÜMÜNDEKİ YENİLİKLER",
           "2.2 SÜRÜMÜNDEKİ YENİLİKLER",
           "2.1 SÜRÜMÜNDEKİ YENİLİKLER", "YAZARLAR"),
}


HELP_EN = """\
WHAT IT IS

TransFormator converts images from one format to another and builds videos
from images. Everything runs on this computer: no internet is needed,
nothing is sent anywhere, nothing is installed. The only exception is the
“Check for update” and “Update ffmpeg” buttons in “Codecs…”, and only when
you press them.


THE “BATCH CONVERSION” TAB — an image to another format

1. “Browse…” — choose the folder with the source files. All files in it are
   ticked (☑) at once.
2. Click the box on the left to untick a file you don't need.
   “Select all” / “Select none” work for the whole folder. The tick
   “include subfolders” adds files from subfolders.
3. “Save as” — 22 formats:
     • common: jpg, png, webp, avif, heic, bmp, tiff, gif, ico, pdf;
     • heic — the iPhone photo format;
     • for print and exchange: jp2 (JPEG 2000), tga, pcx, eps, sgi, dds;
     • uncompressed, “raw”: ppm, pgm (grey), pbm (b/w), xbm, qoi, icns.
4. “Quality” (50–100) applies to jpg, webp, avif, heic, jp2 and tiff. 90 is sensible.
5. “Size” — shrink images: the long side is no bigger than 1920, 1280…
   pixels. “as is” — unchanged. Small images are never enlarged.
6. “keep photo data” — copy the date, camera and so on from the photo.
   GPS coordinates are always removed. The rotation of phone photos and
   the colour profile (iPhone, for example) are kept in any case.
7. “Rewrite the file?” — on: write into the existing format folder,
   replacing files with the same names; off: create a new folder “jpg (1)”.
8. “Convert”.

Animated GIF and multi-page TIFF: every frame becomes a separate file,
photo_frame01.png, photo_frame02.png…

Where the result goes:
    was:    C:\\Photos\\Shots
    now:    C:\\Photos\\jpg        (next to the source folder)

If the jpg folder already exists, the “Rewrite the file?” switch decides.
If the source folder ITSELF is named jpg, the program shows “You are trying
to overwrite a source file — choose another format” and changes nothing.
If two source files produce the same name, the second becomes “name (1).jpg”,
the third “name (2).jpg”, and so on.

A PDF is a document, not an image. Each page is saved as a separate file:
Scan_page01.jpg, Scan_page02.jpg…
Transparency becomes a white background in jpg, bmp or pdf.


THE “IMAGE TO VIDEO” TAB — images to a video

1. “Browse…” — the folder with images, ticks work the same way.
2. “Format”: mp4 (plays everywhere), mkv (same in another container),
   mov (Apple and editing software), webm (open, for browsers),
   mpg (MPEG-2 — old players, DVD), avi (the oldest).
3. “Resolution”: 720p, FullHD, 2K, 4K — or “as is”, then the frame size
   comes from the first image.
4. “Frames per second”: 10, 15, 20, 23.97, 24, 25, 29.97, 30, 60 (25 by default).
5. “Bitrate (kbit/s)”: “Auto” keeps constant quality; 15000 (default) —
   excellent quality, big file; 3000–8000 — for the web and phones;
   200–1024 — small files, lower quality.
6. “Frame” — how an image fits the frame: with borders, cropped or stretched.
7. “Each image lasts” — “1 frame” (frame-by-frame animation) or 0.5–10
   seconds per image (slide show).
8. “Rewrite the file?” — on: replace an existing video; off: “Frames (1).mp4”,
   “Frames (2).mp4”… appear next to it.
9. “Convert”.
If a video with the same name already exists, the switch decides.

ONE IMAGE = ONE FRAME (when “Each image lasts: 1 frame”).
    100 images at 25 fps — 4 seconds of video,
    100 images at 2 s each — 200 seconds (slide show).
All frames of an animated GIF and all pages of a PDF go into the video in order.

Where the result goes:
    was:    C:\\Footage\\Frames
    now:    C:\\Footage\\mp4\\Frames.mp4

Files are ordered “naturally”: frame_2 comes before frame_10, no need to
add leading zeros. With subfolders — folder by folder, then by name.
If you cancel or an error occurs, the unfinished video is deleted and an
older file with the same name stays intact.


AUTO CONVERTER — one or several files

1. Choose “Save as”, “Quality” and “Size” — they are remembered.
2. Drop files into the big orange area (or “Choose files…”, or copy files
   in Explorer and press Ctrl+V).
3. Everything converts by itself. The result appears NEXT TO the source:
     C:\\Photos\\photo.heic  →  C:\\Photos\\photo.jpg
4. PDFs are fine: every page becomes a separate file next to it.
5. The “Rewrite the file?” switch: on — replaces an existing file with the
   same name; off — photo (1).jpg, photo (2).jpg… appear next to it. Source
   files are never overwritten: if the result would coincide with a source
   file (jpg → jpg), the program shows “You are trying to overwrite a source
   file — choose another format” and changes nothing.
6. “window always on top” keeps the program above other windows (Windows only).
7. If you drop files onto the auto-conversion desktop shortcut or choose it
   in “Send to”, the program starts, converts the files to the saved format
   and closes. The window is hidden; it appears only if conversion fails.
   If a window is already open, it is not brought up or closed — the files
   are processed in the background.
8. On Windows, the Auto converter tab has a switch for the desktop shortcut
   and the “Send to” item. Turn it on to create them; turn it off to remove
   them. If the shortcuts already exist, the switch is on.

One program — one window: starting it again brings up the open copy.


COMMON TO ALL TABS

• “Cancel” stops the work; files already done are kept.
• If the format folder (or the video) already exists, the “Rewrite the file?”
  switch decides: on — replace the ready result; off — “(1)”, “(2)”… appear
  next to it. In batch conversion the new folder also gets “(1)”.
• The log at the bottom shows what was done, what was skipped and why.
• Formats, folders, fps, bitrate, theme and language are remembered.
• The language is chosen at the top right: Русский, English, Türkçe.


IF SOMETHING GOES WRONG

• “skipped” in the log — the file is not an image, is broken or protected.
• “the image is too large” — over 500 megapixels: such files are not
  opened so that the program does not run out of memory and hang.
• Rare formats (EXR, DPX, HDR, JPEG-LS…) are opened via ffmpeg; from RAW
  (CR2, NEF, ARW, DNG…) the JPEG copy embedded in the photo is used. If a
  format does not open, the log says what the file is and what is missing;
  “Codecs…” shows what is available and updates ffmpeg from the official
  site (gyan.dev, checksum verified). The built-in ffmpeg stays as a
  fallback: “Back to built-in” undoes the update.
• MPG (MPEG-2) works best at 720p and FullHD; for 2K and 4K take mp4.
• Self-check without a window: TransFormator --selftest (on Windows —
  TransFormator.exe --selftest), the report converter_selftest.txt appears
  in the temporary folder.


WHAT'S NEW IN 2.3.2

• “Batch conversion” and “Image to video” now show a preview: click a file and
  the right pane shows the image, the first frame of GIF/TIFF/WebP, or the first
  page of a PDF; the name, format, size and dimensions appear below.
• The selection tick moved to the first column; next to it “Name”, “Type”, “Size”.
• The preview pane is as tall as the file list; drag its border to change the
  width (400 px by default). The width is remembered separately for each tab.
• Previews load in the background; if a file cannot be opened, “Preview unavailable”
  is shown.


WHAT'S NEW IN 2.3.1

• Auto conversion from the desktop shortcut and “Send to”: files are converted
  to the saved format. The window stays hidden when started by the shortcut
  and opens only if conversion fails.
• On Windows, the Auto converter tab has a switch for the desktop shortcut
  and the “Send to” item: turning it on creates them, turning it off removes
  them.
• On the Auto converter tab, the “Rewrite the file?” switch replaces an
  existing file when on and creates “(1)”, “(2)”… when off; the “name taken”
  hint was removed.
• Source files are protected: trying to overwrite one shows a popup message
  and nothing is replaced; “(1)”, “(2)” work in video and batch conversion too.
• The “Rewrite the file?” switch was added to video and batch conversion too:
  no dialog, the switch itself chooses overwrite or “(1)”.
• If the program is already open, its window is not brought up or closed:
  the files are processed in the background.
• Tab order: “Auto converter” → “Batch conversion” → “Image to video”.


WHAT'S NEW IN 2.2

• The program now runs not only on Windows but also on Linux (Ubuntu 22.04
  and newer): one program file with ffmpeg inside. Dragging files and
  pasting from the clipboard (Ctrl+V) work there too; “open folder” uses the
  file manager.
• ffmpeg update on request is Windows-only (on Linux update the program
  itself). All other codecs, HEIC, PDF and rare formats are the same.
• On Linux there is no “window always on top”: Tk cannot do it there.


WHAT'S NEW IN 2.1

• Source files are protected: the program never writes into the folder
  where they are, and “clear” deletes only images.
• Phone photos are no longer sideways; iPhone (Display P3) and CMYK colours
  no longer fade; the shooting date is kept, GPS is not.
• New: “Size”, all frames of GIF/TIFF, slide show, natural sorting,
  three languages.
• “Codecs…”: what is available and what is missing, ffmpeg update on
  request; RAW, EXR and other rare formats open, an unknown file is
  explained in the log.
• The program is smaller: extra libraries and the second ffmpeg are gone.
• 2.1.1: Ilya Belykh (Mrak) added to the authors.


AUTHORS

Idea and implementation — Alexey Kudrya (Alex A. Lex).
Verification and additions — Ilya Belykh (Mrak)
Programming — AI DeepSeek (lead agent).
Fixes after the audit — Claude (Anthropic).

Version %VERSION% · 16.12.2026
"""


HELP_TR = """\
BU NEDİR

TransFormator resimleri bir biçimden diğerine dönüştürür ve resimlerden
video oluşturur. Her şey bu bilgisayarda çalışır: internet gerekmez,
hiçbir şey gönderilmez, hiçbir şey kurulmaz. Tek istisna «Kodekler…»
penceresindeki «Güncellemeyi denetle» ve «ffmpeg'i güncelle» düğmeleridir;
yalnızca basıldığında çalışırlar.


“TOPLU DÖNÜŞTÜRME” SEKMESİ — resmi başka biçime

1. “Gözat…” — kaynak dosyaların bulunduğu klasörü seçin. İçindeki tüm
   dosyalar hemen işaretlenir (☑).
2. Gerekmeyen dosyanın işaretini kaldırmak için soldaki kutuya tıklayın.
   “Tümünü seç” / “Hiçbirini seçme” tüm klasör için çalışır.
   “alt klasörler dahil” alt klasörlerdeki dosyaları da ekler.
3. “Kayıt biçimi” — 22 biçim:
     • yaygın: jpg, png, webp, avif, heic, bmp, tiff, gif, ico, pdf;
     • heic — iPhone fotoğraf biçimi;
     • baskı ve paylaşım için: jp2 (JPEG 2000), tga, pcx, eps, sgi, dds;
     • sıkıştırmasız: ppm, pgm (gri), pbm (s/b), xbm, qoi, icns.
4. “Kalite” (50–100) jpg, webp, avif, heic, jp2 ve tiff için geçerlidir. 90 uygundur.
5. “Boyut” — resimleri küçült: uzun kenar 1920, 1280… pikselden büyük olmaz.
   “olduğu gibi” — değişmez. Küçük resimler asla büyütülmez.
6. “çekim bilgilerini koru” — tarih, kamera vb. bilgileri aktarır.
   GPS koordinatları her zaman silinir. Telefon fotoğraflarının yönü ve
   renk profili (örneğin iPhone) her durumda korunur.
7. “Dosyanın üzerine yaz?” — açık: mevcut biçim klasörüne yaz, aynı adlı
   dosyaları değiştir; kapalı: yanına “jpg (1)” klasörü oluştur.
8. “Dönüştür”.

Hareketli GIF ve çok sayfalı TIFF: her kare ayrı dosya olur,
foto_kare01.png, foto_kare02.png…

Sonuç nereye gider:
    önce:   C:\\Fotolar\\Çekimler
    sonra:  C:\\Fotolar\\jpg        (kaynak klasörün yanında)

jpg klasörü zaten varsa “Dosyanın üzerine yaz?” anahtarı belirler.
Kaynak klasörün KENDİ adı jpg ise program “Kaynak dosyanın üzerine yazmaya
çalışıyorsunuz — başka bir biçim seçin” mesajını gösterir ve hiçbir şeye
dokunmaz.
İki kaynak dosya aynı adı üretirse ikincisi “ad (1).jpg”, üçüncüsü
“ad (2).jpg” olur.

PDF bir belgedir, resim değil. Her sayfa ayrı dosya olarak kaydedilir:
Tarama_sayfa01.jpg, Tarama_sayfa02.jpg…
Saydamlık jpg, bmp veya pdf'te beyaz arka plana dönüşür.


“RESİMDEN VİDEOYA” SEKMESİ — resimlerden video

1. “Gözat…” — resimlerin bulunduğu klasör, işaretler aynı şekilde.
2. “Biçim”: mp4 (her yerde oynar), mkv (başka kapta aynısı),
   mov (Apple ve kurgu programları), webm (açık, tarayıcı için),
   mpg (MPEG-2 — eski oynatıcılar, DVD), avi (en eskisi).
3. “Çözünürlük”: 720p, FullHD, 2K, 4K — ya da “olduğu gibi”, o zaman kare
   boyutu ilk resimden alınır.
4. “Saniyedeki kare”: 10, 15, 20, 23.97, 24, 25, 29.97, 30, 60 (varsayılan 25).
5. “Bit hızı (kbit/sn)”: “Otomatik” sabit kalite tutar; 15000 (varsayılan) —
   mükemmel kalite, büyük dosya; 3000–8000 — internet ve telefon için;
   200–1024 — küçük dosyalar, daha düşük kalite.
6. “Kare” — resim kareye nasıl yerleşir: kenar boşluklu, kırpılarak ya da uzatılarak.
7. “Her resim süresi” — “1 kare” (kare kare animasyon) ya da resim başına
   0,5–10 saniye (slayt gösterisi).
8. “Dosyanın üzerine yaz?” — açık: mevcut videoyu değiştir; kapalı: yanına
   “Kareler (1).mp4”, “Kareler (2).mp4”… oluştur.
9. “Dönüştür”.
Aynı adlı video zaten varsa anahtar belirler.

BİR RESİM = BİR KARE (“Her resim süresi: 1 kare” iken).
    25 kare/sn'de 100 resim — 4 saniyelik video,
    her biri 2 sn olan 100 resim — 200 saniye (slayt gösterisi).
Hareketli GIF'in tüm kareleri ve PDF'in tüm sayfaları sırayla videoya girer.

Sonuç nereye gider:
    önce:   C:\\Çekim\\Kareler
    sonra:  C:\\Çekim\\mp4\\Kareler.mp4

Dosyalar “doğal” sırayla gelir: kare_2, kare_10'dan önce gelir; başına sıfır
eklemeye gerek yok. Alt klasörlerle — önce klasöre, sonra ada göre.
İptal ya da hata olursa yarım kalan video silinir, aynı adlı eski dosya
bozulmaz.


OTOMATİK DÖNÜŞTÜRÜCÜ — bir ya da birkaç dosya

1. “Kayıt biçimi”, “Kalite” ve “Boyut”u seçin — hatırlanır.
2. Dosyaları büyük turuncu alana bırakın (ya da “Dosya seç…”, ya da
   Gezgin'de kopyalayıp Ctrl+V'ye basın).
3. Her şey kendiliğinden dönüşür. Sonuç kaynağın YANINDA oluşur:
     C:\\Fotolar\\foto.heic  →  C:\\Fotolar\\foto.jpg
4. PDF bırakılabilir: her sayfa yanında ayrı dosya olur.
5. “Dosyanın üzerine yaz?” anahtarı: açık — aynı adlı mevcut dosyayı değiştirir;
   kapalı — yanına foto (1).jpg, foto (2).jpg… oluşur. Kaynak dosyalar asla
   ezilmez: sonuç bir kaynak dosyayla aynı olacaksa (jpg → jpg) program
   “Kaynak dosyanın üzerine yazmaya çalışıyorsunuz — başka bir biçim seçin”
   mesajını gösterir ve hiçbir şeyi değiştirmez.
6. “pencere her zaman üstte” programı diğer pencerelerin üstünde tutar
   (yalnızca Windows).
7. Dosyaları otomatik dönüştürme masaüstü kısayoluna bırakırsanız ya da
   “Gönder” menüsünde seçerseniz, program başlar, dosyaları kayıtlı biçime
   dönüştürür ve kapanır. Pencere gizli kalır; yalnızca dönüştürme başarısız
   olursa açılır. Pencere zaten açıksa öne gelmez ve kapanmaz — dosyalar
   arka planda işlenir.
8. Windows'ta “Otomatik dönüştürücü” sekmesinde masaüstü kısayolu ve “Gönder”
   öğesi için bir anahtar vardır. Açmak onları oluşturur, kapatmak kaldırır.
   Kısayollar zaten varsa anahtar açıktır.

Bir program — bir pencere: yeniden başlatmak açık kopyayı öne getirir.


TÜM SEKMELER İÇİN ORTAK

• “İptal” işi durdurur; bitmiş dosyalar kalır.
• Biçim klasörü (ya da video) zaten varsa “Dosyanın üzerine yaz?” anahtarı
  belirler: açık — hazır sonucu değiştir; kapalı — yanına “(1)”, “(2)”…
  oluşur. Toplu dönüştürmede yeni klasör de “(1)” alır.
• Alttaki günlük ne yapıldığını, neyin atlandığını ve nedenini gösterir.
• Biçimler, klasörler, kare/sn, bit hızı, tema ve dil hatırlanır.
• Dil sağ üstten seçilir: Русский, English, Türkçe.


BİR SORUN OLURSA

• Günlükte “atlandı” — dosya resim değil, bozuk ya da korumalı.
• “resim çok büyük” — 500 megapikselden fazla: programın belleği
  tüketip donmaması için bu dosyalar açılmaz.
• Nadir biçimler (EXR, DPX, HDR, JPEG-LS…) ffmpeg ile açılır; RAW
  dosyalarından (CR2, NEF, ARW, DNG…) fotoğrafın içindeki JPEG kopyası
  alınır. Bir biçim açılmazsa günlük dosyanın ne olduğunu ve neyin eksik
  olduğunu söyler; «Kodekler…» neyin olduğunu gösterir ve ffmpeg'i resmi
  siteden (gyan.dev, sağlama toplamı denetimiyle) günceller. Yerleşik ffmpeg
  yedek olarak kalır: «Yerleşiğe dön» güncellemeyi geri alır.
• MPG (MPEG-2) en iyi 720p ve FullHD'de çalışır; 2K ve 4K için mp4 seçin.
• Pencere olmadan kendi kendini sınama: TransFormator --selftest (Windows'ta
  TransFormator.exe --selftest), rapor geçici klasördeki
  converter_selftest.txt dosyasında.


2.3.2 SÜRÜMÜNDEKİ YENİLİKLER

• “Toplu dönüştürme” ve “Resimden videoya” sekmelerinde önizleme var: bir
  dosyaya tıklayın, sağdaki bölmede resim, GIF/TIFF/WebP'nin ilk karesi veya
  PDF'nin ilk sayfası görünür; altında ad, biçim, boyut ve ölçüler yazılır.
• Seçim işareti ilk sütuna taşındı; yanında “Ad”, “Tür”, “Boyut” var.
• Önizleme bölmesi dosya listesiyle aynı yüksekliktedir; genişliğini fareyle
  sürükleyerek değiştirebilirsiniz (varsayılan 400 px). Genişlik her sekme için
  ayrı saklanır.
• Önizlemeler arka planda yüklenir; dosya açılamazsa “Önizleme kullanılamıyor”
  yazılır.


2.3.1 SÜRÜMÜNDEKİ YENİLİKLER

• Masaüstü kısayolu ve “Gönder” menüsünden otomatik dönüştürme: dosyalar
  kayıtlı biçime dönüştürülür. Kısayoldan başlatıldığında pencere gizli kalır,
  yalnızca dönüştürme başarısız olursa açılır.
• Windows'ta “Otomatik dönüştürücü” sekmesinde masaüstü kısayolu ve “Gönder”
  öğesi için anahtar vardır: açmak oluşturur, kapatmak kaldırır.
• “Otomatik dönüştürücü” sekmesindeki “Dosyanın üzerine yaz?” anahtarı açıkken
  mevcut dosyayı değiştirir, kapalıyken yanına “(1)”, “(2)”… oluşturur;
  “ad dolu” ipucu kaldırıldı.
• Kaynak dosyalar korunur: üzerine yazma denemesi açılır mesaj gösterir ve
  hiçbir şey değiştirilmez; “(1)”, “(2)” video ve toplu dönüştürmede de çalışır.
• “Dosyanın üzerine yaz?” anahtarı video ve toplu dönüştürmeye de eklendi;
  soru sormaz, anahtar kendisi “üzerine yaz” ya da “(1)” seçer.
• Program zaten açıksa penceresi öne gelmez ve kapanmaz: dosyalar arka planda
  işlenir.
• Sekme sırası: “Otomatik dönüştürücü” → “Toplu dönüştürme” →
  “Resimden videoya”.


2.2 SÜRÜMÜNDEKİ YENİLİKLER

• Program artık yalnızca Windows'ta değil Linux'ta da (Ubuntu 22.04 ve üstü)
  çalışır: ffmpeg içeren tek program dosyası. Dosya sürüklemek ve panodan
  yapıştırmak (Ctrl+V) orada da çalışır; “klasörü aç” dosya yöneticisini açar.
• ffmpeg'i düğmeyle güncelleme yalnızca Windows'ta (Linux'ta programın yeni
  sürümü indirilir). Diğer kodekler, HEIC, PDF ve nadir biçimler aynı.
• Linux'ta “pencere her zaman üstte” yok: Tk bunu orada yapamıyor.


2.1 SÜRÜMÜNDEKİ YENİLİKLER

• Kaynak dosyalar korunuyor: program bulundukları klasöre asla yazmaz,
  “temizle” yalnızca resimleri siler.
• Telefon fotoğrafları artık yan durmuyor; iPhone (Display P3) ve CMYK
  renkleri solmuyor; çekim tarihi korunur, GPS korunmaz.
• Yeni: “Boyut”, GIF/TIFF'in tüm kareleri, slayt gösterisi, doğal
  sıralama, üç dil.
• «Kodekler…»: ne var, ne eksik; istek üzerine ffmpeg güncellemesi; RAW,
  EXR ve diğer nadir biçimler açılır, bilinmeyen dosya günlükte açıklanır.
• Program küçüldü: gereksiz kütüphaneler ve ikinci ffmpeg kaldırıldı.
• 2.1.1: yazarlara İlya Belykh (Mrak) eklendi.


YAZARLAR

Fikir ve uygulama — Alexey Kudrya (Alex A. Lex).
Doğrulama ve eklemeler — İlya Belykh (Mrak)
Programlama — AI DeepSeek (lead ajanı).
Denetim sonrası düzeltmeler — Claude (Anthropic).

Sürüm %VERSION% · 16.12.2026
"""

HELP = {"en": HELP_EN, "tr": HELP_TR}
