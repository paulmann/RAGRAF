# -*- coding: utf-8 -*-
"""Действующее число операций в сборке: 62 → 64 (замер, а не память).

Скрипт, а не `python -c`: бэктики и кавычки внутри однострочника PowerShell
съедает сам, и текст проверки в прошлый раз ушёл в оболочку, а не в файл.
"""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

LIVE = Path(os.environ.get("RAGRAF_LIVE") or r"C:\AutoClaw\RAGRAF")
BACKUP = Path(os.environ.get("TEMP") or ".") / "ragraf-docgraph-backups" / "docs3"

OLD = '''    check(len(BUILD_OPS) == 62, "операций в сборке — 62 (как в документах текущего состояния)",
          str(len(BUILD_OPS)))
'''

NEW = '''    # Этап 3 агентских интеграций (01.11.2026) добавил две операции документного
    # графа (`entity_neighbors`, `doc_relations`): действующее число — 64.
    check(len(BUILD_OPS) == 64, "операций в сборке — 64 (как в документах текущего состояния)",
          str(len(BUILD_OPS)))
'''


def main() -> int:
    path = LIVE / "tests" / "test_editions.py"
    text = path.read_text(encoding="utf-8")
    count = text.count(OLD)
    if count != 1:
        raise SystemExit(f"вхождений {count} (нужно одно)")
    BACKUP.mkdir(parents=True, exist_ok=True)
    shutil.copy2(path, BACKUP / path.name)
    path.write_text(text.replace(OLD, NEW, 1), encoding="utf-8", newline="\n")
    print("  tests/test_editions.py: 62 → 64 операции в сборке")
    return 0


if __name__ == "__main__":
    sys.exit(main())
