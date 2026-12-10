# -*- coding: utf-8 -*-
"""Поправить вторую ссылку «Коды возврата CLI» (диапазон `return EXIT_UNAVAILABLE`)."""

from __future__ import annotations

import os
import shutil
from pathlib import Path

BT = chr(96)
LIVE = Path(os.environ.get("RAGRAF_LIVE") or r"C:\AutoClaw\RAGRAF")
BACKUP = Path(os.environ.get("TEMP") or ".") / "ragraf-docgraph-backups" / "docs2"


def main() -> int:
    path = LIVE / "docs/AGENTS-context.md"
    text = path.read_text(encoding="utf-8")
    old = f"src/ragraf/cli.py:33{BT}, {BT}:524-527"
    new = f"src/ragraf/cli.py:33{BT}, {BT}:528-531"
    count = text.count(old)
    if count != 1:
        raise SystemExit(f"вхождений {count} (нужно одно): {old}")
    BACKUP.mkdir(parents=True, exist_ok=True)
    shutil.copy2(path, BACKUP / "AGENTS-context.md")
    path.write_text(text.replace(old, new, 1), encoding="utf-8", newline="\n")
    print(f"  AGENTS-context.md: {old} -> {new}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
