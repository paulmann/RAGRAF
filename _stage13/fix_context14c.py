#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Второе дополнение к разделу этапа 14 в docs/AGENTS-context.md.

Дописывает абзац о том, что пришлось починить в самих наборах: два места
молча опирались на то, что `vault`/`access`/`db_access` игнорируют отвод
каталога состояния.
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path

BT = chr(96)


def q(text: str) -> str:
    return BT + text + BT


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=r"C:\AutoClaw\RAGRAF")
    args = parser.parse_args()
    path = Path(args.root) / "docs" / "AGENTS-context.md"
    text = path.read_text(encoding="utf-8")
    marker = "**Находки.**"
    if "пришлось починить в самих наборах" in text:
        print("абзац уже есть — ничего не меняю")
        return 0
    note = (
        "**Что пришлось починить в самих наборах.** Правка каталога вскрыла два "
        "места, которые молча опирались на то, что эти три модуля отвод "
        "ИГНОРИРУЮТ (не регрессия продукта, а честная реакция): "
        + q("tests/test_access_live.py") + " отводил живой "
        + q("catalog/access_tokens.json") + " в сторону и ждал, что панель создаст "
        "новый именно в живом каталоге — теперь панель пишет туда, куда указывает "
        "отвод, поэтому тест берёт тот же каталог, что и она; а раннер копировал "
        "5 файлов состояния без " + q("db_access.json") + ", и четыре набора про "
        "базы видели «нет такой таблицы». После правки оба режима (без отвода и с "
        "отводом) зелёные: 29/29, 67/67, 55/55, 110/110, 20/20.\n\n")
    text = text.replace(marker, note + marker, 1)
    out = path.with_name(path.name + ".new")
    out.write_text(text, encoding="utf-8", newline="\n")
    os.replace(out, path)
    print(f"записано: {path} {path.stat().st_size} байт")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
