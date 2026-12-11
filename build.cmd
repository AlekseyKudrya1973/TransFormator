@echo off
REM Пересборка TransFormator.exe после правок app.py / core.py / codecs_tf.py / i18n.py / logo.py
REM Нужно один раз:  python -m pip install -r requirements.txt
REM ffmpeg.exe должен лежать рядом (он попадёт внутрь exe).
chcp 65001 >nul
cd /d "%~dp0"
if not exist ffmpeg.exe (
  echo Нет ffmpeg.exe рядом с build.cmd - сборка невозможна.
  goto fail
)
if not exist icon.ico python -X utf8 logo.py || goto fail
if not exist icon.png python -X utf8 logo.py || goto fail
setlocal
set "TF_ONLY="
echo Тесты...
python -X utf8 tests\test_core.py || goto fail
python -X utf8 tests\test_ui.py || goto fail
python -X utf8 tests\test_i18n.py || goto fail
python -X utf8 tests\test_codecs.py || goto fail
python -X utf8 tests\test_r1.py || goto fail
python -X utf8 tests\test_r2.py || goto fail
python -X utf8 tests\test_r3.py || goto fail
python -X utf8 tests\test_r4.py || goto fail
echo Сборка TransFormator.exe ...
python -m PyInstaller --noconfirm --clean TransFormator.spec
if errorlevel 1 goto fail
echo Самопроверка собранного exe...
start "" /wait "dist\TransFormator.exe" --selftest
if errorlevel 1 goto fail
echo.
echo Готово: dist\TransFormator.exe
pause
exit /b 0

:fail
echo.
echo СБОРКА НЕ УДАЛАСЬ - смотрите сообщения выше.
pause
exit /b 1
