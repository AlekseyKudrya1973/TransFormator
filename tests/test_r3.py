# -*- coding: utf-8 -*-
"""Ревью 2.1, круг 3.

R3-* — мои тесты к патчам astra третьего круга; B-* — тесты astra (текстом из её
заключения) к моим правкам второго и третьего кругов. Каждый обязан краснеть при откате.
"""
import os
import shutil
import sys
import threading
import time
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import test_r2 as h  # noqa: E402  (общие помощники; LOCALAPPDATA уже во временной папке)

core, codecs_tf, i18n, T = h.core, h.codecs_tf, h.i18n, h.T
from PIL import Image  # noqa: E402

check, fresh, pump = h.check, h.fresh, h.pump


def wait_until(root, cond, limit: float = 30.0) -> bool:
    end = time.time() + limit
    while time.time() < end:
        root.update()
        if cond():
            return True
        time.sleep(0.03)
    return False


def new_app():
    import app as ui
    ui.save_settings({"lang": "ru"})
    root = ui.App()
    root.withdraw()
    return ui, root


# ======================================================= мои тесты к патчам astra ===

def r3_closed_worker_blocks_reopen():
    store = h.own_store("r3w")
    first = h.install(Path(h.BUNDLED), "9.8", "r3w_old")
    snap = ((store / "active.json").read_bytes(), h.digest(first))
    z, _ = h.make_zip(h.variant_exe(), "r3w_new")
    srv = h._Srv(z.read_bytes())
    import urllib.request
    codecs_tf._get = lambda url, timeout=30: urllib.request.urlopen(url, timeout=timeout)
    entered, release = threading.Event(), threading.Event()

    def held_smoke(p):
        entered.set()
        release.wait(30)
        h.REAL_SMOKE(p)

    codecs_tf._smoke = held_smoke
    ui, root = new_app()
    errors = h.collector(root)
    try:
        root.open_codecs()
        win = root.codecs_win
        win.update_ff()
        first_worker = win.worker
        check(wait_until(root, entered.is_set), "первое обновление дошло до пробы")
        win.close()
        root.open_codecs()
        win2 = root.codecs_win
        win2.update_ff()
        busy = T("с кодеками уже идёт другая операция — дождитесь её конца")
        check(busy in win2.lbl.cget("text"), f"повторное окно сообщает о занятости ({win2.lbl.cget('text')[:60]})")
        check(root.codecs_worker is first_worker and first_worker.is_alive(), "приложение держит первый поток")
        with patch.object(ui.messagebox, "showinfo") as note:
            root.change_lang("en")
        check(root.restart is False and note.call_count == 1, "язык не меняется, пока поток жив")
        release.set()
        first_worker.join(30)
        check(((store / "active.json").read_bytes(), h.digest(codecs_tf.active_ffmpeg())) == snap,
              "закрытое окно отменило обновление — включён прежний")
        pump(root, 0.4)
        check(not errors(), f"фоновых ошибок Tk нет ({errors()[:60]})")
        win2.close()
    finally:
        release.set()
        srv.close()
        root._on_close()


def r3_cancel_after_manifest_tmp():
    store = h.own_store("r3c2")
    first = h.install(Path(h.BUNDLED), "9.8", "r3c2_old")
    snap = ((store / "active.json").read_bytes(), h.digest(first))
    stop = threading.Event()
    real_write = Path.write_text

    def write_then_cancel(self, *a, **kw):
        out = real_write(self, *a, **kw)
        if self.name == "active.tmp":
            stop.set()
        return out

    with patch.object(Path, "write_text", write_then_cancel):
        try:
            h.install(h.variant_exe(), "9.9", "r3c2_new", stop=stop)
            check(False, "отмена перед записью active.json должна сработать")
        except InterruptedError:
            check(True, "отмена перед записью active.json сработала")
    check(((store / "active.json").read_bytes(), h.digest(codecs_tf.active_ffmpeg())) == snap, "включён прежний")
    left = [d.name for d in store.iterdir() if d.name not in ("active.json", Path(first).parent.name)]
    check(not left, f"ни новой папки, ни active.tmp ({left})")


def r3_auto_result_vanished():
    ui, root = new_app()
    auto = root.auto_tab
    try:
        d = fresh("r3p")
        src = d / "a.png"
        Image.new("RGB", (8, 8)).save(src)
        made = d / "a.jpg"
        made.write_bytes(b"x")
        auto.busy = True
        real_stat = Path.stat

        def flaky(self, *a, **kw):
            if self.name == "a.jpg":
                raise OSError("tf: диск отключён")
            return real_stat(self, *a, **kw)

        with patch.object(Path, "stat", flaky):
            auto.queue.put(("ok", 1, 1, src, [made]))
            auto.queue.put(("done",))
            pump(root, 0.8)
        check(auto.busy is False, "пропавший результат не оставляет «Авто» занятой")
        log = auto.log.get("1.0", "end")
        check("(?)" in log, "в журнале размер «?»")
    finally:
        root._on_close()


def r3_back_label_invalid_locked_manifest():
    store = h.own_store("r3m")
    exe = Path(h.install(Path(h.BUNDLED), "9.9", "r3m"))
    data = bytearray(exe.read_bytes())
    data[-1] ^= 0xFF
    exe.write_bytes(bytes(data))                        # подменён: работает встроенный
    ui, root = new_app()
    try:
        root.open_codecs()
        win = root.codecs_win
        with open(store / "active.json", "rb"):        # запись не удаляется
            win.back()
            text = win.lbl.cget("text")
        check(core.find_ffmpeg() == h.BUNDLED, "работает встроенный")
        check(text == T("Не удалось удалить active.json. Работает встроенный ffmpeg."),
              f"надпись правдивая ({text[:60]})")
        win.close()
    finally:
        root._on_close()


def r3_build_clears_selector():
    lines = [ln.strip() for ln in (h.ROOT / "build.cmd").read_text(encoding="utf-8").splitlines()]
    first_test = next(i for i, ln in enumerate(lines) if ln.startswith("python") and "tests\\" in ln)
    clear = [i for i, ln in enumerate(lines) if ln.lower() in ('set "tf_only="', "set tf_only=")]
    check(bool(clear) and clear[0] < first_test, "build.cmd сбрасывает TF_ONLY до тестов")


# =================================== тесты astra к моим правкам кругов 2 и 3 ===

def b42_manual_starts_decline_both_directions():
    ui, root = new_app()
    hold = threading.Event()
    fake = threading.Thread(target=hold.wait, args=(30,), daemon=True)
    fake.start()
    msg = T("Сначала дождитесь окончания другой работы — программа делает одну за раз.")
    try:
        for busy_tab, other in ((root.tab_vid, root.tab_img), (root.tab_img, root.tab_vid)):
            busy_tab.worker = fake
            with patch.object(ui.messagebox, "showinfo") as note:
                other.start()
            check(note.call_count == 1 and msg in str(note.call_args) and other.worker is None,
                  f"{type(other).__name__}: вторая работа не начата, сказано подождать")
            busy_tab.worker = None
        root.auto_tab.pending.append(Path("x.png"))
        with patch.object(ui.messagebox, "showinfo") as note:
            root.tab_img.start()
        check(note.call_count == 1 and root.tab_img.worker is None, "ждущие файлы «Авто» тоже держат окно")
        root.auto_tab.pending.clear()
    finally:
        hold.set()
        root._on_close()


def b44_late_drop_preserves_accepted_bytes():
    ui, root = new_app()
    auto = root.auto_tab
    d = fresh("b44/Фото")
    Image.new("RGB", (64, 48), "white").save(d / "big.png")
    Image.new("RGB", (32, 24), "red").save(d / "кадр.png")
    Image.new("RGB", (32, 24), "blue").save(d / "кадр.jpg")
    original = (d / "кадр.jpg").read_bytes()
    gate = threading.Event()
    real = core.convert_one

    def held(src, *a, **kw):
        if Path(src).name == "big.png":
            gate.wait(30)
        return real(src, *a, **kw)

    try:
        auto.var_fmt.set("jpg")
        auto.var_over.set(True)
        with patch.object(core, "convert_one", held), \
                patch.object(ui.messagebox, "showwarning") as warn:
            auto.add_paths([str(d / "big.png"), str(d / "кадр.png")])
            check(wait_until(root, lambda: auto.busy and not auto.pending), "первая пачка пошла")
            auto.add_paths([str(d / "кадр.jpg")])
            check(d / "кадр.jpg" in auto.pending, "кадр.jpg принят в очередь")
            gate.set()
            check(wait_until(root, lambda: not auto.busy and not auto.pending), "обе пачки закончились")
        check(any("Вы пытаетесь перезаписать исходный файл" in str(call)
                  for call in warn.call_args_list),
              "попытка затронуть исходник показала сообщение")
        check((d / "кадр.jpg").read_bytes() == original, "принятый кадр.jpg не затёрт первой пачкой")
        # «Изображения» работает → бросок в «Авто» отклоняется явно, независимый — после окончания
        hold = threading.Event()
        fake = threading.Thread(target=hold.wait, args=(30,), daemon=True)
        fake.start()
        root.tab_img.worker = fake
        auto.add_paths([str(d / "big.png")])
        log = auto.log.get("1.0", "end")
        check(not auto.pending and T("Сейчас идёт другая работа — бросьте файлы после её окончания.") in log,
              "во время работы «Изображений» бросок отклонён с пояснением")
        hold.set()
        fake.join(5)
        root.tab_img.worker = None
        auto.add_paths([str(d / "big.png")])
        check(d / "big.png" in auto.pending or auto.busy, "после окончания независимый бросок принят")
        wait_until(root, lambda: not auto.busy and not auto.pending)
    finally:
        gate.set()
        root._on_close()


def b34_same_version_publish_keeps_old_live():
    store = h.own_store("b34")
    first = h.install(Path(h.BUNDLED), "9.9", "b34_a")
    (store / "ffmpeg-9.9-2").mkdir()
    (store / "ffmpeg-9.9-2" / "sentinel.txt").write_text("x", encoding="utf-8")
    old_json = (store / "active.json").read_bytes()
    seen = []
    real_replace = os.replace

    def spy(src, dst):
        if Path(dst).name == "active.json":
            import json
            pending = json.loads(Path(src).read_text(encoding="utf-8"))
            seen.append(((store / "active.json").read_bytes() == old_json, codecs_tf.active_ffmpeg() == first,
                         Path(pending["path"]).parent.name,
                         h.digest(pending["path"]) == pending["sha256"],
                         (store / "ffmpeg-9.9-2" / "sentinel.txt").exists()))
        return real_replace(src, dst)

    with patch.object(codecs_tf.os, "replace", spy):
        new = h.install(h.variant_exe(), "9.9", "b34_b")
    check(seen == [(True, True, "ffmpeg-9.9-3", True, True)], f"в момент записи обе версии на месте ({seen})")
    check(Path(new).parent.name == "ffmpeg-9.9-3" and codecs_tf.active_ffmpeg() == new, "включена -3")
    names = sorted(d.name for d in store.iterdir())
    check(names == ["active.json", "ffmpeg-9.9-3"], f"прочие убраны ({names})")
    with open(new, "rb"):                              # старая занята — публикация всё равно проходит
        newer = h.install(Path(h.BUNDLED), "9.9", "b34_c")
        check(codecs_tf.active_ffmpeg() == newer, "публикация при занятой прежней версии прошла")
    codecs_tf.use_bundled()
    check(sorted(d.name for d in store.iterdir()) == [], "после освобождения всё убирается")


def b37_ascii_versions_and_suffixes():
    store = h.own_store("b37")
    first = h.install(Path(h.BUNDLED), "9.8", "b37_old")
    z, sha = h.make_zip(Path(h.BUNDLED), "b37")
    for bad in ("٩.٩", "９.９", "9.٩", "", "9..9"):
        try:
            codecs_tf.install_ffmpeg(z, bad, sha)
            check(False, f"версия {bad!r} должна быть отвергнута")
        except RuntimeError as exc:
            check("непонятный ответ сервера" in str(exc), f"{bad!r}: отказ до установки")
    check(codecs_tf.active_ffmpeg() == first, "включён прежний")
    good = store / "ffmpeg-9.9-2" / "ffmpeg.exe"
    check(codecs_tf._installed_path(str(good)) == good, "ffmpeg-9.9-2 принимается")
    for bad in ("ffmpeg-9.9-٢", "ffmpeg-9.9-2-extra"):
        check(codecs_tf._installed_path(str(store / bad / "ffmpeg.exe")) is None, f"{bad} отвергается")
    check(codecs_tf._installed_path(str(h.WORK / "ffmpeg-9.9" / "ffmpeg.exe")) is None, "путь вне хранилища отвергается")


def main() -> int:
    i18n.set_lang("ru")
    for title, fn in (("R3-1. F14-W: закрытое окно и повторное", r3_closed_worker_blocks_reopen),
                      ("R3-2. F14-C2: отмена до записи active.json", r3_cancel_after_manifest_tmp),
                      ("R3-3. F4-P: результат «Авто» пропал", r3_auto_result_vanished),
                      ("R3-4. F14-M: надпись при занятой записи", r3_back_label_invalid_locked_manifest),
                      ("R3-5. F21-E: сборка сбрасывает TF_ONLY", r3_build_clears_selector),
                      ("B42. Одна работа за раз", b42_manual_starts_decline_both_directions),
                      ("B44. Поздний бросок не затирается", b44_late_drop_preserves_accepted_bytes),
                      ("B34. Переустановка той же версии", b34_same_version_publish_keeps_old_live),
                      ("B37. Версии только ASCII", b37_ascii_versions_and_suffixes)):
        only = os.environ.get("TF_ONLY")
        if only and not any(title.startswith(p + ".") for p in only.split(",")):
            continue
        h.section(title, fn)
    shutil.rmtree(h.WORK, ignore_errors=True)
    print("\nИтог:", "ВСЁ ХОРОШО" if h.fails == 0 else f"ПРОВАЛОВ: {h.fails}")
    return 1 if h.fails else 0


if __name__ == "__main__":
    sys.exit(main())
