# -*- coding: utf-8 -*-
"""Набор контура качества: число возможностей enterprise 15 → 16.

Проверка называет ДЕЙСТВУЮЩЕЕ число, поэтому её и правят: иначе она охраняет
прошлое состояние и падает на честной работе.
"""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

LIVE = Path(os.environ.get("RAGRAF_LIVE") or r"C:\AutoClaw\RAGRAF")
BACKUP = Path(os.environ.get("TEMP") or ".") / "ragraf-docgraph-backups" / "docs3"

OLD = '''                # этапом И18); четырнадцатая — `documents` (документный слой,
                # операции `doc_*`), пятнадцатая — `doc-ocr` (29.10.2026). Число
                # берётся из объявления, а не по памяти.
                check(len(state.features) == 15,
                      "у enterprise пятнадцать возможностей", str(len(state.features)))
'''

NEW = '''                # этапом И18); четырнадцатая — `documents` (документный слой,
                # операции `doc_*`), пятнадцатая — `doc-ocr` (29.10.2026),
                # шестнадцатая — `doc-graph` (01.11.2026: `entity_neighbors`,
                # `doc_relations`). Число берётся из объявления, а не по памяти.
                check(len(state.features) == 16,
                      "у enterprise шестнадцать возможностей", str(len(state.features)))
'''


def main() -> int:
    path = LIVE / "tests" / "test_quality_loop.py"
    text = path.read_text(encoding="utf-8")
    count = text.count(OLD)
    if count != 1:
        raise SystemExit(f"вхождений {count} (нужно одно)")
    BACKUP.mkdir(parents=True, exist_ok=True)
    shutil.copy2(path, BACKUP / path.name)
    path.write_text(text.replace(OLD, NEW, 1), encoding="utf-8", newline="\n")
    print("  tests/test_quality_loop.py: enterprise 15 → 16 возможностей")
    return 0


if __name__ == "__main__":
    sys.exit(main())
