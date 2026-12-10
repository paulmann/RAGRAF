#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Числа собственного индекса в README.md и пяти переводах — по активной ревизии.

Замер 27.10.2026: rev-0421, файлов 871, узлов 5 252, рёбер 69 361.
Каждый образец обязан найтись ровно один раз в каждом из шести файлов.

Запуск: python patch_numbers.py <живое дерево> [--check]
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else r"C:\AutoClaw\RAGRAF")
CHECK_ONLY = "--check" in sys.argv

FILES = [
    "README.md",
    "community/README.ru.md",
    "community/README.de.md",
    "community/README.es.md",
    "community/README.hi.md",
    "community/README.zh.md",
]

REPLACEMENTS = [
    ("869", "871"),
    ("5 227", "5 252"),
    ("68 845", "69 361"),
    ("rev-0415", "rev-0421"),
]


def main() -> int:
    payload: list[tuple[Path, str]] = []
    for relative in FILES:
        path = ROOT / relative
        text = path.read_text(encoding="utf-8-sig").replace("\r\n", "\n")
        for old, new in REPLACEMENTS:
            count = text.count(old)
            if count != 1:
                raise SystemExit(f"{relative}: образец {old!r} найден {count} раз (ожидалось 1)")
            text = text.replace(old, new, 1)
        payload.append((path, text))
        print(f"{relative}: 4 числа заменены")
    if CHECK_ONLY:
        print("режим проверки: файлы не записаны")
        return 0
    for path, text in payload:
        path.write_text(text, encoding="utf-8", newline="\n")
    print("записано: 6 файлов, LF без BOM")
    return 0


if __name__ == "__main__":
    sys.exit(main())
