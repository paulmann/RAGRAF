# -*- coding: utf-8 -*-
"""Объявить набор `test_docgraph_search.py` в группе `core` раннера проверок."""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

LIVE = Path(os.environ.get("RAGRAF_LIVE") or r"C:\AutoClaw\RAGRAF")
BACKUP = Path(os.environ.get("TEMP") or ".") / "ragraf-docgraph-backups" / "stage4"

OLD = '''    "test_skill_numbers.py",
]'''

NEW = '''    "test_skill_numbers.py",
    # Этап 4 (01.11.2026): dual-level поиск — `mode` у `search`, уровень «тема» из
    # документного графа. Набор закрепляет то, чего не видно чтением: `auto`
    # остаётся прежним поведением (те же хиты, те же оценки), уровень «тема» только
    # ДОБАВЛЯЕТ хиты с адресами и не переставляет лексические, ключи запроса
    # кэшируются (второй запрос не платит), а деградация названа полем `degraded` с
    # причиной: нет модели, нет слоя, нет издания, темы не собраны.
    "test_docgraph_search.py",
]'''


def main() -> int:
    runner = LIVE / "tools" / "check_all.py"
    text = runner.read_text(encoding="utf-8")
    count = text.count(OLD)
    if count != 1:
        raise SystemExit(f"check_all.py: якорь встречается {count} раз(а)")
    BACKUP.mkdir(parents=True, exist_ok=True)
    shutil.copy2(runner, BACKUP / "check_all.py")
    runner.write_text(text.replace(OLD, NEW, 1), encoding="utf-8", newline="\n")
    print("  check_all.py: набор объявлен в группе core")
    return 0


if __name__ == "__main__":
    sys.exit(main())
