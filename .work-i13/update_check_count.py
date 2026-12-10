"""Число проверок 29 → 30 и адрес реестра после правок чекера.

30 — потому что добавлена отдельная проверка `Test-DocumentAddresses`
(ссылки «файл:строка» в документах). Она поставлена В КОНЕЦ реестра, поэтому
номера прежних проверок не сдвинулись: «Test-EditionLayer (27-я)» в
EDITIONS-PRO.md остаётся верным.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(r"C:\AutoClaw\RAGRAF")

EDITS = {
    "AGENTS.md": [
        ("`checks: 29` (замер 25 октября 2026, после этапа И10; строка",
         "`checks: 30` (замер 25 октября 2026, после этапа И13; строка"),
        ("`checks: 29, errors: 0, warnings: 0, not-applicable: 0`, `Result: PASS`). Число",
         "`checks: 30, errors: 0, warnings: 0, not-applicable: 0`, `Result: PASS`). Число"),
        ("(`tools/Invoke-ProjectDoctrine.ps1:2578`)",
         "(`tools/Invoke-ProjectDoctrine.ps1:2619`)"),
    ],
    "docs/AGENTS-context.md": [
        ("Единый чекер конвенций — `tools/Invoke-ProjectDoctrine.ps1` (**29 проверок**,\n"
         "строка `checks:` в выводе; замер 25 октября 2026 после этапа И8:\n"
         "`checks: 29, errors: 0, warnings: 0, Result: PASS`).",
         "Единый чекер конвенций — `tools/Invoke-ProjectDoctrine.ps1` (**30 проверок**,\n"
         "строка `checks:` в выводе; замер 25 октября 2026 после этапа И13:\n"
         "`checks: 30, errors: 0, warnings: 0, Result: PASS`)."),
        ("`checks: 29`\n(замер 25 октября 2026, после этапа И9: строка\n"
         "`checks: 29, errors: 0, warnings: 0, not-applicable: 0`, `Result: PASS`).",
         "`checks: 30`\n(замер 25 октября 2026, после этапа И13: строка\n"
         "`checks: 30, errors: 0, warnings: 0, not-applicable: 0`, `Result: PASS`)."),
        ("(`tools/Invoke-ProjectDoctrine.ps1:2578`)",
         "(`tools/Invoke-ProjectDoctrine.ps1:2619`)"),
    ],
    "docs/skills/ragraf-core/reference/repair.md": [
        ("записан в `AGENTS.md`, раздел 10 — **0 ошибок, 0 предупреждений, 29 проверок**.",
         "записан в `AGENTS.md`, раздел 10 — **0 ошибок, 0 предупреждений, 30 проверок**."),
    ],
    "harness/skills/ragraf-core/reference/repair.md": [
        ("записан в `AGENTS.md`, раздел 10 — **0 ошибок, 0 предупреждений, 29 проверок**.",
         "записан в `AGENTS.md`, раздел 10 — **0 ошибок, 0 предупреждений, 30 проверок**."),
    ],
    "docs/03_implementation/EDITIONS-PRO.md": [
        ("Чекер остаётся **29 проверок**: `Test-EditionLayer` (27-я) запускает оба набора —",
         "Чекер — **30 проверок**: `Test-EditionLayer` (27-я) запускает оба набора —"),
    ],
}


def main() -> int:
    for name, pairs in EDITS.items():
        path = ROOT / name
        text = path.read_text(encoding="utf-8")
        for old, new in pairs:
            count = text.count(old)
            if count != 1:
                print(f"ОТКАЗ {name}: фрагмент встречается {count} раз: {old[:60]!r}")
                return 1
            text = text.replace(old, new)
        path.write_bytes(text.encode("utf-8"))
        print(f"  {name}: {len(pairs)} правк(и)")
    size = (ROOT / "AGENTS.md").stat().st_size
    print(f"AGENTS.md: {size} байт, запас бюджета {65536 - size}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
