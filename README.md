# TransFormator

Конвертер картинок и сборщик видео из картинок для Windows. Один `.exe`, ничего
устанавливать не нужно: внутри уже есть ffmpeg, Pillow, PyMuPDF и HEIC.

![Главное окно: вкладка «Автоконвертер»](docs/main-window.png)

## Что умеет

- **«Изображения»** — папка целиком в другой формат: **22 формата** сохранения
  (`jpg, png, webp, avif, heic, jp2, tiff, bmp, gif, ico, pdf, tga, qoi, pcx,
  ppm, pgm, pbm, xbm, icns, dds, eps, sgi`), качество 50–100, уменьшение размера.
- **PDF постранично** и **все кадры GIF/TIFF/WebP** — каждый кадр отдельным файлом.
- **«Видео»** — картинки в `mp4`, `mkv`, `mov`, `webm`, `mpg`, `avi`; разрешение
  720p–4K; к/с 10–60 (включая точные 23.97 и 29.97); битрейт «Авто»…15000;
  «картинка держится N секунд» для слайд-шоу.
- **«Автоконвертер»** — перетащил файл (или Ctrl+V), и результат лёг **рядом
  с исходным**: `снимок.heic → снимок.jpg`, имя занято → `снимок_2.jpg`.
- **Три языка**: русский, English, Türkçe. Выбор запоминается.
- **«Кодеки…»** — что умеет эта копия (✓/✗), обновление ffmpeg по кнопке
  с официальной страницы сборок gyan.dev, проверка SHA-256 и пробной сборкой.
- **Редкие форматы**: EXR, DPX, HDR, JPEG-LS, PFM и другие — через ffmpeg;
  RAW с фотоаппаратов (CR2, CR3, NEF, ARW, DNG, ORF, RW2, RAF…) — берётся
  встроенная в снимок JPEG-копия.
- **Метаданные**: дата съёмки и камера переносятся, **GPS не переносится
  никогда**; цветовой профиль (Display P3, CMYK) переводится в sRGB там, где
  формат не держит ICC.
- **Исходники защищены**: программа никогда не пишет в папку, где они лежат;
  «очистить папку» удаляет только картинки; запись атомарная.
- Две темы, подсказки при наведении, одна копия программы.

![Справка: авторы](docs/help.png)

## Сборка из исходников

Нужен **Python 3.14+ (64-bit)** и Windows 10/11 x64.

```bat
python -m pip install -r requirements.txt
```

1. Скачайте `ffmpeg-release-essentials.zip` с <https://www.gyan.dev/ffmpeg/builds/>,
   возьмите оттуда `bin\ffmpeg.exe` и положите **рядом с `build.cmd`**.
2. Запустите `build.cmd` — он прогонит тесты, соберёт `dist\TransFormator.exe`
   и проверит готовый exe самотестом.

Можно и вручную:

```bat
python -X utf8 tests\test_core.py
python -X utf8 tests\test_ui.py
python -X utf8 tests\test_i18n.py
python -X utf8 tests\test_codecs.py
python -X utf8 tests\test_r1.py
python -X utf8 tests\test_r2.py
python -X utf8 tests\test_r3.py
python -X utf8 tests\test_r4.py
python -X utf8 -m PyInstaller --noconfirm --clean TransFormator.spec
dist\TransFormator.exe --selftest
```

`--selftest` пишет отчёт в `%TEMP%\converter_selftest.txt`.

## Проверки

В репозитории **8 файлов тестов, 513 проверок** — все зелёные на версии 2.1.1:

| Файл | Проверок |
|---|---|
| `tests/test_core.py` | 120 |
| `tests/test_ui.py` | 96 |
| `tests/test_i18n.py` | 58 |
| `tests/test_codecs.py` | 53 |
| `tests/test_r1.py` … `test_r4.py` | 36 + 96 + 38 + 16 |

Тесты не требуют windows-окна: Tk создаётся в скрытом режиме, файлы пишутся
во временные папки.

## Как устроено

| Файл | Что внутри |
|---|---|
| `app.py` | окно, вкладки, «Справка», «Кодеки…», темы, подсказки |
| `core.py` | вся работа с картинками и видео, без интерфейса |
| `codecs_tf.py` | кодеки, RAW/EXR через ffmpeg, обновление ffmpeg |
| `i18n.py` | переводы (ru → en, tr) и справка на трёх языках |
| `logo.py`, `make_icon.py` | значок и анимация «шестерёнка → кинолента» |
| `TransFormator.spec`, `build.cmd` | сборка PyInstaller |
| `tests/` | автоматические проверки |
| `LICENSES/` | лицензии сторонних компонентов |

## Ограничения

- Только **Windows 10/11 x64**.
- Нужно ~180 МБ свободного `%TEMP%` (onefile распаковывается при старте), первый
  экран ~3 с.
- Файл без цифровой подписи: SmartScreen на чужом ПК может спросить
  «Подробнее» → «Выполнить всё равно».
- DPI-манифеста нет — при масштабе 150–200 % интерфейс чуть мыльный.

## Лицензия

Программа распространяется под **GNU AGPL-3.0** — полный текст в [LICENSE](LICENSE).

Так вышло не по прихоти: внутри есть компоненты, которые требуют этого:

| Компонент | Лицензия |
|---|---|
| PyMuPDF / MuPDF (PDF) | **AGPL-3.0** |
| FFmpeg (gyan.dev, `--enable-gpl`) | **GPLv3**, исходники — <https://ffmpeg.org/download.html> |
| pillow-heif (x265 внутри) | GPLv2 / BSD-3 / LGPLv3 (см. `LICENSES/`) |
| Pillow, tkinterdnd2, Tcl/Tk, Python | MIT-CMU / MIT / BSD / PSF |

Полный разбор — в [`LICENSES/THIRD-PARTY.txt`](LICENSES/THIRD-PARTY.txt).
Если нужна закрытая или MIT-лицензия, потребуется коммерческая лицензия
PyMuPDF у Artifex.

## Авторы

- Идея, реализация — Алексей Кудря (Alex A. Lex).
- Верификация, дополнения - Илья Белых (Мрак)
- Программирование — AI DeepSeek (агент lead).
- Исправления по аудиту — Claude (Anthropic).
