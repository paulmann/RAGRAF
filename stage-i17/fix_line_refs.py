#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Сдвиг ссылки «файл:строка» после вставки функции проверки.

Вставка Test-SingleDeliveryCopy перед реестром сдвинула строку
`$script:CheckFunctions = @(` с 2814 на 2878. Ссылки в AGENTS.md и
docs/AGENTS-context.md ведут на прежнюю строку — проверка адресов документов
требует, чтобы в указанной строке был признак объекта.

Запуск: python fix_line_refs.py [--old 2814] [--new 2878]
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(r"C:\AutoClaw\RAGRAF")
DOCS = ("AGENTS.md", "docs/AGENTS-context.md")


def main() -> int:
    old = "2814"
    new = "2878"
    args = sys.argv[1:]
    for i, arg in enumerate(args):
        if arg == "--old" and i + 1 < len(args):
            old = args[i + 1]
        if arg == "--new" and i + 1 < len(args):
            new = args[i + 1]

    needle = f"tools/Invoke-ProjectDoctrine.ps1:{old}"
    total = 0
    for relative in DOCS:
        path = ROOT / relative
        text = path.read_text(encoding="utf-8")
        count = text.count(needle)
        if count == 0:
            print(f"{relative}: ссылок на строку {old} нет")
            continue
        path.write_text(text.replace(needle, f"tools/Invoke-ProjectDoctrine.ps1:{new}"), encoding="utf-8", newline="\n")
        print(f"{relative}: заменено {count}")
        total += count
    print(f"всего заменено: {total}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
