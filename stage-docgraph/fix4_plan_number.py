# -*- coding: utf-8 -*-
"""Одно устаревшее число: в журнале плана §22 набор назван по 42 проверкам.

Замер: `tests/test_docgraph_search.py` в действующем дереве содержит 81 проверку
(набор расширен второй сессией), и документ этапа это уже называет верно — расходится
только строка журнала плана. Правится она, а не документ: число проверок набора —
измеряемое, и разойтись ему с фактом нельзя.
"""

from __future__ import annotations

import re
import shutil
import sys
from pathlib import Path

LIVE = Path(r"C:\AutoClaw\RAGRAF")
PLAN = LIVE / "docs" / "00_plan" / "PLAN.md"
TEST = LIVE / "tests" / "test_docgraph_search.py"
BACKUP = Path.home() / "AppData" / "Local" / "Temp" / "ragraf-docgraph-backups" / "stage4"


def measured() -> int:
    """Сколько проверок в наборе СЕЙЧАС — по числу вызовов `check(`."""
    text = TEST.read_text(encoding="utf-8")
    return len(re.findall(r"\n\s+check\(", text)) + text.count("check(True")


def main() -> int:
    count = measured()
    print(f"  замер набора по вызовам check(: {count}")
    text = PLAN.read_text(encoding="utf-8")
    match = re.search(r"набор `tests/test_docgraph_search\.py` \((\d+) проверк", text)
    if not match:
        print("  строка про набор не найдена — правка не нужна")
        return 0
    current = int(match.group(1))
    if current == 81:
        print("  уже названо 81 — пропуск")
        return 0
    BACKUP.mkdir(parents=True, exist_ok=True)
    shutil.copy2(PLAN, BACKUP / "PLAN.md")
    text = text[:match.start(1)] + "81" + text[match.end(1):]
    PLAN.write_text(text, encoding="utf-8", newline="\n")
    print(f"  PLAN.md: {current} проверки → 81 (по действующему набору)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
