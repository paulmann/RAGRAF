#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Числа собственного индекса в README.md и пяти переводах — по активной записи ревизии.

Замер 27.10.2026 (этап И29): rev-0410, 867 файлов, 5 212 узлов, 68 580 рёбер.
Замена идёт по точным фрагментам: «865», «5 191», «68 311» по одному разу в файле,
плюс номер записи `rev-0407` → `rev-0410`. Каждая замена сверяется по числу
вхождений: молчаливая замена «первого попавшегося» числа — тот самый дефект, из-за
которого числа в документах расходятся.
"""

from pathlib import Path

ROOT = Path(r"C:\AutoClaw\RAGRAF")
FILES = ("README.md", "community/README.ru.md", "community/README.de.md",
         "community/README.es.md", "community/README.hi.md", "community/README.zh.md")

REPLACEMENTS = (
    ("rev-0407", "rev-0410", 1),
    ("865", "867", 1),
    ("5 191", "5 212", 1),
    ("68 311", "68 580", 1),
)


def main() -> int:
    failed = 0
    for name in FILES:
        path = ROOT / name
        text = path.read_text(encoding="utf-8")
        for old, new, expected in REPLACEMENTS:
            found = text.count(old)
            if found != expected:
                print(f"ОСТАНОВ: {name}: {old!r} встретилось {found} раз(а), ожидалось {expected}")
                failed += 1
                break
            text = text.replace(old, new, expected)
        else:
            path.write_text(text, encoding="utf-8", newline="\n")
            print(f"обновлён: {name} — 867 файлов, 5 212 узлов, 68 580 рёбер, запись rev-0410")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
