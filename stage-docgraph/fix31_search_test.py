# -*- coding: utf-8 -*-
"""Правка набора этапа 4: вызов CLI и формулировка про темы.

Две мелочи, обе измерены прогоном:

  * `query search --text <запрос>` — неверный вызов: argparse считает `--text`
    сокращением `--text-width` (префиксное совпадение) и падает с «invalid int
    value». Запрос у `query` — ПОЗИЦИОННЫЙ аргумент, поэтому проверять надо им;
  * причина по темам содержит «появляются этапом 5», а проверка искала «этап 5».
"""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

LIVE = Path(os.environ.get("RAGRAF_LIVE") or r"C:\AutoClaw\RAGRAF")
BACKUP = Path(os.environ.get("TEMP") or ".") / "ragraf-docgraph-backups" / "stage4"

PAIRS = [
    ('''    cli = subprocess.run([sys.executable, str(REPO / "tools" / "ragraf.py"),
                          "-p", str(cfg_path), "query", "search",
                          "--text", "лицензия", "--mode", "bogus"],
''',
     '''    # Запрос — позиционный аргумент `query`. Через `--text` argparse принимает
    # `--text` за сокращение `--text-width` и падает на "invalid int value".
    cli = subprocess.run([sys.executable, str(REPO / "tools" / "ragraf.py"),
                          "-p", str(cfg_path), "query", "search", "лицензия",
                          "--mode", "bogus"],
'''),
    ('''    check("этап 5" in str(theme_block.get("text")),
''',
     '''    check(("этапом 5" in str(theme_block.get("text"))
           or "этап 5" in str(theme_block.get("text"))),
'''),
]


def main() -> int:
    path = LIVE / "tests" / "test_docgraph_search.py"
    text = path.read_text(encoding="utf-8")
    for old, new in PAIRS:
        count = text.count(old)
        if count != 1:
            raise SystemExit(f"вхождений {count} (нужно одно): {old[:60]}")
        text = text.replace(old, new, 1)
    BACKUP.mkdir(parents=True, exist_ok=True)
    shutil.copy2(path, BACKUP / path.name)
    path.write_text(text, encoding="utf-8", newline="\n")
    print("  tests/test_docgraph_search.py: вызов CLI и формулировка исправлены")
    return 0


if __name__ == "__main__":
    sys.exit(main())
