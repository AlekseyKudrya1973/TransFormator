# -*- coding: utf-8 -*-
"""Ревью 2.1, круг 4: мои тесты к патчам astra F4-Q и F14-B (сценарии — из её заключения).

Каждый обязан краснеть при откате.
"""
import os
import shutil
import sys
import threading
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import test_r2 as h  # noqa: E402
import test_r3 as h3  # noqa: E402

core, codecs_tf, i18n, T = h.core, h.codecs_tf, h.i18n, h.T
from PIL import Image  # noqa: E402

check, fresh = h.check, h.fresh
wait_until, new_app = h3.wait_until, h3.new_app
REAL_SAVE = Image.Image.save


class EncoderGate:
    """Задержать кодирование картинки `stem`: временный файл записан, замена ещё не сделана."""

    def __init__(self, stem: str):
        self.stem, self.entered, self.release = stem, threading.Event(), threading.Event()

    current = ""

    def method(self):
        """Функция для подмены Image.Image.save (объект-заглушка не получил бы self картинки)."""
        gate = self

        def save(img, fp, *a, **kw):
            out = REAL_SAVE(img, fp, *a, **kw)
            name = Path(str(fp)).name
            if name.startswith(".~part-") and gate.stem and gate.current == gate.stem \
                    and not gate.release.is_set():
                gate.entered.set()
                gate.release.wait(30)
            return out

        return save


def colour(path: Path):
    with Image.open(path) as im:
        return im.convert("RGB").getpixel((im.width // 2, im.height // 2))


def run_auto_case(first: str, second: str):
    """Бросить first, на его кодировании принять second; вернуть (окно, папка, оригиналы)."""
    ui, root = new_app()
    auto = root.auto_tab
    d = fresh(f"r4/{first}")
    Image.new("RGB", (40, 30), (230, 10, 10)).save(d / "кадр.png")
    Image.new("RGB", (40, 30), (10, 10, 230)).save(d / "кадр.jpg", quality=95)
    originals = {n: (d / n).read_bytes() for n in ("кадр.png", "кадр.jpg")}
    gate = EncoderGate("")
    real_convert = core.convert_one

    def tracking(src, *a, **kw):
        gate.current = Path(src).name if Path(src).name == first else ""
        return real_convert(src, *a, **kw)

    auto.var_fmt.set("jpg")
    auto.var_over.set(True)
    gate.stem = first
    try:
        with patch.object(Image.Image, "save", gate.method()), \
                patch.object(core, "convert_one", tracking), \
                patch.object(ui.messagebox, "showwarning"):
            auto.add_paths([str(d / first)])
            check(wait_until(root, gate.entered.is_set), f"{first}: кодирование задержано до замены файла")
            auto.add_paths([str(d / second)])
            check(d / second in auto.pending, f"{second} принят во время кодирования {first}")
            gate.release.set()
            check(wait_until(root, lambda: not auto.busy and not auto.pending), "обе пачки закончились")
        log = auto.log.get("1.0", "end")
        check("Вы пытаетесь перезаписать исходный файл" in log,
              "попытка затронуть исходник даёт сообщение")
        return root, d, originals
    except Exception:
        gate.release.set()
        root._on_close()
        raise


def r4_drop_during_same_image_encode():
    root, d, originals = run_auto_case("кадр.png", "кадр.jpg")
    try:
        check((d / "кадр.jpg").read_bytes() == originals["кадр.jpg"], "принятый кадр.jpg не затёрт")
        outs = sorted(p for p in d.glob("кадр (1).jpg"))
        check(not outs, f"новых файлов нет ({[p.name for p in outs]})")
        check((d / "кадр.png").read_bytes() == originals["кадр.png"],
              "кадр.png тоже цел")
    finally:
        root._on_close()


def r4_next_batch_keeps_previous_source():
    root, d, originals = run_auto_case("кадр.jpg", "кадр.png")
    try:
        check((d / "кадр.jpg").read_bytes() == originals["кадр.jpg"], "исходный кадр.jpg первой пачки не затёрт")
        outs = sorted(d.glob("кадр (1).jpg"))
        check(not outs, f"красного результата нет ({[p.name for p in outs]})")
    finally:
        root._on_close()
    # контроль: в новом запуске обычная перезапись по-прежнему работает
    ui, root = new_app()
    auto = root.auto_tab
    try:
        d = fresh("r4/control")
        Image.new("RGB", (20, 20), (230, 10, 10)).save(d / "x.png")
        Image.new("RGB", (20, 20), (10, 230, 10)).save(d / "x.jpg")
        old = (d / "x.jpg").read_bytes()
        auto.var_fmt.set("jpg")
        auto.var_over.set(True)
        auto.add_paths([str(d / "x.png")])
        wait_until(root, lambda: auto.busy or not auto.pending, 5)
        check(wait_until(root, lambda: not auto.busy and not auto.pending), "контрольная пачка закончилась")
        check((d / "x.jpg").read_bytes() != old and colour(d / "x.jpg")[0] > 150,
              "посторонний x.jpg перезаписан, как велит галочка")
    finally:
        root._on_close()


def r4_back_cleans_temp_manifest_and_listing_error():
    store = h.own_store("r4b")
    h.install(Path(h.BUNDLED), "9.9", "r4b")
    (store / "active.tmp").write_text('{"path": ', encoding="utf-8")   # программу закрыли посреди записи
    state = codecs_tf.use_bundled()
    names = sorted(p.name for p in store.iterdir())
    check(state == "clean" and names == [], f"«Вернуть встроенный» убрал и active.tmp ({state}, {names})")
    real_iterdir = Path.iterdir

    def denied(self):
        if self == store:
            raise PermissionError("tf: нет доступа")
        return real_iterdir(self)

    with patch.object(Path, "iterdir", denied):
        check(codecs_tf.has_leftovers() is True, "при отказе чтения папки повтор остаётся доступен")


def main() -> int:
    i18n.set_lang("ru")
    for title, fn in (("R4-1. Бросок во время кодирования того же имени", r4_drop_during_same_image_encode),
                      ("R4-2. Следующая пачка не затирает прошлую", r4_next_batch_keeps_previous_source),
                      ("R4-3. «Вернуть встроенный»: active.tmp и отказ чтения", r4_back_cleans_temp_manifest_and_listing_error)):
        only = os.environ.get("TF_ONLY")
        if only and not any(title.startswith(p + ".") for p in only.split(",")):
            continue
        h.section(title, fn)
    shutil.rmtree(h.WORK, ignore_errors=True)
    print("\nИтог:", "ВСЁ ХОРОШО" if h.fails == 0 else f"ПРОВАЛОВ: {h.fails}")
    return 1 if h.fails else 0


if __name__ == "__main__":
    sys.exit(main())
