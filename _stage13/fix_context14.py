#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Точечная правка раздела этапа 14 в docs/AGENTS-context.md.

Почему скриптом: строки содержат обратные кавычки, и правка из командной
строки PowerShell их съедает (проверено: замена «WRITE_TOOLS (8 …» не нашла ни
одного вхождения). Здесь — обычные строки Python с подсчётом вхождений.
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path

BT = chr(96)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=r"C:\AutoClaw\RAGRAF")
    args = parser.parse_args()
    path = Path(args.root) / "docs" / "AGENTS-context.md"
    text = path.read_text(encoding="utf-8")
    pairs = [
        (BT + "WRITE_TOOLS" + BT + " (8 инструментов)",
         BT + "WRITE_TOOLS" + BT + " (7 инструментов)"),
        (BT + "ADMIN_TOOLS" + BT + "\n(10)", BT + "ADMIN_TOOLS" + BT + "\n(10)"),
    ]
    for old, new in pairs:
        count = text.count(old)
        print(f"вхождений {count}: {old!r}")
        if count:
            text = text.replace(old, new)
    marker = "**Значение секрета в метаданных.**"
    note = ("**Первая редакция списка была неверной, и это поймал прогон.** Я отнёс "
            + BT + "ragraf_use_project" + BT + " и " + BT + "ragraf_task" + BT
            + " к " + BT + "write" + BT + " — и " + BT + "tests/test_mcp_http.py" + BT
            + " упал на строке «переключение корпуса работает по HTTP». Тест был прав: "
            "эти две операции меняют не данные, а то, ЧТО читает сервер и к какой "
            "задаче отнести вызовы; запрет запретил бы читающему агенту направить "
            "сервер на свой проект. Оба имени перенесены в " + BT + "read" + BT + ".\n\n")
    if note.strip() and note.split(".**")[0] not in text:
        text = text.replace(marker, note + marker, 1)
        print("абзац о переносе добавлен")
    else:
        print("абзац о переносе уже есть")
    out = path.with_name(path.name + ".new")
    out.write_text(text, encoding="utf-8", newline="\n")
    os.replace(out, path)
    print(f"записано: {path} {path.stat().st_size} байт")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
