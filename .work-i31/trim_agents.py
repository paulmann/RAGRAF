#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Сжать раздел 10 AGENTS.md, чтобы вернуть запас бюджета ≥ 2000 байт.

Правка добавления проверки съела запас (было 2045, стало 1951 при пороге 2000).
Скрипт печатает размер до и после и отказывается писать, если запас не вернулся.
Запуск: python trim_agents.py <живое дерево> [--check]
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else r"C:\AutoClaw\RAGRAF")
CHECK_ONLY = "--check" in sys.argv
TARGET = ROOT / "AGENTS.md"
BUDGET = 65536
MARGIN = 2000

OLD = """`tools/Invoke-ProjectDoctrine.ps1` даёт: **0 ошибок, 0 предупреждений**,
`checks: 39` (замер 27.10.2026: добавлена `Test-TableRows` — ячейки таблиц
переводов, до неё `Test-CommandBlocks` — команды переводов,
`Test-TranslationAddresses` — адреса, `Test-ProseProfile` — проза;
строка `checks: 39, errors: 0, warnings: 0, not-applicable: 0`, `Result: PASS`).
Число проверок — это `$script:CheckFunctions.Count`
(`tools/Invoke-ProjectDoctrine.ps1:3850`): читать его из строки результата.
"""

NEW = """`tools/Invoke-ProjectDoctrine.ps1` даёт: **0 ошибок, 0 предупреждений**,
`checks: 39` (27.10.2026: добавлена `Test-TableRows` — ячейки таблиц переводов;
до неё `Test-CommandBlocks`, `Test-TranslationAddresses`, `Test-ProseProfile`;
строка `checks: 39, errors: 0, warnings: 0, not-applicable: 0`, `Result: PASS`).
Число проверок — `$script:CheckFunctions.Count`
(`tools/Invoke-ProjectDoctrine.ps1:3850`) — читать из строки результата.
"""


def main() -> int:
    original = TARGET.read_text(encoding="utf-8-sig").replace("\r\n", "\n")
    count = original.count(OLD)
    if count != 1:
        raise SystemExit(f"образец раздела 10 найден {count} раз (ожидалось 1)")
    updated = original.replace(OLD, NEW, 1)
    before = len(original.encode("utf-8"))
    after = len(updated.encode("utf-8"))
    print(f"AGENTS.md: было {before} байт (запас {BUDGET - before}), "
          f"станет {after} байт (запас {BUDGET - after})")
    if BUDGET - after < MARGIN:
        raise SystemExit(f"запас {BUDGET - after} меньше {MARGIN}: правка недостаточна")
    if CHECK_ONLY:
        print("режим проверки: файл не записан")
        return 0
    TARGET.write_text(updated, encoding="utf-8", newline="\n")
    data = TARGET.read_bytes()
    print(f"записано: {len(data)} байт, BOM={data[:3] == b'\xef\xbb\xbf'}, CRLF={b'\r\n' in data}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
