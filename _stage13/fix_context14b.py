#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Дополнение раздела этапа 14 в docs/AGENTS-context.md: дыра этапа 7 в секретах.

Правка аддитивная, вставляется перед абзацем о находках. Отдельным скриптом,
потому что текст содержит обратные кавычки.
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
    if "дыра этапа 7 в секретах" in text:
        print("абзац уже есть — ничего не меняю")
        return 0
    note = (
        "**Дыра этапа 7 в секретах: каталог состояния.** Замер 01.11.2026: три "
        "модуля считали каталог состояния от расположения файла и отвод "
        + q("RAGRAF_CATALOG_DIR") + " не слушали — " + q("vault.py") + ", "
        + q("access.py") + ", " + q("db_access.py") + " (для сравнения, "
        + q("sources.py") + " получил этот выбор ещё на этапе 7). Последствие "
        "настоящее: проба записала 6 записей и 2 доступа в ЖИВОЕ хранилище "
        "(131 → 137). Исправлено на " + q("paths.catalog_dir()") + ", уборка "
        "выполнена через песочницу (копия базы, точные имена, приманки целы), "
        "журнал аудита не чистился — он append-only. Свойство в наборе: каталог "
        "обязан совпадать с отводом, число записей в живом хранилище не меняется; "
        "подсадка даёт 6 провалов. Грабля проверки: сравнивать пути только после "
        + q("resolve()") + " — переменная приходит 8.3-путём.\n\n")
    text = text.replace(marker, note + marker, 1)
    out = path.with_name(path.name + ".new")
    out.write_text(text, encoding="utf-8", newline="\n")
    os.replace(out, path)
    print(f"записано: {path} {path.stat().st_size} байт")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
