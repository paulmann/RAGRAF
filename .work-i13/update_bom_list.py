"""Список файлов штатной очистки: файлы этапа И13 (ПРОМТ-И13)."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(r"C:\AutoClaw\RAGRAF")
TOOL = ROOT / "tools/check_bom_crlf.py"

ANCHOR = '''    "tools/check_skill_variants.py",
    "tools/sync_skill_variants.py",
'''

NEW = '''    "tools/check_skill_variants.py",
    "tools/sync_skill_variants.py",
    # ПРОМТ-И13, 25.10.2026: три инструмента этапа и документы, которые он правил.
    # Без этих записей своя же проверка гигиены молчала бы именно о тех файлах,
    # которые этап создал и изменил.
    "tools/check_line_refs.py",
    "tools/rev_snapshot.py",
    "tools/count_surface.py",
    "AGENTS-TRAPS.md",
    "docs/03_implementation/HARNESS_INTEGRATION.md",
    "docs/03_implementation/AUTOCLAW_INTEGRATION.md",
    "docs/03_implementation/AGENTS_SETUP_AND_CAPABILITIES.md",
    "harness/skills/ragraf-core/reference/repair.md",
'''


def main() -> int:
    text = TOOL.read_text(encoding="utf-8")
    if text.count(ANCHOR) != 1:
        print(f"ОТКАЗ: якорь встречается {text.count(ANCHOR)} раз")
        return 1
    TOOL.write_bytes(text.replace(ANCHOR, NEW).encode("utf-8"))
    print("  tools/check_bom_crlf.py: добавлено 8 файлов этапа")
    return 0


if __name__ == "__main__":
    sys.exit(main())
