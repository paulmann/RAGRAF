# -*- coding: utf-8 -*-
"""Поправить ссылки на метрики `cpg_downgrade` (сдвинулись от вставки стадии docgraph)."""

from __future__ import annotations

import os
import shutil
from pathlib import Path

BT = chr(96)
LIVE = Path(os.environ.get("RAGRAF_LIVE") or r"C:\AutoClaw\RAGRAF")
BACKUP = Path(os.environ.get("TEMP") or ".") / "ragraf-docgraph-backups" / "docs2"

PAIRS = [
    ("src/ragraf/indexer.py:447-455", "src/ragraf/indexer.py:1759-1767"),
    (f"{BT}:440{BT}", f"{BT}:1764{BT}"),
]


def main() -> int:
    path = LIVE / "docs/AGENTS-context.md"
    text = path.read_text(encoding="utf-8")
    for old, new in PAIRS:
        count = text.count(old)
        if count != 1:
            raise SystemExit(f"вхождений {count} (нужно одно): {old}")
        text = text.replace(old, new, 1)
        print(f"  {old} -> {new}")
    BACKUP.mkdir(parents=True, exist_ok=True)
    shutil.copy2(path, BACKUP / "AGENTS-context.md")
    path.write_text(text, encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
