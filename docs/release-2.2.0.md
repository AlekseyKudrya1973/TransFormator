# TransFormator 2.2.0 — теперь и в Linux

Версия 2.2.0 добавляет **Linux (Ubuntu 22.04 и новее)** и сохраняет всё, что было
в Windows. Один файл, внутри ffmpeg, Pillow, PyMuPDF и HEIC — ничего
устанавливать не нужно.

## Что нового

- **Linux (Ubuntu 22.04+ x64)**: один файл `TransFormator`, запускается из
  распакованной папки. Перетаскивание файлов и вставка из буфера (Ctrl+V)
  работают, «Открыть папку» открывает файловый менеджер.
- **Одна копия программы в Linux**: второй запуск поднимает уже открытое окно
  (через unix-сокет; после падения «зависших» замков не остаётся).
- Окно больше не вылезает за край экрана (важно для ноутбуков 1366×768).
- Обновление ffmpeg по кнопке осталось **только в Windows**; в Linux ffmpeg
  лежит внутри программы и кнопок обновления нет.
- Windows-версия не изменилась по возможностям — только новые мелочи выше.

## Файлы

| Система | Файл | Что внутри |
|---|---|---|
| Windows 10/11 x64 | `TransFormator-2.2.0-windows-x64.zip` | `TransFormator.exe`, README.txt, LICENSE, LICENSES/ |
| Ubuntu 22.04+ x64 | `TransFormator-2.2.0-linux-x64.tar.gz` | `TransFormator`, README.txt, LICENSE, LICENSES/ |

Контрольные суммы SHA-256 обоих файлов — в приложенном `SHA256SUMS.txt`.

## Как запустить

**Windows.** Распакуйте zip, запустите `TransFormator.exe`. SmartScreen на чужом
компьютере может спросить «Подробнее» → «Выполнить всё равно» (файл без
цифровой подписи).

**Linux.** Распакуйте архив и запустите:

```bash
tar -xzf TransFormator-2.2.0-linux-x64.tar.gz
cd TransFormator-2.2.0-linux-x64
./TransFormator
```

Если файл не запускается двойным щелчком — `chmod +x TransFormator`.
Системный ffmpeg не нужен, он внутри. Проверено на Ubuntu 22.04 и 24.04.

## Проверки

- 9 файлов тестов, **527 проверок** в Windows и **528** в Linux — все зелёные.
- Windows: `build.cmd` (тесты → `TransFormator.exe` → самотест exe).
- Linux: `build.sh` (тесты под xvfb → PyInstaller → самотест → архив),
  собран на Ubuntu 22.04, проверен и на 24.04.
- Самотест: `TransFormator --selftest` → `РЕЗУЛЬТАТ: OK (TransFormator 2.2.0)`.
- Файлы в этом релизе собраны автоматически на GitHub Actions из тега
  `v2.2.0`: каждый шаг — тесты и самотест, как и при локальной сборке.

## Ограничения

- Только x86_64 (Windows и Linux). ARM и 32-бит не поддерживаются.
- В Linux нет галочки «окно поверх остальных» — Tk этого не умеет.
- Обновление ffmpeg по кнопке — только Windows.
- Лицензия — AGPL-3.0 (внутри PyMuPDF). FFmpeg: Windows — gyan.dev,
  Linux — статическая сборка johnvansickle.com; исходники —
  <https://ffmpeg.org/download.html>.
