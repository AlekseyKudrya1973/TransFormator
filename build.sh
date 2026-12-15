#!/usr/bin/env bash
# Пересборка TransFormator для Linux (Ubuntu 22.04 и новее).
#
# Что делает по шагам:
#   1. проверяет Python с tkinter;
#   2. создаёт окружение .venv-linux и ставит requirements-linux.txt;
#   3. если рядом нет статического ffmpeg — скачивает его, сверяет SHA-256;
#   4. гоняет все тесты (в том числе тест окна — под xvfb, если нет экрана);
#   5. собирает один файл TransFormator через PyInstaller;
#   6. проверяет готовый файл самотестом (--selftest);
#   7. кладёт рядом TransFormator и собирает архив для GitHub в release/.
#
# Первый запуск:  chmod +x build.sh && ./build.sh
# Windows собирается отдельно — build.cmd, он не изменился.

set -euo pipefail
cd "$(dirname "$0")"

# Статические сборки FFmpeg-Builds (BtbN). Берём ветку 8.1 и контрольную
# сумму из того же релиза: johnvansickle.com стал отдавать Cloudflare-заглушку.
FFMPEG_ASSET="ffmpeg-n8.1-latest-linux64-gpl-8.1.tar.xz"
FFMPEG_URL="https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/$FFMPEG_ASSET"
FFMPEG_SUMS="https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/checksums.sha256"
VENV=".venv-linux"
VERSION="$(grep -m1 '^VERSION = ' app.py | cut -d'"' -f2)"
PYTHON="${PYTHON:-python3}"

say() { printf '\n=== %s\n' "$*"; }
die() { printf '\nСБОРКА НЕ УДАЛАСЬ: %s\n' "$*" >&2; exit 1; }

# 1. Python и tkinter -------------------------------------------------------
say "Проверяю Python и tkinter"
command -v "$PYTHON" >/dev/null || die "нет python3 — sudo apt install python3 python3-venv python3-tk"
"$PYTHON" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' \
    || die "нужен Python 3.10 или новее (сейчас $("$PYTHON" -V 2>&1))"
"$PYTHON" -c 'import tkinter' 2>/dev/null || die "нет tkinter — sudo apt install python3-tk"
echo "python: $("$PYTHON" -V), tkinter есть"

# 2. Зависимости ------------------------------------------------------------
if [ ! -x "$VENV/bin/python" ]; then
    say "Создаю окружение $VENV"
    "$PYTHON" -m venv "$VENV" || die "не удалось создать venv — нужен пакет python3-venv"
fi
say "Ставлю зависимости"
"$VENV/bin/python" -m pip install -q --upgrade pip
"$VENV/bin/python" -m pip install -q -r requirements-linux.txt

# 3. Статический ffmpeg -----------------------------------------------------
if [ ! -x ./ffmpeg ]; then
    say "Скачиваю статический ffmpeg"
    mkdir -p .tools
    tmp=".tools/ffmpeg.tar.xz"
    sums=".tools/ffmpeg-checksums.sha256"
    curl -L --fail --max-time 600 -o "$sums" "$FFMPEG_SUMS" \
        || die "не удалось скачать контрольные суммы ffmpeg"
    expected="$(awk -v f="$FFMPEG_ASSET" '$2 == f {print $1}' "$sums")"
    [ -n "$expected" ] || die "в checksums.sha256 нет $FFMPEG_ASSET"
    curl -L --fail --max-time 600 -o "$tmp" "$FFMPEG_URL" \
        || die "не удалось скачать ffmpeg (нужен интернет один раз; можно положить свой файл ffmpeg рядом с build.sh)"
    echo "$expected  $tmp" | sha256sum -c - || die "контрольная сумма ffmpeg не совпала"
    rm -rf .tools/ffmpeg-extract
    mkdir -p .tools/ffmpeg-extract
    tar -xJf "$tmp" -C .tools/ffmpeg-extract
    found="$(find .tools/ffmpeg-extract -type f -name ffmpeg | head -1)"
    [ -n "$found" ] || die "в архиве не нашёлся ffmpeg"
    cp "$found" ./ffmpeg
    chmod +x ./ffmpeg
fi
./ffmpeg -hide_banner -version >/dev/null || die "./ffmpeg не запускается"
echo "ffmpeg: $(./ffmpeg -hide_banner -version | head -1)"

# 4. Тесты ------------------------------------------------------------------
run_tests() {
    for t in core ui i18n codecs r1 r2 r3 r4 platform; do
        printf '  %-14s' "test_$t:"
        if ! "$@" "tests/test_$t.py" >".tools/test_$t.log" 2>&1; then
            tail -25 ".tools/test_$t.log"
            die "тест test_$t.py покраснел (полный лог .tools/test_$t.log)"
        fi
        tail -1 ".tools/test_$t.log"
    done
}

say "Гоняю тесты"
mkdir -p .tools
if [ -n "${DISPLAY:-}" ]; then
    run_tests "$VENV/bin/python"
elif command -v xvfb-run >/dev/null; then
    if command -v openbox >/dev/null; then
        run_tests xvfb-run -a bash -c 'openbox >/dev/null 2>&1 & sleep 0.6; exec "$@"' _ "$VENV/bin/python"
    else
        run_tests xvfb-run -a "$VENV/bin/python"
    fi
else
    echo "экрана и xvfb-run нет — тесты окна (test_ui, test_platform) пропущены"
    echo "поставьте: sudo apt install xvfb"
    for t in core i18n codecs r1 r2 r3 r4; do
        "$VENV/bin/python" "tests/test_$t.py" >".tools/test_$t.log" 2>&1 \
            || { tail -25 ".tools/test_$t.log"; die "тест test_$t.py покраснел"; }
        printf '  %-14s %s\n' "test_$t:" "$(tail -1 ".tools/test_$t.log")"
    done
fi

# 5. Сборка -----------------------------------------------------------------
say "Собираю TransFormator (PyInstaller)"
"$VENV/bin/python" -m PyInstaller --noconfirm --clean TransFormator.spec \
    >".tools/pyinstaller.log" 2>&1 || { tail -30 ".tools/pyinstaller.log"; die "PyInstaller"; }
[ -x dist/TransFormator ] || die "после сборки нет dist/TransFormator"

# 6. Самотест ---------------------------------------------------------------
say "Проверяю собранный файл самотестом"
selftest_dir="$(mktemp -d)"
report="$selftest_dir/converter_selftest.txt"
# Без экрана Tk-проверку не сделать: если есть xvfb-run, даём самотесту
# виртуальный экран (в CI и на серверах), иначе он сам пропустит окно.
if [ -z "${DISPLAY:-}" ] && command -v xvfb-run >/dev/null 2>&1; then
    TMPDIR="$selftest_dir" xvfb-run -a ./dist/TransFormator --selftest >/dev/null 2>&1 \
        || { [ -f "$report" ] && tail -20 "$report"; die "самотест вернул ошибку (см. $report)"; }
else
    TMPDIR="$selftest_dir" ./dist/TransFormator --selftest >/dev/null 2>&1 \
        || { [ -f "$report" ] && tail -20 "$report"; die "самотест вернул ошибку (см. $report)"; }
fi
grep -q "РЕЗУЛЬТАТ: OK" "$report" || { cat "$report"; die "самотест не сказал OK"; }
head -1 "$report"

# 7. Готовый файл и архив ---------------------------------------------------
cp -f dist/TransFormator ./TransFormator
chmod +x ./TransFormator
say "Собираю архив для GitHub"
pack="release/TransFormator-$VERSION-linux-x64"
rm -rf "$pack" "release/TransFormator-$VERSION-linux-x64.tar.gz"
mkdir -p "$pack/LICENSES"
cp dist/TransFormator README.txt LICENSE "$pack/"
cp LICENSES/*.txt "$pack/LICENSES/"
tar -czf "release/TransFormator-$VERSION-linux-x64.tar.gz" -C release "TransFormator-$VERSION-linux-x64"

say "Готово"
echo "файл:   ./TransFormator ($(du -h ./TransFormator | cut -f1))"
echo "архив:  release/TransFormator-$VERSION-linux-x64.tar.gz"
echo "sha256: $(sha256sum "release/TransFormator-$VERSION-linux-x64.tar.gz" | cut -d' ' -f1)"
