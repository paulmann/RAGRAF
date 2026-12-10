"""Число проверок в документах: 30 → 31 (добавлена Test-DeliveryVisibleToGit).

Число проверок — не украшение: чекер сверяет шапку и документы с реестром
(`Test-DocumentedNumbers`), поэтому документ, называющий прежнее число, валит
прогон. Здесь обновляются ровно те места, где число названо; исторические записи
(«было 22 проверки») не трогаются — переписывать историю нельзя.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(r"C:\AutoClaw\RAGRAF")

PAIRS = [
    ("docs/03_implementation/EDITIONS-PRO.md",
     "Чекер — **30 проверок**", "Чекер — **31 проверка**"),
    ("docs/03_implementation/HARNESS_INTEGRATION.md",
     "фасад — 52 операции, CLI — 21 подкоманда; чекер — 30 проверок",
     "фасад — 52 операции, CLI — 21 подкоманда; чекер — 31 проверка"),
    ("docs/skills/ragraf-core/reference/repair.md",
     "**0 ошибок, 0 предупреждений, 30 проверок**",
     "**0 ошибок, 0 предупреждений, 31 проверка**"),
    ("harness/skills/ragraf-core/reference/repair.md",
     "**0 ошибок, 0 предупреждений, 30 проверок**",
     "**0 ошибок, 0 предупреждений, 31 проверка**"),
    ("docs/AGENTS-context.md",
     "(**30 проверок**,", "(**31 проверка**,"),
    ("docs/AGENTS-context.md",
     "`checks: 30, errors: 0, warnings: 0, Result: PASS`",
     "`checks: 31, errors: 0, warnings: 0, Result: PASS`"),
    ("docs/AGENTS-context.md",
     "**0 ошибок, 0 предупреждений**, `checks: 30`",
     "**0 ошибок, 0 предупреждений**, `checks: 31`"),
    ("docs/AGENTS-context.md",
     "`checks: 30, errors: 0, warnings: 0, not-applicable: 0`",
     "`checks: 31, errors: 0, warnings: 0, not-applicable: 0`"),
    ("AGENTS.md", "`checks: 30` (замер 25 октября 2026, после этапа И13;",
     "`checks: 31` (замер 26 октября 2026, добавлена проверка видимости поставки для git;"),
    ("AGENTS.md", "`checks: 30, errors: 0, warnings: 0, not-applicable: 0`",
     "`checks: 31, errors: 0, warnings: 0, not-applicable: 0`"),
]


def main() -> int:
    applied = 0
    for name, old, new in PAIRS:
        path = ROOT / name
        text = path.read_text(encoding="utf-8")
        count = text.count(old)
        if count == 0 and new in text:
            print(f"  {name}: уже исправлено")
            continue
        if count != 1:
            print(f"ОТКАЗ {name}: фрагмент встречается {count} раз: {old[:60]!r}")
            return 1
        path.write_bytes(text.replace(old, new).encode("utf-8"))
        applied += 1
        print(f"  {name}: {old[:46]}…")
    print(f"правок: {applied}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
