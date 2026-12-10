# -*- coding: utf-8 -*-
"""Дочинить числа Pro в документах изданий и таблицу Pro-TIER.

Замер после первой правки показал: число Pro пересчитывается из базовой линии
(12), а документы называют 11; таблица уровня Pro не знает новой возможности;
PRO-TIER во вводной таблице держит «5 написанных» и «все 15».
"""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

LIVE = Path(os.environ.get("RAGRAF_LIVE") or r"C:\AutoClaw\RAGRAF")
BACKUP = Path(os.environ.get("TEMP") or ".") / "ragraf-docgraph-backups" / "docs3"

ROW = ("| `doc-graph` | pro | `entity_neighbors`, `doc_relations` | "
       "`src/ragraf/docgraph_extract.py`, `src/ragraf/docgraph_ops.py` | "
       "`tests/test_docgraph_ops.py` (63 свойства), "
       "`tests/test_docgraph_extract.py` (31) |")

PAIRS: list[tuple[str, str, str]] = [
    ("docs/03_implementation/EDITIONS-PRO.md",
     "У **pro** действуют **11** (шесть базовых + `quality-loop`",
     "У **pro** действуют **12** (шесть базовых + `quality-loop`"),
    ("enterprise/PRO-TIER.md",
     "написано и включается лицензией Pro **11 возможностей** (шесть базовых Community,\n"
     "`quality-loop`, `shared-index`, `secret-broker`, `exclude-management`)",
     "написано и включается лицензией Pro **12 возможностей** (шесть базовых Community,\n"
     "`quality-loop`, `shared-index`, `secret-broker`, `exclude-management`, `doc-ocr`,\n"
     "`doc-graph`)"),
    ("enterprise/PRO-TIER.md",
     "| `exclude-management` | pro | `excludes` | `src/ragraf/excludes.py` | "
     "`tests/test_exclude_settings.py` (36 свойств) |",
     "| `exclude-management` | pro | `excludes` | `src/ragraf/excludes.py` | "
     "`tests/test_exclude_settings.py` (36 свойств) |\n"
     "| `doc-ocr` | pro | `doc_ocr` | `src/ragraf/docread/ocr.py` | "
     "`tests/test_doc_layer_archive.py` (38 свойств) |\n" + ROW),
    ("enterprise/PRO-TIER.md",
     "| уровни лицензии | — | `pro` (5 написанных возможностей), `enterprise` (все 15) |",
     "| уровни лицензии | — | `pro` (6 написанных платных возможностей), "
     "`enterprise` (все 16) |"),
]


def main() -> int:
    BACKUP.mkdir(parents=True, exist_ok=True)
    cache: dict[Path, str] = {}
    for relative, old, new in PAIRS:
        path = LIVE / relative
        text = cache.get(path) or path.read_text(encoding="utf-8")
        count = text.count(old)
        if count != 1:
            raise SystemExit(f"{relative}: «{old[:60]}» — вхождений {count}")
        cache[path] = text.replace(old, new, 1)
        print(f"  {relative}: {old[:52]}")
    for path, text in cache.items():
        shutil.copy2(path, BACKUP / path.name)
        path.write_text(text, encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
