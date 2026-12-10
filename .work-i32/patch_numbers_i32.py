#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Числа собственного индекса в README.md и пяти переводах — по активной записи.

Замер 27.10.2026 (этап И32, запись rev-0424): файлов 873, узлов 5 275,
рёбер 69 773. Прежние числа (871 / 5 252 / 69 361, запись rev-0421) заменяются
по одному разу в каждом из шести файлов.

Границы замены названы точно: «871» встречается в каждом файле ДВАЖДЫ — второй
раз внутри исторического снимка полигона («791 871 ребро»), который менять
нельзя. Поэтому заменяется не число само по себе, а ФРАЗА: тире перед числом
файлов в предложении о размерах индекса.

Запуск: python patch_numbers_i32.py <живое дерево> [--check]
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else r"C:\AutoClaw\RAGRAF")
CHECK_ONLY = "--check" in sys.argv
REVISION = "rev-0424"

FILES = [
    "README.md",
    "community/README.ru.md",
    "community/README.de.md",
    "community/README.es.md",
    "community/README.hi.md",
    "community/README.zh.md",
]

REPLACEMENTS = [
    ("\u2014 871 ", "\u2014 873 "),
    ("\u2014 871,", "\u2014 873,"),
    ("5 252", "5 275"),
    ("69 361", "69 773"),
    ("rev-0421", REVISION),
]


def main() -> int:
    payload: list[tuple[Path, str]] = []
    for relative in FILES:
        path = ROOT / relative
        text = path.read_text(encoding="utf-8-sig").replace("\r\n", "\n")
        for old, new in REPLACEMENTS:
            count = text.count(old)
            if count == 0:
                continue
            if count != 1:
                raise SystemExit(f"{relative}: образец {old!r} найден {count} раз (ожидался 1)")
            text = text.replace(old, new, 1)
        # После правки ни одного старого числа остаться не должно, кроме
        # исторического снимка полигона (там их и не было в этих образцах).
        for leftover in ("5 252", "69 361", "rev-0421"):
            if leftover in text:
                raise SystemExit(f"{relative}: после правки остался образец {leftover!r}")
        payload.append((path, text))
        marker = "873" if "873" in text else "НЕ НАЙДЕНО"
        print(f"{relative}: числа заменены, файлов теперь {marker}")

    if CHECK_ONLY:
        print("режим проверки: файлы не записаны")
        return 0
    for path, text in payload:
        path.write_text(text, encoding="utf-8", newline="\n")
    print(f"записано: {len(payload)} файлов, LF без BOM")
    return 0


if __name__ == "__main__":
    sys.exit(main())
