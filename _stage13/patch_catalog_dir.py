#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Этап 14: каталог состояния для хранилищ секретов и доступов.

Что найдено. Этап 7 закрыл «прогон не меняет живое состояние»: путь состояния
стал выбирать `paths.catalog_dir()`, и `RAGRAF_CATALOG_DIR` отвело реестр,
настройки и журнал состава. Но ТРИ модуля этот выбор не получили и считали
каталог от расположения файла:

  * `src/ragraf/vault.py:74`   — хранилище секретов (ключ и база);
  * `src/ragraf/access.py:72`  — выданные доступы и вход в панель;
  * `src/ragraf/db_access.py:41` — доступы к базам.

Замер 01.11.2026, из-за которого это правится: набор проверок этапа 14 выставил
`RAGRAF_CATALOG_DIR` на временный каталог, но `vault` его не увидел — проба
записала секрет `x-i14` и два доступа в ЖИВОЕ хранилище (131 → 137 записей,
доступов 10 → 12). То есть «герметичный» набор менял состояние владельца, и
заметить это можно было только по числу записей.

Правка — три строки: константа берётся из `paths.catalog_dir()`, как это уже
сделано в `sources.py:45`. Поведение без переменной окружения не меняется:
`catalog_dir()` возвращает `REPO / "catalog"`.
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path

EDITS: list[tuple[str, str, str]] = [
    ("src/ragraf/vault.py",
     'CATALOG_DIR = Path(__file__).resolve().parents[2] / "catalog"',
     'CATALOG_DIR = paths.catalog_dir()'),
    ("src/ragraf/access.py",
     'CATALOG_DIR = REPO / "catalog"',
     'CATALOG_DIR = paths.catalog_dir()'),
    ("src/ragraf/db_access.py",
     'CATALOG_DIR = REPO / "catalog"',
     'CATALOG_DIR = paths.catalog_dir()'),
]


def ensure_import(text: str, module: str) -> str:
    """Добавить `from . import paths` рядом с другими относительными импортами."""
    needle = "from . import "
    if "from . import paths" in text:
        return text
    index = text.find(needle)
    if index < 0:
        raise SystemExit("не найден блок относительных импортов — правка не применена")
    line_end = text.find("\n", index) + 1
    return text[:line_end] + "from . import paths\n" + text[line_end:]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=r"C:\AutoClaw\RAGRAF")
    args = parser.parse_args()
    root = Path(args.root)
    for rel, old, new in EDITS:
        path = root / rel
        text = path.read_text(encoding="utf-8")
        count = text.count(old)
        print(f"{rel}: вхождений {count} — {old[:50]!r}")
        if count != 1:
            raise SystemExit(f"якорь не найден однозначно в {rel}: {count}")
        text = text.replace(old, new, 1)
        text = ensure_import(text, "paths")
        out = path.with_name(path.name + ".new")
        out.write_text(text, encoding="utf-8", newline="\n")
        os.replace(out, path)
        print(f"  записано: {path} {path.stat().st_size} байт")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
