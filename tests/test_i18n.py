# -*- coding: utf-8 -*-
"""Языки: у каждой строки есть перевод, в окне на en/tr не остаётся русского."""
import ast
import re
import string
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
# настройки программы — во временной папке: тест их стирает, настоящие не трогаем
import os  # noqa: E402
import tempfile  # noqa: E402
os.environ["LOCALAPPDATA"] = tempfile.mkdtemp(prefix="tf_i18n_settings_")

import i18n  # noqa: E402

CYR = re.compile(r"[А-Яа-яЁё]")
SOURCES = [ROOT / "app.py", ROOT / "core.py"] + ([ROOT / "codecs_tf.py"] if (ROOT / "codecs_tf.py").exists() else [])
# русские строки, которые переводятся не прямо в T("…"), а через переменную / ключ словаря
INDIRECT_OK = {"APP_TITLE", "META_TEXT", "HINT", "hint", "HELP_TEXT"}
SKIP_FUNCS = {"_selftest"}                     # отчёт самотеста — служебный, по-русски
# переводятся при выводе (human_size: T(unit)) или не переводятся вовсе (имя автора)
ALLOWED_LOOSE = {"Б", "КБ", "МБ", "ГБ", "Алексей Кудря (Alex A. Lex)",
                 "TransFormator — Автоконвертер.lnk",
                 "TransFormator — автоконвертация брошенных файлов"}

fails = 0


def check(cond: bool, msg: str) -> None:
    global fails
    print(("  OK   " if cond else "  FAIL ") + msg)
    if not cond:
        fails += 1


def fields(text: str) -> set[str]:
    return {f for _, f, _, _ in string.Formatter().parse(text) if f}


def scan(path: Path):
    """(строки в T(...), прочие русские литералы с номером строки)."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    in_t: set[int] = set()
    keys: list[tuple[str, int]] = []
    skip: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and getattr(node.func, "id", None) == "T":
            if node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
                keys.append((node.args[0].value, node.lineno))
                in_t.add(id(node.args[0]))
        if isinstance(node, (ast.FunctionDef, ast.ClassDef, ast.Module, ast.AsyncFunctionDef)):
            body = getattr(node, "body", [])
            if body and isinstance(body[0], ast.Expr) and isinstance(getattr(body[0], "value", None), ast.Constant):
                skip.add(id(body[0].value))                     # docstring
            if isinstance(node, ast.FunctionDef) and node.name in SKIP_FUNCS:
                for sub in ast.walk(node):
                    skip.add(id(sub))
        if isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            names = {getattr(t, "id", None) or getattr(t, "attr", None) for t in targets}
            if names & INDIRECT_OK:
                for sub in ast.walk(node.value):
                    if isinstance(sub, ast.Constant) and isinstance(sub.value, str) and sub.value.strip():
                        if names & {"HELP_TEXT"}:
                            skip.add(id(sub))
                        else:
                            keys.append((sub.value, node.lineno))
                            in_t.add(id(sub))
    loose = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and CYR.search(node.value):
            if id(node) not in in_t and id(node) not in skip:
                loose.append((node.value, node.lineno))
    return keys, loose


def main() -> int:
    print("1. Все строки переведены, подстановки совпадают")
    import core
    choice_keys = [*core.RESOLUTIONS, *core.FIT_MODES, *core.SIZE_CHOICES, *core.HOLD_CHOICES, "Авто"]
    choice_keys += [ru for _, ru in core._ERROR_RU]
    for path in SOURCES:
        keys, loose = scan(path)
        missing = sorted({k for k, _ in keys if CYR.search(k) and k not in i18n._TR})
        check(not missing, f"{path.name}: у всех {len(keys)} строк есть перевод ({missing[:3]})")
        bad = []
        for k, line in keys:
            row = i18n._TR.get(k)
            if row and any(fields(tr) != fields(k) for tr in row):
                bad.append((line, k[:40]))
        check(not bad, f"{path.name}: подстановки {{…}} совпадают ({bad[:3]})")
        # русские литералы вне T(): допустимы только ключи списков и таблица ошибок ядра
        rest = [(v, ln) for v, ln in loose if v not in choice_keys and not v.startswith("_")
                and v not in ALLOWED_LOOSE]
        check(not rest, f"{path.name}: нет русского текста мимо T() ({[(ln, v[:30]) for v, ln in rest[:5]]})")
    missing_choices = [k for k in choice_keys if CYR.search(k) and k not in i18n._TR]
    check(not missing_choices, f"значения списков и ошибки ядра переведены ({missing_choices[:3]})")
    for code in ("en", "tr"):
        check(not CYR.search(i18n.HELP[code].replace("Русский", "")), f"справка {code} без кириллицы")
        check(len(i18n.HELP_HEADERS[code]) == len(i18n.HELP_HEADERS["ru"]), f"заголовки справки {code}")
        for h in i18n.HELP_HEADERS[code]:
            check(h in i18n.HELP[code], f"{code}: заголовок «{h[:25]}» есть в тексте")

    print("\n2. T(): подстановка и запасной русский")
    i18n.set_lang("en")
    check(i18n.T("выбрано {chosen} из {total}", chosen=3, total=7) == "3 of 7 selected", "en: подстановка")
    check(i18n.T("строка без перевода") == "строка без перевода", "нет перевода — русский, не падает")
    check(i18n.key_of("Fit whole (with borders)", core.FIT_MODES) == "Вписать целиком (с полями)",
          "key_of: показанное → исходный ключ")
    i18n.set_lang("xx")
    check(i18n.LANG == "ru", "неизвестный язык → русский")
    check(i18n.system_lang() in i18n.LANGS, f"язык системы определяется ({i18n.system_lang()})")

    print("\n3. Окно на английском и турецком: ни одной русской буквы")
    import app as ui
    ui.SETTINGS_FILE.unlink(missing_ok=True)
    for code in ("en", "tr"):
        ui.save_settings({"lang": code})
        root = ui.App()
        root.withdraw()
        root.update()
        seen = []

        def walk(w):
            for opt in ("text",):
                try:
                    seen.append(str(w.cget(opt)))
                except Exception:              # noqa: BLE001
                    pass
            try:
                seen.extend(str(v) for v in w.cget("values"))
            except Exception:                  # noqa: BLE001
                pass
            for ch in w.winfo_children():
                walk(ch)

        walk(root)
        seen += [root.nb.tab(t, "text") for t in root.nb.tabs()]
        seen += [t.text for t in root.tips]
        seen += [root.title()]
        for tab in (root.tab_img, root.tab_vid):
            seen.append(tab.log.get("1.0", "end"))
            seen.append(tab.describe())
        seen.append(root.auto_tab.log.get("1.0", "end"))
        cyr = sorted({s for s in seen if CYR.search(s.replace("Русский", ""))})
        check(not cyr, f"{code}: в окне нет кириллицы ({[c[:30] for c in cyr[:4]]})")
        opts = root.tab_vid.collect_options()
        check(opts["fit"] == "contain" and opts["size"] == (1920, 1080) and opts["hold"] == 0
              and opts["bitrate"] == 15000, f"{code}: значения списков читаются верно ({opts})")
        root.tab_vid.var_bitrate.set(i18n.T("Авто"))
        check(root.tab_vid.collect_options()["bitrate"] is None, f"{code}: «Авто» → без битрейта")
        # не первое значение каждого списка, выбранное на этом языке
        root.tab_vid.var_fit.set(i18n.T("Заполнить с обрезкой краёв"))
        root.tab_vid.var_res.set(i18n.T("Как есть (по первой картинке)"))
        root.tab_vid.var_hold.set(i18n.T("2 с"))
        root.tab_img.var_size.set(i18n.T("1280 px"))
        o = root.tab_vid.collect_options()
        check(o["fit"] == "cover" and o["size"] is None and o["hold"] == 2,
              f"{code}: выбранные на языке значения понимаются ({o['fit']}, {o['size']}, {o['hold']})")
        check(root.tab_img.collect_options()["max_side"] == 1280, f"{code}: размер 1280 px понят")
        root.tab_vid.var_fit.set(i18n.T("Вписать целиком (с полями)"))
        root.tab_vid.var_res.set(i18n.T("FullHD (1920×1080)"))
        root.tab_vid.var_hold.set(i18n.T("1 кадр"))
        root.open_help()
        root.update()
        txt = root.help_win.text.get("1.0", "end")
        check(not CYR.search(txt.replace("Русский", "")), f"{code}: справка переведена")
        root.help_win.close()
        root._on_close()
        s = ui.load_settings()
        check(s.get("lang") == code, f"{code}: язык записан в настройки")
        check(s.get("fit") == "Вписать целиком (с полями)", f"{code}: в настройках — исходный ключ")
        rep = ui.core.Report(Path("."))
        check(not CYR.search(rep.summary()), f"{code}: итог работы без кириллицы ({rep.summary()})")

    print("\n4. Смена языка пересоздаёт окно и сохраняет выбор")
    ui.save_settings({"lang": "ru"})
    root = ui.App()
    root.withdraw()
    root.nb.select(2)
    root.change_lang("tr")
    check(root.restart is True, "окно попросило пересоздать себя")
    check(ui.load_settings().get("lang") == "tr" and root.last_tab == 2,
          "язык tr записан, вкладка запомнена")
    root2 = ui.App()
    root2.withdraw()
    check(root2.nb.tab(root2.nb.tabs()[0], "text").strip() == "Otomatik dönüştürücü",
          "новое окно — по-турецки, первой вкладкой «Автоконвертер»")
    root2._on_close()
    ui.save_settings({"lang": "ru"})
    i18n.set_lang("ru")

    print("\nИтог:", "ВСЁ ХОРОШО" if fails == 0 else f"ПРОВАЛОВ: {fails}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
