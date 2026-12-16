# TransFormator

<img src="icon.png" align="right" width="110" alt="Значок TransFormator">

![Версия 2.3.2](docs/badges/release.svg) ![Windows и Linux](docs/badges/platform.svg) ![Лицензия AGPL-3.0](docs/badges/license.svg) ![569 проверок](docs/badges/tests.svg)

**Скачать:** [Windows x64 (zip)](https://github.com/AlekseyKudrya1973/TransFormator/releases/download/v2.3.2/TransFormator-2.3.2-windows-x64.zip) · [Linux x64 (tar.gz)](https://github.com/AlekseyKudrya1973/TransFormator/releases/download/v2.3.2/TransFormator-2.3.2-linux-x64.tar.gz) · [все выпуски](https://github.com/AlekseyKudrya1973/TransFormator/releases)

Конвертер картинок и сборщик видео из картинок. Работает в **Windows** и **Linux
(Ubuntu)**. Один файл, ничего устанавливать не нужно: внутри уже есть ffmpeg,
Pillow, PyMuPDF и HEIC.

![Главное окно: вкладка «Автоконвертер»](docs/main-window.png)

## Скачать и запустить

| Система | Файл | Как запустить |
|---|---|---|
| Windows 10/11 x64 | [`TransFormator-2.3.2-windows-x64.zip`](https://github.com/AlekseyKudrya1973/TransFormator/releases/download/v2.3.2/TransFormator-2.3.2-windows-x64.zip) (внутри `.exe`) | распаковать, запустить `TransFormator.exe` |
| Ubuntu 22.04+ x64 | [`TransFormator-2.3.2-linux-x64.tar.gz`](https://github.com/AlekseyKudrya1973/TransFormator/releases/download/v2.3.2/TransFormator-2.3.2-linux-x64.tar.gz) | распаковать, затем `./TransFormator` |

В Linux, если файл не запускается двойным щелчком: `chmod +x TransFormator` и
запустить из терминала. Системный ffmpeg не нужен — он внутри программы.

Все выпуски: <https://github.com/AlekseyKudrya1973/TransFormator/releases>.
Файлы к релизу собираются автоматически на GitHub Actions из тега (`v2.3.2` →
Windows и Linux, с тестами и самотестом) — см. `.github/workflows/release.yml`.

![Так выглядит в Ubuntu 24.04](docs/linux-window.png)

Те же три языка, что и в Windows, — в Linux-сборке (снимки опубликованного
файла из Releases):

| Русский | Türkçe | English |
|---|---|---|
| ![Linux, русский](docs/linux-ru.png) | ![Linux, турецкий](docs/linux-tr.png) | ![Linux, английский](docs/linux-window.png) |

Справка переведена целиком — те же разделы на трёх языках:

| Русский | Türkçe | English |
|---|---|---|
| ![Справка, русский](docs/help-ru.png) | ![Справка, турецкий](docs/help-tr.png) | ![Справка, английский](docs/help-en.png) |

## Что умеет

- **«Автоконвертер»** — перетащил файл (или Ctrl+V), и результат лёг **рядом
  с исходным**: `снимок.heic → снимок.jpg`, имя занято → `снимок (1).jpg`.
  Переключатель «Переписывать файл?» включает замену готового файла; выключенный
  создаёт рядом `снимок (1).jpg`, `снимок (2).jpg`… Исходный файл не
  заменяется: при попытке перезаписать его программа покажет всплывающее сообщение
  «Вы пытаетесь перезаписать исходный файл — выберите другой формат».
- **Ярлык и «Отправить»** — если бросить файлы на ярлык «TransFormator —
  Автоконвертер» или выбрать этот пункт в контекстном меню «Отправить»,
  программа сконвертирует их в сохранённый формат. Если окно уже открыто,
  файлы передаются ему в фоне — оно не поднимается и не закрывается.
  При запуске ярлыком окно не показывается; откроется только при ошибке.
  На вкладке «Автоконвертер» (Windows) есть переключатель: включение создаёт
  ярлык и пункт «Отправить», выключение убирает их.
- **«Пакетная конвертация»** — папка целиком в другой формат: **22 формата** сохранения
  (`jpg, png, webp, avif, heic, jp2, tiff, bmp, gif, ico, pdf, tga, qoi, pcx,
  ppm, pgm, pbm, xbm, icns, dds, eps, sgi`), качество 50–100, уменьшение размера.
  Переключатель «Переписывать файл?»: включён — писать в существующую папку
  формата, выключен — создать `jpg (1)`. Если у двух файлов совпадёт имя,
  второй станет `имя (1).jpg`.
- **PDF постранично** и **все кадры GIF/TIFF/WebP** — каждый кадр отдельным файлом.
- **Просмотр файлов** — в «Пакетной конвертации» и «Конвертации Картинки в Видео»
  щёлкните строку: справа откроется картинка, первый кадр GIF/TIFF/WebP или
  первая страница PDF; внизу имя, формат, размер и размеры. Галочка выбора —
  в первой колонке. Ширину панели можно тянуть мышью; она запоминается
  отдельно для каждой вкладки.
- **«Конвертация Картинки в Видео»** — картинки в `mp4`, `mkv`, `mov`, `webm`, `mpg`, `avi`; разрешение
  720p–4K; к/с 10–60 (включая точные 23.97 и 29.97); битрейт «Авто»…15000;
  «картинка держится N секунд» для слайд-шоу; при совпадении имени видео —
  `Кадры (1).mp4`. Переключатель «Переписывать файл?»: включён — заменить
  видео, выключен — создать `(1)`.
- **Три языка**: русский, English, Türkçe. Выбор запоминается.
- **«Кодеки…»** — что умеет эта копия (✓/✗). Обновление ffmpeg по кнопке
  с официальной страницы сборок gyan.dev, проверка SHA-256 и пробной сборкой —
  **только в Windows** (в Linux ffmpeg лежит внутри программы).
- **Редкие форматы**: EXR, DPX, HDR, JPEG-LS, PFM и другие — через ffmpeg;
  RAW с фотоаппаратов (CR2, CR3, NEF, ARW, DNG, ORF, RW2, RAF…) — берётся
  встроенная в снимок JPEG-копия.
- **Метаданные**: дата съёмки и камера переносятся, **GPS не переносится
  никогда**; цветовой профиль (Display P3, CMYK) переводится в sRGB там, где
  формат не держит ICC.
- **Исходники защищены**: программа никогда не пишет в папку, где они лежат;
  переключатель «Переписывать файл?» решает, заменить готовое или создать
  `(1)`; запись атомарная.
- Две темы, подсказки при наведении, одна копия программы.

![Справка: авторы](docs/help.png)

## Сборка из исходников

### Windows

Нужен **Python 3.14+ (64-bit)** и Windows 10/11 x64.

```bat
python -m pip install -r requirements.txt
```

1. Скачайте `ffmpeg-release-essentials.zip` с <https://www.gyan.dev/ffmpeg/builds/>,
   возьмите оттуда `bin\ffmpeg.exe` и положите **рядом с `build.cmd`**.
2. Запустите `build.cmd` — он прогонит тесты, соберёт `dist\TransFormator.exe`
   и проверит готовый exe самотестом.

### Linux (Ubuntu)

Нужен **Python 3.10+** с tkinter: `sudo apt install python3 python3-venv python3-tk`.

```bash
chmod +x build.sh
./build.sh
```

Скрипт сам создаст окружение `.venv-linux`, поставит `requirements-linux.txt`,
скачает **статический ffmpeg** (SHA-256 проверяется), прогонит все тесты под
xvfb (если нет экрана), соберёт `TransFormator`, проверит его самотестом и
сложит архив в `release/`.

Можно и вручную:

```bash
python3 -m venv .venv-linux
.venv-linux/bin/pip install -r requirements-linux.txt
python3 -m PyInstaller --noconfirm --clean TransFormator.spec
dist/TransFormator --selftest
```

`--selftest` пишет отчёт `converter_selftest.txt` в папку временных файлов
(`%TEMP%` в Windows, `/tmp` в Linux).

## Проверки

На версии 2.3.2 — **9 файлов тестов, 569 проверок**, все зелёные
(Windows; Linux — CI, Ubuntu 22.04):

| Файл | Проверок | О чём |
|---|---|---|
| `tests/test_core.py` | 121 | конвертация, видео, PDF, HEIC, метаданные |
| `tests/test_ui.py` | 129 | настоящее окно: галочки, вкладки, работа мышью |
| `tests/test_i18n.py` | 64 | переводы ru/en/tr, справка |
| `tests/test_codecs.py` | 53 | таблица кодеков, редкие форматы |
| `tests/test_r1.py` … `test_r4.py` | 36 + 96 + 39 + 17 | регрессии аудита 2.1 |
| `tests/test_platform.py` | 14–15 | Windows/Linux: ffmpeg, буфер, мьютекс/сокет, окно «Кодеки» |

Тесты из блоков «обновление ffmpeg» в Linux помечаются «ПРОПУЩЕНО»: эта
возможность есть только в Windows.

## Как устроено

| Файл | Что внутри |
|---|---|
| `app.py` | окно, вкладки, «Справка», «Кодеки…», темы, подсказки |
| `core.py` | вся работа с картинками и видео, без интерфейса |
| `codecs_tf.py` | кодеки, RAW/EXR через ffmpeg, обновление ffmpeg (Windows) |
| `i18n.py` | переводы (ru → en, tr) и справка на трёх языках |
| `logo.py`, `make_icon.py` | значок и анимация «шестерёнка → кинолента» |
| `TransFormator.spec` | сборка PyInstaller для обеих систем |
| `build.cmd`, `build.sh` | сборка в Windows и Linux |
| `requirements.txt`, `requirements-linux.txt` | зависимости |
| `tests/` | автоматические проверки |
| `LICENSES/` | лицензии сторонних компонентов |

## Ограничения

- **Windows 10/11 x64** и **Linux x86_64** (Ubuntu 22.04 и новее). ARM и 32-бит
  не поддерживаются.
- Нужно ~180 МБ свободного `%TEMP%` в Windows (`onefile` распаковывается при
  старте), первый экран ~3 с.
- Файл без цифровой подписи: SmartScreen на чужом ПК может спросить
  «Подробнее» → «Выполнить всё равно».
- В Linux нет переключателя «окно поверх остальных» — Tk этого не умеет.
- Ярлык на рабочем столе и пункт «Отправить» — только Windows; в Linux
  переключатель ярлыка скрыт.
- DPI-манифеста нет — при масштабе 150–200 % интерфейс чуть мыльный.

## Лицензия

Программа распространяется под **GNU AGPL-3.0** — полный текст в [LICENSE](LICENSE).

Так вышло не по прихоти: внутри есть компоненты, которые требуют этого:

| Компонент | Лицензия |
|---|---|
| PyMuPDF / MuPDF (PDF) | **AGPL-3.0** |
| FFmpeg (Windows — gyan.dev; Linux — статическая сборка FFmpeg-Builds/BtbN, ветка 8.1) | **GPLv3**, исходники — <https://ffmpeg.org/download.html> |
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
