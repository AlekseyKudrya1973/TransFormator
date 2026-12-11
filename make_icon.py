# -*- coding: utf-8 -*-
"""Сборка файлов значка (значок рисуется в logo.py).

Запуск:  python make_icon.py
Результат: icon.ico (16–256), icon.png и полотно кадров _shots_morph.png.
"""
from pathlib import Path

import logo

HERE = Path(__file__).resolve().parent
SIZES = [16, 24, 32, 48, 64, 128, 256]


def main() -> None:
    imgs = [logo.make_icon(s) for s in SIZES]
    imgs[-1].save(HERE / "icon.ico", format="ICO", sizes=[(s, s) for s in SIZES])
    imgs[-1].save(HERE / "icon.png")
    logo.contact_sheet(9, 120).save(HERE / "_shots_morph.png")
    print("icon.ico, icon.png, _shots_morph.png готовы")


if __name__ == "__main__":
    main()
