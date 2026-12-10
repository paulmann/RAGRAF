# -*- coding: utf-8 -*-
"""Объявить набор `test_docgraph_ops.py` в группе `core` раннера проверок."""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

LIVE = Path(os.environ.get("RAGRAF_LIVE") or r"C:\AutoClaw\RAGRAF")
BACKUP = Path(os.environ.get("TEMP") or ".") / "ragraf-docgraph-backups" / "stage3"

OLD = '''    "test_docgraph_extract.py",
]'''

NEW = '''    "test_docgraph_extract.py",
    # Этап 3 (01.11.2026): две операции чтения документного графа и гейт изданий.
    # Набор закрепляет то, чего не видно чтением: у каждого факта в ответе есть
    # адрес (у пары документов — с обеих сторон), факт без адреса считается в
    # rejected_no_citation, а не теряется молча; под Community обе операции
    # отвечают EditionRefusal с названием издания, под разрешённой возможностью —
    # исполняются; depth/limit вне диапазона дают код ошибки вызова; набор
    # инструментов MCP, их описания и обработчики совпадают; проход извлечения
    # закрыт той же возможностью, что и чтение.
    "test_docgraph_ops.py",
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
